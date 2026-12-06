"use client";

import Link from "next/link";
import { useState } from "react";
import { getProduct } from "@/data/catalog";
import { explorer } from "@/lib/config";
import { useStore, type Order } from "@/lib/client/store";
import { MandateChain } from "@/components/MandateChain";
import { ProductArt } from "@/components/ProductArt";
import { Steps } from "@/components/Steps";
import { Empty, Hash, Pill, SectionHead, usd } from "@/components/ui";

const STATUS: Record<Order["status"], { label: string; tone: "ok" | "warn" | "gold" | "bad" | "mute" }> = {
  settled: { label: "Settled", tone: "ok" },
  pending_review: { label: "Owner review", tone: "warn" },
  quoted: { label: "Quoted", tone: "mute" },
  watching: { label: "Watching", tone: "gold" },
  failed: { label: "Declined", tone: "bad" },
  cancelled: { label: "Cancelled", tone: "mute" },
};

export default function OrdersPage() {
  const orders = useStore((s) => s.orders);
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="space-y-10">
      <SectionHead eyebrow="Receipts · verifiable end to end" title={<>Your orders</>} />
      {orders.length === 0 && (
        <Empty title="No orders yet">
          Ask the concierge for something and delegate checkout. Every receipt here links to its mandates, its HCS records and its Sepolia
          settlement. <Link href="/" className="text-gold">Visit the atelier →</Link>
        </Empty>
      )}
      <div className="space-y-4">
        {orders.map((o) => {
          const first = getProduct(o.cart.lines[0]?.sku_id);
          const st = STATUS[o.status];
          const isOpen = open === o.id;
          return (
            <div key={o.id} className="card overflow-hidden">
              <button onClick={() => setOpen(isOpen ? null : o.id)} className="flex w-full items-center gap-5 p-4 text-left">
                {first && <ProductArt product={first} className="h-20 w-16 shrink-0 rounded-lg" />}
                <div className="min-w-0 flex-1">
                  <div className="display truncate text-xl">{o.cart.lines.map((l) => `${l.qty > 1 ? `${l.qty}× ` : ""}${l.sku_name}`).join(", ")}</div>
                  <div className="text-[12px] text-dim">
                    {new Date(o.createdAt).toLocaleString()} · {o.decision.decision.replace(/_/g, " ").toLowerCase()}
                  </div>
                </div>
                <div className="text-right">
                  <div className="display text-2xl">{usd(o.cart.total)}</div>
                  <Pill tone={st.tone}>{st.label}</Pill>
                </div>
              </button>
              {isOpen && (
                <div className="grid gap-6 border-t hairline p-6 lg:grid-cols-2">
                  <div className="space-y-4">
                    <MandateChain indent={o.indent} cart={o.cart} cartHash={o.cartHash} payment={o.payment ?? null} />
                    {o.settlement && (
                      <div className="rounded-2xl border hairline p-4 text-[13px]">
                        <div className="eyebrow mb-2">Sepolia settlement</div>
                        <div className="flex items-center justify-between">
                          <span className="text-mute">Governed tx #{o.settlement.txId ?? "—"}</span>
                          <Pill tone={o.settlement.status === "COMPLETED" ? "ok" : "warn"}>{o.settlement.status}</Pill>
                        </div>
                        <div className="mt-2">
                          <Hash value={o.settlement.hash} href={explorer.sepoliaTx(o.settlement.hash)} head={12} tail={10} />
                        </div>
                      </div>
                    )}
                    <div className="rounded-2xl border hairline p-4">
                      <div className="eyebrow mb-2">Decision rationale</div>
                      <ul className="space-y-1 text-[12.5px] text-mute">
                        {o.decision.rationale.map((r, i) => (
                          <li key={i}>› {r}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                  <div>
                    <div className="eyebrow mb-3">Execution trace</div>
                    <Steps steps={o.steps} />
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
