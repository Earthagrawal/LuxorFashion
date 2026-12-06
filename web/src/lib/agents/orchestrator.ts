import type { Hex } from "viem";
import {
  mandateHash,
  newId,
  verifyMandate,
  type CartMandate,
  type IndentMandate,
  type PaymentMandate,
  type PublicJwk,
} from "@/lib/ap2/mandates";
import { discoverMerchant } from "@/lib/ens/directory";
import { encodeEvm } from "@/lib/ens/erc7930";
import { agentHederaConfigured, paidFetch, type X402Receipt } from "@/lib/hedera/agent-wallet";
import { anchor, type Anchor } from "@/lib/hedera/hcs";
import {
  ROUTINE_CAP_USD,
  requestReview,
  settleRoutine,
  treasuryConfig,
  type GovernedResult,
} from "@/lib/bloxchain/treasury";
import { decide, type DecisionResult } from "./decision";
import { HCS_FEE_USD, SIGNAL_PRICE_USD } from "./economics";
import { quoteById, type LiveQuote } from "./pricing";
import type { ScoredProduct, SearchFilters } from "./merchant";

export type Step = { id: string; label: string; status: "ok" | "warn" | "fail" | "skip"; detail?: string; link?: string };

async function a2a<T>(url: string, method: string, params: Record<string, unknown>): Promise<T> {
  const r = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: newId("rpc"), method, params }),
    cache: "no-store",
  });
  const j = (await r.json()) as { result?: T; error?: { message: string } };
  if (!r.ok || j.error) throw new Error(j.error?.message ?? `A2A ${method} failed (${r.status})`);
  return j.result as T;
}

const safeAnchor = async (e: Parameters<typeof anchor>[0]): Promise<Anchor | null> => {
  try {
    return await anchor(e);
  } catch {
    return null;
  }
};

/* ------------------------------------------------------------------ */
/* Search — the concierge queries the merchant it discovered via ENS   */
/* ------------------------------------------------------------------ */

export async function merchantSearch(filters: SearchFilters) {
  const d = await discoverMerchant();
  const res = await a2a<{ results: ScoredProduct[] }>(d.a2a, "catalog.search", { filters, limit: 9 });
  return { results: res.results, discovery: { merchant: d.profile.name, a2a: d.a2a, verified: d.profile.registration?.verified ?? false } };
}

/* ------------------------------------------------------------------ */
/* Quote — cart + paid signal + autonomous decision                     */
/* ------------------------------------------------------------------ */

export type QuoteResult = {
  steps: Step[];
  cart: CartMandate;
  cartHash: Hex;
  indentHash: Hex;
  signal: { quotes: (LiveQuote & { name: string; in_stock: boolean })[]; receipt: X402Receipt | null } | null;
  decision: DecisionResult;
  settlementTarget: { interop: string; chain: string; asset: string } | null;
  anchors: (Anchor | null)[];
};

export async function quoteOrder(input: {
  indent: IndentMandate;
  shopperJwk: PublicJwk;
  lines: { sku_id: string; qty: number }[];
  markdownPct?: number;
}): Promise<QuoteResult> {
  const steps: Step[] = [];
  const { indent, shopperJwk } = input;

  if (!(await verifyMandate(indent, shopperJwk))) throw new Error("IndentMandate signature invalid");
  const indentHash = await mandateHash(indent);
  steps.push({ id: "indent", label: "IndentMandate verified (ES256, shopper key)", status: "ok", detail: indentHash });

  // 1. ENS discovery
  const d = await discoverMerchant();
  steps.push({ id: "ens", label: `Resolved ${d.profile.name} on Sepolia ENS`, status: "ok", detail: `agent-endpoint[a2a] → ${d.a2a}` });
  const reg = d.profile.registration;
  steps.push({
    id: "ensip25",
    label: "ENSIP-25 registry verification",
    status: reg?.verified ? "ok" : "warn",
    detail: reg ? `${reg.key} = ${reg.verified ? "present" : "missing"}` : "no registry pointer",
  });

  // 2. A2A cart mandate
  const { cart } = await a2a<{ cart: CartMandate }>(d.a2a, "cart.mandate", {
    indent,
    lines: input.lines,
    markdown_pct: input.markdownPct ?? 0,
  });
  const cartOk = await verifyMandate(cart, d.jwk);
  if (!cartOk) throw new Error("CartMandate signature does not match the merchant key published on ENS");
  if (cart.indent_mandate_hash !== indentHash) throw new Error("CartMandate is not bound to this IndentMandate");
  const cartHash = await mandateHash(cart);
  steps.push({ id: "cart", label: "CartMandate verified against ENS-published merchant JWK", status: "ok", detail: cartHash });

  // 3. ENSIP-31 payment preference → settlement asset
  const pref = d.profile.paymentPreference;
  const sepoliaNative = pref.entries.find((e) => e.chainReference === "11155111" && !e.address);
  const settlementTarget = sepoliaNative
    ? { interop: sepoliaNative.hex, chain: "Sepolia", asset: sepoliaNative.label }
    : null;
  steps.push({
    id: "ensip31",
    label: "ENSIP-31 payment preference",
    status: settlementTarget ? "ok" : "warn",
    detail: pref.entries.length ? pref.entries.map((e) => e.label).join(" › ") : (pref.error ?? "no preference published"),
  });

  // 4. Paid price signal (x402, Hedera USDC)
  let signal: QuoteResult["signal"] = null;
  const signalUrl = d.x402 ?? new URL("/api/x402/merchant-signal", d.a2a).toString();
  if (agentHederaConfigured()) {
    try {
      const { data, receipt } = await paidFetch<{ signal: { quotes: (LiveQuote & { name: string; in_stock: boolean })[] } }>(signalUrl, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ sku_ids: cart.lines.map((l) => l.sku_id), markdown_pct: input.markdownPct ?? 0 }),
      });
      signal = { quotes: data.signal.quotes, receipt };
      steps.push({ id: "x402", label: `Paid $${SIGNAL_PRICE_USD.toFixed(2)} USDC for live price signal (x402 · Hedera)`, status: "ok", detail: receipt?.transaction, link: receipt?.hashscan });
    } catch (e) {
      steps.push({ id: "x402", label: "x402 price signal", status: "warn", detail: (e as Error).message.slice(0, 160) });
    }
  } else {
    steps.push({ id: "x402", label: "x402 price signal", status: "skip", detail: "agent Hedera wallet not configured" });
  }

  // 5. Decision
  const line = cart.lines[0];
  const q = signal?.quotes.find((x) => x.sku_id === line.sku_id) ?? quoteById(line.sku_id, Date.now(), input.markdownPct);
  const trigger = indent.item_level_triggers.find((t) => t.sku_id === line.sku_id);
  const decision = decide({
    sku_id: line.sku_id,
    name: line.sku_name,
    qty: cart.lines.reduce((s, l) => s + l.qty, 0),
    current_price: cart.total / Math.max(1, cart.lines.reduce((s, l) => s + l.qty, 0)),
    list_price: cart.lines.reduce((s, l) => s + l.list_price * l.qty, 0) / Math.max(1, cart.lines.reduce((s, l) => s + l.qty, 0)),
    target_price: trigger?.target ?? null,
    budget_usd: indent.budget_usd,
    in_stock: q ? (("in_stock" in q ? (q as { in_stock: boolean }).in_stock : true)) : true,
    auto_cap_usd: ROUTINE_CAP_USD,
    signal_cost_usd: signal ? SIGNAL_PRICE_USD : 0,
  });
  steps.push({ id: "decision", label: `Decision: ${decision.decision.replace(/_/g, " ")}`, status: decision.decision === "REJECT" ? "fail" : decision.decision === "WAIT" ? "warn" : "ok", detail: decision.rationale.at(-1) });

  // 6. Anchor to HCS
  const anchors = await Promise.all([
    safeAnchor({ kind: "mandate.indent", ref: indentHash, data: { id: indent.mandate_id, query: indent.user_query.slice(0, 120), budget: indent.budget_usd } }),
    safeAnchor({ kind: "mandate.cart", ref: cartHash, data: { id: cart.mandate_id, total: cart.total, lines: cart.lines.length, merchant: cart.merchant_ens } }),
    signal?.receipt
      ? safeAnchor({ kind: "x402.cost", usd: SIGNAL_PRICE_USD, ref: signal.receipt.transaction, data: { to: "merchant.signal", skus: cart.lines.map((l) => l.sku_id) } })
      : Promise.resolve(null),
    safeAnchor({ kind: "decision", ref: cartHash, data: { decision: decision.decision, amount: decision.amount_usd, savings: decision.savings_usd, rationale: decision.rationale } }),
  ]);
  const anchored = anchors.filter(Boolean) as Anchor[];
  steps.push({
    id: "hcs",
    label: anchored.length ? `Anchored ${anchored.length} records to HCS topic ${anchored[0].topicId}` : "HCS audit anchoring",
    status: anchored.length ? "ok" : "skip",
    detail: anchored.map((a) => `#${a.sequence}`).join(" "),
    link: anchored.at(-1)?.hashscan,
  });

  return { steps, cart, cartHash, indentHash, signal, decision, settlementTarget, anchors };
}

/* ------------------------------------------------------------------ */
/* Settle — verify the full mandate chain, then move governed funds     */
/* ------------------------------------------------------------------ */

export async function settleOrder(input: {
  indent: IndentMandate;
  cart: CartMandate;
  payment: PaymentMandate;
  shopperJwk: PublicJwk;
}): Promise<{ steps: Step[]; result: GovernedResult; anchors: (Anchor | null)[] }> {
  const steps: Step[] = [];
  const d = await discoverMerchant();
  const indentHash = await mandateHash(input.indent);
  const cartHash = await mandateHash(input.cart);
  const checks = [
    await verifyMandate(input.indent, input.shopperJwk),
    await verifyMandate(input.cart, d.jwk),
    await verifyMandate(input.payment, input.shopperJwk),
    input.cart.indent_mandate_hash === indentHash,
    input.payment.cart_mandate_hash === cartHash,
    Math.abs(input.payment.amount - input.cart.total) < 0.005,
    new Date(input.cart.expires_at).getTime() > Date.now(),
  ];
  if (checks.includes(false)) throw new Error("AP2 mandate chain failed verification");
  steps.push({ id: "chain", label: "AP2 chain verified: Indent → Cart → Payment", status: "ok", detail: cartHash });

  const cfg = treasuryConfig();
  if (!cfg.ready) throw new Error("Governed treasury not deployed");
  const routine = input.cart.total <= ROUTINE_CAP_USD;
  const result = routine ? await settleRoutine(cartHash, input.cart.total) : await requestReview(cartHash, input.cart.total);
  steps.push({
    id: "blox",
    label: routine
      ? `GuardController executed settleRoutine → ${result.status}`
      : `Above $${ROUTINE_CAP_USD.toLocaleString()} cap → Review-Before-Settle request #${result.txId} PENDING`,
    status: result.status === "COMPLETED" || result.status === "PENDING" ? "ok" : "fail",
    detail: result.hash,
    link: `https://sepolia.etherscan.io/tx/${result.hash}`,
  });

  const paymentHash = await mandateHash(input.payment);
  const anchors = await Promise.all([
    safeAnchor({ kind: "mandate.payment", ref: paymentHash, data: { id: input.payment.mandate_id, amount: input.payment.amount, cart: cartHash } }),
    safeAnchor({
      kind: "settlement",
      ref: result.hash,
      data: { chain: "sepolia", account: cfg.account, status: result.status, txId: result.txId, cart: cartHash, amount: input.cart.total, interop: encodeEvm(11155111, cfg.settlement!) },
    }),
  ]);
  const anchored = anchors.filter(Boolean) as Anchor[];
  steps.push({
    id: "hcs",
    label: anchored.length ? `PaymentMandate + settlement anchored to HCS` : "HCS audit anchoring",
    status: anchored.length ? "ok" : "skip",
    detail: anchored.map((a) => `#${a.sequence}`).join(" "),
    link: anchored.at(-1)?.hashscan,
  });
  return { steps, result, anchors };
}

export { HCS_FEE_USD };
