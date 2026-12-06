"use client";

import { useState } from "react";
import type { Product } from "@/data/catalog";
import { quote } from "@/lib/agents/pricing";
import { createIndent } from "@/lib/client/checkout";
import { store } from "@/lib/client/store";
import { ProductArt } from "./ProductArt";
import { Pill, Spinner, usd } from "./ui";

export function ProductSheet({ product: p, onClose }: { product: Product; onClose: () => void }) {
  const q = quote(p);
  const [target, setTarget] = useState(Math.round(q.price * 0.88));
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);

  async function watch() {
    setBusy(true);
    const indent = await createIndent({
      query: `Buy ${p.name} when it drops to ${usd(target)} or below`,
      entities: { sku_id: p.id, category: p.category },
      budget: Math.max(target, q.price) * 1.0,
      triggers: [{ sku_id: p.id, condition: "price_drop", target }],
    });
    store.upsertWatch({ id: indent.mandate_id, sku_id: p.id, name: p.name, target, createdAt: new Date().toISOString(), indent, status: "watching" });
    setBusy(false);
    setDone("Signed. The concierge now watches this piece and will buy autonomously when your target is met.");
  }

  const facts: [string, string][] = [
    ["Category", `${p.category} · ${p.type}`],
    ["Material", p.material ?? "—"],
    ["Colour", p.color ?? "—"],
    ["Size", p.size],
    ["Season", p.season],
    ["Occasion", p.occasion],
    ["Tier", `${p.tier} · ${p.line} line`],
  ];

  return (
    <div className="fixed inset-0 z-[65] grid place-items-center p-4">
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} />
      <div className="rise relative grid max-h-[92vh] w-full max-w-5xl overflow-hidden rounded-3xl border hairline bg-ink-2 md:grid-cols-2">
        <ProductArt product={p} className="h-full max-h-[92vh] w-full object-cover" />
        <div className="scroll-thin flex flex-col overflow-y-auto p-8">
          <button onClick={onClose} className="ml-auto text-mute hover:text-ivory" aria-label="Close">
            ✕
          </button>
          <div className="eyebrow">{p.id}</div>
          <h3 className="display mt-2 text-4xl leading-tight">{p.name}</h3>
          <div className="mt-4 flex items-baseline gap-3">
            <span className="display text-3xl">{usd(q.price)}</span>
            {q.price < p.price && <span className="text-sm text-dim line-through">{usd(p.price)}</span>}
            {q.markdown && <Pill tone="ok">flash markdown</Pill>}
          </div>
          <div className="mt-1 text-xs text-dim">Live merchant quote · valid until {new Date(q.valid_until).toLocaleTimeString()}</div>

          <dl className="mt-6 grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
            {facts.map(([k, v]) => (
              <div key={k}>
                <dt className="text-[11px] uppercase tracking-wider text-dim">{k}</dt>
                <dd className="text-ivory/90">{v}</dd>
              </div>
            ))}
          </dl>

          <div className="mt-8 flex gap-3">
            <button
              disabled={!p.inStock}
              onClick={() => {
                store.addToBag(p.id);
                onClose();
              }}
              className="btn-gold flex-1 rounded-full py-3 text-sm font-semibold disabled:opacity-40"
            >
              {p.inStock ? "Add to bag" : "Sold out"}
            </button>
          </div>

          <div className="mt-8 rounded-2xl border border-gold/25 bg-gold/[0.04] p-5">
            <div className="flex items-center justify-between">
              <div className="eyebrow text-gold">Conditional purchase</div>
              <Pill tone="hedera">agent-executed</Pill>
            </div>
            <p className="mt-2 text-[13px] text-mute">
              Sign an IndentMandate with a price-drop trigger. The concierge pays for live signals over x402 and buys the moment the price meets your
              target — within your governed treasury&apos;s rules.
            </p>
            <div className="mt-4 flex items-center gap-3">
              <span className="text-sm text-mute">Buy at or below</span>
              <input
                type="number"
                value={target}
                onChange={(e) => setTarget(Number(e.target.value))}
                className="w-28 rounded-full border hairline bg-transparent px-4 py-2 text-sm outline-none focus:border-gold"
              />
              <button disabled={busy || !p.inStock} onClick={watch} className="btn-ghost flex items-center gap-2 rounded-full px-4 py-2 text-sm disabled:opacity-40">
                {busy && <Spinner />} Sign & watch
              </button>
            </div>
            {done && <div className="mt-3 text-[12.5px] text-ok">{done}</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
