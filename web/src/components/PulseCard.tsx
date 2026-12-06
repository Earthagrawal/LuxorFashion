"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CONCIERGE_ENS } from "@/lib/config";
import { cx, Pill, usd } from "./ui";

type Ledger = {
  topic: string | null;
  agent: { id: string | null; balance: { hbar: number; usdc: number } | null };
  pnl: { revenue: number; spend: number; hcsFees: number; net: number; payingCounterparties: number; pricing: { price: number; tier: string } };
  events: { kind: string; sequence: number; at: string; data: Record<string, unknown> }[];
};
type Treasury = { ready: boolean; balanceEth?: string; pending?: string[]; activity?: unknown[] };

export function PulseCard() {
  const [l, setL] = useState<Ledger | null>(null);
  const [t, setT] = useState<Treasury | null>(null);
  useEffect(() => {
    const load = () => {
      fetch("/api/ledger").then((r) => r.json()).then(setL).catch(() => null);
      fetch("/api/treasury").then((r) => r.json()).then(setT).catch(() => null);
    };
    load();
    const i = setInterval(load, 15_000);
    return () => clearInterval(i);
  }, []);

  const last = l?.events?.[0];
  return (
    <div className="card relative overflow-hidden p-6">
      <div className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-gold/10 blur-3xl" />
      <div className="flex items-center justify-between">
        <div className="eyebrow">Agent pulse</div>
        <Pill tone="ok" dot>
          live
        </Pill>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <div className="grid h-12 w-12 place-items-center rounded-full border border-gold/40 bg-gradient-to-br from-gold/30 to-transparent display text-xl text-gold-2">L</div>
        <div>
          <div className="text-[15px]">{CONCIERGE_ENS}</div>
          <div className="text-xs text-dim">Hedera {l?.agent.id ?? "—"} · ENS-verified</div>
        </div>
      </div>

      <div className="mt-6 grid grid-cols-2 gap-3">
        <Metric label="Net P&L" value={l ? `${l.pnl.net >= 0 ? "+" : ""}${usd(l.pnl.net, 2)}` : "…"} tone={l && l.pnl.net >= 0 ? "ok" : "bad"} />
        <Metric label="USDC float" value={l?.agent.balance ? usd(l.agent.balance.usdc, 2) : "…"} />
        <Metric label="Treasury" value={t?.balanceEth ? `${Number(t.balanceEth).toFixed(4)} ETH` : "…"} />
        <Metric label="Awaiting owner" value={t?.pending ? String(t.pending.length) : "…"} tone={t?.pending?.length ? "warn" : undefined} />
      </div>

      <div className="mt-5 rounded-xl border hairline p-3">
        <div className="flex items-center justify-between text-[11px] text-dim">
          <span>Latest HCS record</span>
          <span>{l?.topic ?? ""}</span>
        </div>
        {last ? (
          <div className="mt-1.5 flex items-center justify-between text-[13px]">
            <span className="text-ivory/90">
              #{last.sequence} · {last.kind}
            </span>
            <span className="text-dim">{new Date(last.at).toLocaleTimeString()}</span>
          </div>
        ) : (
          <div className="mt-1.5 text-[13px] text-dim">awaiting first record</div>
        )}
      </div>

      <div className="mt-5 flex gap-2 text-[12px]">
        <Link href="/ledger" className="btn-ghost flex-1 rounded-full py-2 text-center">
          Ledger
        </Link>
        <Link href="/treasury" className="btn-ghost flex-1 rounded-full py-2 text-center">
          Treasury
        </Link>
        <Link href="/agents" className="btn-ghost flex-1 rounded-full py-2 text-center">
          Identity
        </Link>
      </div>
    </div>
  );
}

function Metric({ label, value, tone }: { label: string; value: string; tone?: "ok" | "bad" | "warn" }) {
  return (
    <div className="rounded-xl border hairline p-3">
      <div className="text-[10.5px] uppercase tracking-wider text-dim">{label}</div>
      <div className={cx("display mt-1 text-2xl", tone === "ok" && "text-ok", tone === "bad" && "text-bad", tone === "warn" && "text-warn")}>{value}</div>
    </div>
  );
}
