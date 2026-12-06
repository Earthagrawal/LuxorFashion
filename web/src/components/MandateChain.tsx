"use client";

import { useEffect, useState } from "react";
import type { CartMandate, IndentMandate, PaymentMandate } from "@/lib/ap2/mandates";
import { mandateHash } from "@/lib/ap2/canonical";
import { cx, Hash } from "./ui";

/** Indent → Cart → Payment, each node showing its signer and canonical hash. */
export function MandateChain({
  indent,
  cart,
  cartHash,
  payment,
}: {
  indent: IndentMandate | null;
  cart: CartMandate | null;
  cartHash?: string;
  payment: PaymentMandate | null;
}) {
  const [hashes, setHashes] = useState<{ indent?: string; payment?: string }>({});
  useEffect(() => {
    (async () => {
      setHashes({ indent: indent ? await mandateHash(indent) : undefined, payment: payment ? await mandateHash(payment) : undefined });
    })();
  }, [indent, payment]);
  const nodes = [
    { k: "Indent", by: "Shopper device", h: hashes.indent, on: !!indent },
    { k: "Cart", by: "merchant.luxorfashion.eth", h: cartHash, on: !!cart },
    { k: "Payment", by: "Shopper device", h: hashes.payment, on: !!payment },
  ];
  return (
    <div className="rounded-2xl border hairline p-4">
      <div className="eyebrow mb-3">AP2 mandate chain · ES256</div>
      <div className="grid grid-cols-3 gap-2">
        {nodes.map((n, i) => (
          <div key={n.k} className="relative">
            <div className={cx("rounded-xl border p-3 transition", n.on ? "border-gold/45 bg-gold/[0.06]" : "border-line bg-transparent opacity-50")}>
              <div className="flex items-center justify-between">
                <span className="display text-lg">{n.k}</span>
                <span className={cx("text-[10px]", n.on ? "text-ok" : "text-dim")}>{n.on ? "signed" : "—"}</span>
              </div>
              <div className="mt-1 truncate text-[10.5px] text-dim">{n.by}</div>
              <div className="mt-1.5">{n.h ? <Hash value={n.h} head={6} tail={4} /> : <span className="font-mono text-[11px] text-dim">0x…</span>}</div>
            </div>
            {i < 2 && <span className="absolute -right-2 top-1/2 z-10 -translate-y-1/2 text-gold">›</span>}
          </div>
        ))}
      </div>
    </div>
  );
}
