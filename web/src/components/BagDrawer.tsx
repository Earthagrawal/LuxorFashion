"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { getProduct } from "@/data/catalog";
import { quoteById } from "@/lib/agents/pricing";
import type { IndentMandate } from "@/lib/ap2/mandates";
import type { QuoteResult, Step } from "@/lib/agents/orchestrator";
import type { GovernedResult } from "@/lib/bloxchain/treasury";
import { authorizeAndSettle, createIndent, orderFromQuote, requestQuote, saveSettled } from "@/lib/client/checkout";
import { store, useStore, type Order } from "@/lib/client/store";
import { ProductArt } from "./ProductArt";
import { Steps } from "./Steps";
import { MandateChain } from "./MandateChain";
import { cx, Hash, Pill, Spinner, usd } from "./ui";

type Phase = "bag" | "quoting" | "review" | "settling" | "done" | "error";

export function BagDrawer() {
  const params = useSearchParams();
  const router = useRouter();
  const open = params.get("bag") === "1";
  const bag = useStore((s) => s.bag);
  const [phase, setPhase] = useState<Phase>("bag");
  const [running, setRunning] = useState<string | null>(null);
  const [steps, setSteps] = useState<Step[]>([]);
  const [indent, setIndent] = useState<IndentMandate | null>(null);
  const [quote, setQuote] = useState<QuoteResult | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [result, setResult] = useState<GovernedResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    router.replace("?", { scroll: false });
    if (phase === "done" || phase === "error") reset();
  };
  const reset = () => {
    setPhase("bag");
    setSteps([]);
    setQuote(null);
    setIndent(null);
    setOrder(null);
    setResult(null);
    setError(null);
    setRunning(null);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && open && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const lines = useMemo(
    () =>
      bag
        .map((b) => ({ ...b, product: getProduct(b.sku_id)!, quote: quoteById(b.sku_id)! }))
        .filter((l) => l.product),
    [bag],
  );
  const estimate = lines.reduce((s, l) => s + l.quote.price * l.qty, 0);

  async function startCheckout() {
    setError(null);
    setPhase("quoting");
    setSteps([]);
    try {
      setRunning("Signing IndentMandate with your device key (ES256)…");
      const ind = await createIndent({
        query: `Checkout: ${lines.map((l) => `${l.qty}× ${l.product.name}`).join(", ")}`,
        entities: { skus: lines.map((l) => l.sku_id) },
      });
      setIndent(ind);
      setSteps([{ id: "sign", label: "IndentMandate signed on this device", status: "ok", detail: ind.mandate_id }]);
      setRunning("Concierge agent: ENS discovery → A2A cart → x402 signal → decision…");
      const q = await requestQuote(
        ind,
        lines.map((l) => ({ sku_id: l.sku_id, qty: l.qty })),
      );
      setQuote(q);
      setOrder(orderFromQuote(ind, q));
      store.upsertOrder(orderFromQuote(ind, q));
      setSteps((s) => [...s, ...q.steps]);
      setPhase("review");
    } catch (e) {
      setError((e as Error).message);
      setPhase("error");
    } finally {
      setRunning(null);
    }
  }

  async function authorize() {
    if (!indent || !quote || !order) return;
    setPhase("settling");
    try {
      setRunning("Signing PaymentMandate and routing through the governed treasury…");
      const r = await authorizeAndSettle(indent, quote.cart, quote.cartHash, quote.settlementTarget?.interop ?? null);
      setSteps((s) => [...s, { id: "pay", label: "PaymentMandate signed on this device", status: "ok", detail: r.payment.mandate_id }, ...r.steps]);
      setResult(r.result);
      setOrder(saveSettled(order, r.payment, r.steps, r.result));
      if (r.result.status === "COMPLETED" || r.result.status === "PENDING") store.clearBag();
      setPhase("done");
    } catch (e) {
      setError((e as Error).message);
      setPhase("error");
    } finally {
      setRunning(null);
    }
  }

  return (
    <div className={cx("fixed inset-0 z-[70] transition", open ? "pointer-events-auto" : "pointer-events-none")}>
      <div onClick={close} className={cx("absolute inset-0 bg-black/60 backdrop-blur-sm transition-opacity", open ? "opacity-100" : "opacity-0")} />
      <aside
        className={cx(
          "absolute right-0 top-0 flex h-full w-full max-w-[560px] flex-col border-l hairline bg-ink-2 shadow-2xl transition-transform duration-300",
          open ? "translate-x-0" : "translate-x-full",
        )}
      >
        <div className="flex items-center justify-between border-b hairline px-6 py-5">
          <div>
            <div className="eyebrow">Agentic checkout</div>
            <div className="display mt-1 text-2xl">{phase === "bag" ? "Your bag" : phase === "done" ? "Order receipt" : "Concierge at work"}</div>
          </div>
          <button onClick={close} className="grid h-9 w-9 place-items-center rounded-full border hairline text-mute hover:text-ivory" aria-label="Close">
            ✕
          </button>
        </div>

        <div className="scroll-thin flex-1 overflow-y-auto px-6 py-6">
          {phase === "bag" && (
            <>
              {lines.length === 0 ? (
                <div className="py-20 text-center">
                  <div className="display text-2xl">Your bag is empty</div>
                  <p className="mt-2 text-sm text-mute">Ask the concierge for something exquisite.</p>
                </div>
              ) : (
                <ul className="space-y-4">
                  {lines.map((l) => (
                    <li key={l.sku_id} className="flex gap-4 rounded-2xl border hairline p-3">
                      <ProductArt product={l.product} className="h-24 w-24 shrink-0 rounded-xl" />
                      <div className="flex min-w-0 flex-1 flex-col">
                        <div className="display text-lg leading-tight">{l.product.name}</div>
                        <div className="text-xs text-dim">
                          {l.product.color} · {l.product.material ?? l.product.category} · {l.product.size}
                        </div>
                        <div className="mt-auto flex items-center justify-between">
                          <div className="flex items-center gap-2 text-sm">
                            <button className="h-7 w-7 rounded-full border hairline hover:border-gold" onClick={() => store.setQty(l.sku_id, l.qty - 1)}>
                              −
                            </button>
                            <span className="w-5 text-center">{l.qty}</span>
                            <button className="h-7 w-7 rounded-full border hairline hover:border-gold" onClick={() => store.setQty(l.sku_id, Math.min(3, l.qty + 1))}>
                              +
                            </button>
                          </div>
                          <div className="text-right">
                            <div className="text-sm">{usd(l.quote.price * l.qty)}</div>
                            {l.quote.price < l.product.price && <div className="text-[11px] text-dim line-through">{usd(l.product.price * l.qty)}</div>}
                          </div>
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              {lines.length > 0 && (
                <div className="mt-6 rounded-2xl border hairline p-5 text-sm">
                  <Row k="Live estimate" v={usd(estimate)} />
                  <Row k="Settlement" v="Governed treasury · Sepolia" />
                  <Row k="Agent autonomy" v={estimate <= 1000 ? "Routine — settles instantly" : "Above $1,000 — owner review"} />
                  <p className="mt-4 text-xs leading-relaxed text-dim">
                    Your device signs the Indent and Payment mandates. The concierge discovers the merchant on ENS, buys a verified price signal over
                    x402, and settles through a Bloxchain account whose rules it cannot override.
                  </p>
                </div>
              )}
            </>
          )}

          {phase !== "bag" && (
            <div className="space-y-6">
              {quote && <MandateChain indent={indent} cart={quote.cart} cartHash={quote.cartHash} payment={order?.payment ?? null} />}
              <Steps steps={steps} running={running} />
              {quote && phase === "review" && <DecisionCard q={quote} />}
              {phase === "done" && result && <ResultCard result={result} />}
              {error && <div className="rounded-xl border border-bad/40 bg-bad/10 p-4 text-sm text-bad">{error}</div>}
            </div>
          )}
        </div>

        <div className="border-t hairline px-6 py-5">
          {phase === "bag" && (
            <button disabled={!lines.length} onClick={startCheckout} className="btn-gold w-full rounded-full py-3.5 text-sm font-semibold tracking-wide disabled:opacity-40">
              Delegate checkout to concierge
            </button>
          )}
          {phase === "quoting" && (
            <div className="flex items-center justify-center gap-2 py-3 text-sm text-mute">
              <Spinner /> Negotiating with merchant agent…
            </div>
          )}
          {phase === "review" && quote && (
            <div className="flex gap-3">
              <button onClick={reset} className="btn-ghost flex-1 rounded-full py-3.5 text-sm">
                Back
              </button>
              <button
                disabled={quote.decision.decision === "REJECT" || quote.decision.decision === "WAIT"}
                onClick={authorize}
                className="btn-gold flex-[2] rounded-full py-3.5 text-sm font-semibold disabled:opacity-40"
              >
                {quote.decision.decision === "HOLD_FOR_REVIEW" ? `Authorize ${usd(quote.cart.total)} · send to owner review` : `Authorize ${usd(quote.cart.total)}`}
              </button>
            </div>
          )}
          {phase === "settling" && (
            <div className="flex items-center justify-center gap-2 py-3 text-sm text-mute">
              <Spinner /> Settling on Sepolia under GuardController policy…
            </div>
          )}
          {(phase === "done" || phase === "error") && (
            <div className="flex gap-3">
              <button onClick={reset} className="btn-ghost flex-1 rounded-full py-3.5 text-sm">
                {phase === "error" ? "Try again" : "Continue shopping"}
              </button>
              {result?.status === "PENDING" ? (
                <Link href="/treasury" className="btn-gold flex-1 rounded-full py-3.5 text-center text-sm font-semibold">
                  Review as owner
                </Link>
              ) : (
                <Link href="/orders" className="btn-gold flex-1 rounded-full py-3.5 text-center text-sm font-semibold">
                  View orders
                </Link>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between py-1">
      <span className="text-mute">{k}</span>
      <span>{v}</span>
    </div>
  );
}

function DecisionCard({ q }: { q: QuoteResult }) {
  const d = q.decision;
  const tone = d.decision === "BUY_NOW" ? "ok" : d.decision === "HOLD_FOR_REVIEW" ? "warn" : d.decision === "WAIT" ? "gold" : "bad";
  return (
    <div className="rounded-2xl border hairline bg-white/[0.02] p-5">
      <div className="flex items-center justify-between">
        <div className="eyebrow">Autonomous decision</div>
        <Pill tone={tone}>{d.decision.replace(/_/g, " ")}</Pill>
      </div>
      <div className="mt-3 flex items-baseline gap-3">
        <div className="display text-4xl">{usd(q.cart.total)}</div>
        {d.savings_usd > 0 && <div className="text-sm text-ok">saves {usd(d.savings_usd)}</div>}
      </div>
      <ul className="mt-3 space-y-1.5 text-[13px] text-mute">
        {d.rationale.map((r, i) => (
          <li key={i} className="flex gap-2">
            <span className="text-gold">›</span>
            {r}
          </li>
        ))}
      </ul>
    </div>
  );
}

function ResultCard({ result }: { result: GovernedResult }) {
  const pending = result.status === "PENDING";
  return (
    <div className={cx("rounded-2xl border p-5", pending ? "border-warn/40 bg-warn/[0.06]" : "border-ok/40 bg-ok/[0.06]")}>
      <div className="flex items-center justify-between">
        <div className="display text-2xl">{pending ? "Held for your review" : "Settled on-chain"}</div>
        <Pill tone={pending ? "warn" : "ok"} dot>
          {result.status}
        </Pill>
      </div>
      <p className="mt-2 text-sm text-mute">
        {pending
          ? `The agent's request #${result.txId} is time-locked in the governed account. Only the owner can release or cancel it.`
          : "Funds moved from the governed account to the allowlisted Luxor settlement contract, keyed by the CartMandate hash."}
      </p>
      <div className="mt-3">
        <Hash value={result.hash} href={`https://sepolia.etherscan.io/tx/${result.hash}`} head={12} tail={10} />
      </div>
    </div>
  );
}
