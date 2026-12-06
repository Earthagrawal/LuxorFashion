"use client";

import Link from "next/link";
import { useState } from "react";
import { getProduct } from "@/data/catalog";
import { quote } from "@/lib/agents/pricing";
import type { Step } from "@/lib/agents/orchestrator";
import { authorizeAndSettle, orderFromQuote, requestQuote, saveSettled } from "@/lib/client/checkout";
import { store, useStore, type Watch } from "@/lib/client/store";
import { ProductArt } from "./ProductArt";
import { Steps } from "./Steps";
import { cx, Pill, Spinner, usd } from "./ui";

export function WatchPanel() {
  const watches = useStore((s) => s.watches);
  if (!watches.length) return null;
  return (
    <section className="mt-16">
      <div className="eyebrow mb-3">Autonomous price watches</div>
      <h2 className="display text-3xl md:text-4xl">The concierge is waiting for your price</h2>
      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        {watches.map((w) => (
          <WatchCard key={w.id} w={w} />
        ))}
      </div>
    </section>
  );
}

function WatchCard({ w }: { w: Watch }) {
  const p = getProduct(w.sku_id)!;
  const live = quote(p);
  const [steps, setSteps] = useState<Step[]>([]);
  const [running, setRunning] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<string | null>(null);

  async function run(markdownPct: number) {
    setSteps([]);
    setOutcome(null);
    try {
      setRunning(markdownPct ? "Merchant publishes a flash markdown — agent re-evaluating…" : "Agent buying a fresh price signal over x402…");
      const q = await requestQuote(w.indent, [{ sku_id: w.sku_id, qty: 1 }], markdownPct);
      setSteps(q.steps);
      const order = orderFromQuote(w.indent, q);
      store.upsertOrder(order);
      const price = q.cart.total;
      store.upsertWatch({ ...w, lastChecked: new Date().toISOString(), lastPrice: price });
      if (q.decision.decision === "WAIT" || q.decision.decision === "REJECT") {
        setOutcome(q.decision.rationale.at(-1) ?? "Waiting.");
        return;
      }
      // The signed IndentMandate pre-authorises this purchase; the device co-signs the PaymentMandate.
      setRunning("Target met — signing PaymentMandate and settling through the governed treasury…");
      const r = await authorizeAndSettle(w.indent, q.cart, q.cartHash, q.settlementTarget?.interop ?? null);
      setSteps((s) => [...s, ...r.steps]);
      saveSettled(order, r.payment, r.steps, r.result);
      store.upsertWatch({ ...w, lastChecked: new Date().toISOString(), lastPrice: price, status: r.result.status === "PENDING" ? "held" : "executed" });
      setOutcome(r.result.status === "PENDING" ? "Bought at target — held for owner review (above routine cap)." : `Bought at ${usd(price)} — settled on-chain.`);
    } catch (e) {
      setOutcome((e as Error).message);
    } finally {
      setRunning(null);
    }
  }

  const met = live.price <= w.target;
  return (
    <div className="card overflow-hidden">
      <div className="flex gap-4 p-4">
        <ProductArt product={p} className="h-28 w-24 shrink-0 rounded-xl" />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="display truncate text-xl">{w.name}</div>
            <Pill tone={w.status === "executed" ? "ok" : w.status === "held" ? "warn" : "gold"} dot={w.status === "watching"}>
              {w.status}
            </Pill>
          </div>
          <div className="mt-2 grid grid-cols-3 gap-2 text-[12px]">
            <div>
              <div className="text-dim">Target</div>
              <div className="text-ivory">{usd(w.target)}</div>
            </div>
            <div>
              <div className="text-dim">Live</div>
              <div className={cx(met ? "text-ok" : "text-ivory")}>{usd(live.price)}</div>
            </div>
            <div>
              <div className="text-dim">Gap</div>
              <div className={cx(met ? "text-ok" : "text-warn")}>{met ? "met" : usd(live.price - w.target)}</div>
            </div>
          </div>
          {w.status === "watching" && (
            <div className="mt-3 flex flex-wrap gap-2">
              <button disabled={!!running} onClick={() => run(0)} className="btn-ghost rounded-full px-3.5 py-1.5 text-[12px] disabled:opacity-40">
                Agent check now
              </button>
              <button disabled={!!running} onClick={() => run(22)} className="btn-gold rounded-full px-3.5 py-1.5 text-[12px] font-semibold disabled:opacity-40">
                Merchant flash markdown −22%
              </button>
              <button onClick={() => store.removeWatch(w.id)} className="px-2 text-[12px] text-dim hover:text-bad">
                Remove
              </button>
            </div>
          )}
          {w.status !== "watching" && (
            <Link href={w.status === "held" ? "/treasury" : "/orders"} className="mt-3 inline-block text-[12px] text-gold hover:text-gold-2">
              {w.status === "held" ? "Review in treasury →" : "View order →"}
            </Link>
          )}
        </div>
      </div>
      {(steps.length > 0 || running || outcome) && (
        <div className="border-t hairline bg-black/20 p-4">
          <Steps steps={steps} running={running} />
          {outcome && <div className="mt-3 text-[13px] text-gold-2">{outcome}</div>}
          {running && !steps.length && (
            <div className="mt-1 flex items-center gap-2 text-xs text-dim">
              <Spinner /> working
            </div>
          )}
        </div>
      )}
    </div>
  );
}
