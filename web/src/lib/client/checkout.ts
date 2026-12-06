"use client";

import type { CartMandate, IndentMandate, PaymentMandate, PriceTrigger } from "@/lib/ap2/mandates";
import type { QuoteResult, Step } from "@/lib/agents/orchestrator";
import type { GovernedResult } from "@/lib/bloxchain/treasury";
import { MERCHANT_ENS } from "@/lib/config";
import { api } from "@/components/ui";
import { shopperIdentity, signAsShopper } from "./shopper";
import { store, type BagItem, type Order } from "./store";

const rid = (p: string) => `${p}_${crypto.randomUUID().replace(/-/g, "").slice(0, 20)}`;

export async function createIndent(opts: {
  query: string;
  entities?: Record<string, unknown>;
  budget?: number | null;
  triggers?: PriceTrigger[];
  checkoutReady?: boolean;
}): Promise<IndentMandate> {
  const id = await shopperIdentity();
  const indent: IndentMandate = {
    type: "IndentMandate",
    mandate_id: rid("indent"),
    session_id: sessionId(),
    user_id: id.userId,
    timestamp: new Date().toISOString(),
    user_query: opts.query,
    extracted_entities: opts.entities ?? {},
    budget_usd: opts.budget ?? null,
    item_level_triggers: opts.triggers ?? [],
    checkout_ready: opts.checkoutReady ?? true,
    merchant_ens: MERCHANT_ENS,
  };
  return signAsShopper(indent);
}

function sessionId() {
  let s = sessionStorage.getItem("luxor.session");
  if (!s) {
    s = rid("sess");
    sessionStorage.setItem("luxor.session", s);
  }
  return s;
}

export async function requestQuote(indent: IndentMandate, lines: BagItem[], markdownPct = 0): Promise<QuoteResult> {
  const { publicJwk } = await shopperIdentity();
  return api<QuoteResult>("/api/checkout/quote", { indent, shopperJwk: publicJwk, lines, markdownPct });
}

export async function authorizeAndSettle(
  indent: IndentMandate,
  cart: CartMandate,
  cartHash: string,
  settlementInterop: string | null,
): Promise<{ payment: PaymentMandate; steps: Step[]; result: GovernedResult }> {
  const { publicJwk } = await shopperIdentity();
  const status = await api<{ treasury: boolean }>("/api/status");
  const treasury = await api<{ account?: string }>("/api/treasury").catch(() => ({ account: undefined }));
  if (!status.treasury) throw new Error("Governed treasury is not deployed");
  const payment = await signAsShopper<PaymentMandate>({
    type: "PaymentMandate",
    mandate_id: rid("pay"),
    cart_mandate_hash: cartHash as `0x${string}`,
    session_id: indent.session_id,
    timestamp: new Date().toISOString(),
    amount: cart.total,
    currency: "USD",
    settlement_target: settlementInterop ?? "eip155:11155111",
    settlement_chain: "eip155:11155111",
    governed_account: treasury.account ?? "",
  });
  const r = await api<{ steps: Step[]; result: GovernedResult }>("/api/checkout/settle", { indent, cart, payment, shopperJwk: publicJwk });
  return { payment, ...r };
}

export function orderFromQuote(indent: IndentMandate, q: QuoteResult): Order {
  return {
    id: q.cart.mandate_id,
    createdAt: new Date().toISOString(),
    indent,
    cart: q.cart,
    cartHash: q.cartHash,
    decision: q.decision,
    steps: q.steps,
    status: q.decision.decision === "WAIT" ? "watching" : q.decision.decision === "REJECT" ? "failed" : "quoted",
  };
}

export function saveSettled(order: Order, payment: PaymentMandate, steps: Step[], result: GovernedResult) {
  const o: Order = {
    ...order,
    payment,
    steps: [...order.steps, ...steps],
    settlement: result,
    status: result.status === "PENDING" ? "pending_review" : result.status === "COMPLETED" ? "settled" : "failed",
  };
  store.upsertOrder(o);
  return o;
}
