"use client";

import { useEffect, useMemo, useState } from "react";
import { explorer } from "@/lib/config";
import { cx, Empty, Hash, Pill, SectionHead, Stat, usd } from "@/components/ui";

type Ev = { kind: string; sequence: number; consensus: string; at: string; agent: string; usd?: number; ref?: string; data: Record<string, unknown>; payer: string };
type Transfer = { id: string; at: string; usdc: number; counterparty: string | null; result: string; kind?: string };
const FLOW_LABEL: Record<string, string> = { "x402.revenue": "x402 revenue", "x402.cost": "x402 signal cost", funding: "Treasury funding", transfer: "Transfer" };
type Ledger = {
  topic: string | null;
  agent: { id: string | null; balance: { hbar: number; usdc: number } | null };
  merchant: { id: string | null; balance: { hbar: number; usdc: number } | null };
  pnl: { revenue: number; spend: number; hcsFees: number; net: number; payingCounterparties: number; pricing: { price: number; tier: string } };
  transfers: Transfer[];
  events: Ev[];
};

const KIND: Record<string, { label: string; tone: "ok" | "bad" | "gold" | "ens" | "hedera" | "warn" | "mute" }> = {
  "mandate.indent": { label: "Indent mandate", tone: "ens" },
  "mandate.cart": { label: "Cart mandate", tone: "ens" },
  "mandate.payment": { label: "Payment mandate", tone: "ens" },
  decision: { label: "Decision", tone: "gold" },
  "x402.revenue": { label: "Revenue", tone: "ok" },
  "x402.cost": { label: "Cost", tone: "bad" },
  settlement: { label: "Settlement", tone: "hedera" },
  governance: { label: "Governance", tone: "warn" },
};

const FILTERS = ["all", "economics", "mandates", "decisions", "settlement"] as const;

export default function LedgerPage() {
  const [l, setL] = useState<Ledger | null>(null);
  const [f, setF] = useState<(typeof FILTERS)[number]>("all");
  useEffect(() => {
    const load = () => fetch("/api/ledger", { cache: "no-store" }).then((r) => r.json()).then(setL).catch(() => null);
    load();
    const i = setInterval(load, 8_000);
    return () => clearInterval(i);
  }, []);

  const events = useMemo(() => {
    const e = l?.events ?? [];
    if (f === "economics") return e.filter((x) => x.kind.startsWith("x402"));
    if (f === "mandates") return e.filter((x) => x.kind.startsWith("mandate"));
    if (f === "decisions") return e.filter((x) => x.kind === "decision");
    if (f === "settlement") return e.filter((x) => x.kind === "settlement" || x.kind === "governance");
    return e;
  }, [l, f]);

  const margin = l && l.pnl.revenue > 0 ? Math.round((l.pnl.net / l.pnl.revenue) * 100) : null;

  return (
    <div className="space-y-10">
      <SectionHead
        eyebrow="Hedera Consensus Service · x402 economy"
        title={
          <>
            An agent that
            <br />
            <span className="italic gold-text">keeps its own books.</span>
          </>
        }
      >
        {l?.topic && (
          <a href={explorer.hashscanTopic(l.topic)} target="_blank" rel="noreferrer" className="btn-ghost rounded-full px-5 py-2.5 text-sm">
            Topic {l.topic} on HashScan ↗
          </a>
        )}
      </SectionHead>

      {!l && <div className="skeleton h-40 rounded-2xl" />}
      {l && (
        <>
          <div className="grid gap-4 md:grid-cols-5">
            <Stat label="Revenue (x402)" value={usd(l.pnl.revenue, 2)} sub={`${l.pnl.payingCounterparties} paying counterparties`} tone="ok" />
            <Stat label="Spend (signals)" value={usd(l.pnl.spend, 2)} sub="paid to merchant agent over x402" tone="bad" />
            <Stat label="HCS fees" value={usd(l.pnl.hcsFees, 3)} sub="audit trail paid by the agent" />
            <Stat label="Net P&L" value={`${l.pnl.net >= 0 ? "+" : ""}${usd(l.pnl.net, 2)}`} sub={margin !== null ? `${margin}% margin` : "awaiting first sale"} tone={l.pnl.net >= 0 ? "ok" : "bad"} />
            <Stat label="Concierge price" value={usd(l.pnl.pricing.price, 2)} sub={`adaptive tier: ${l.pnl.pricing.tier}`} tone="gold" />
          </div>

          <div className="grid gap-6 lg:grid-cols-[0.9fr_1.1fr]">
            <div className="space-y-6">
              <div className="card p-6">
                <div className="eyebrow mb-4">Economic model</div>
                <div className="space-y-3 text-[13px]">
                  <Flow from="External buyers & agents" to="concierge.luxorfashion.eth" amt={`${usd(l.pnl.pricing.price, 2)} / curation`} tone="ok" />
                  <Flow from="concierge.luxorfashion.eth" to="merchant.luxorfashion.eth" amt="$0.01 / signed price signal" tone="bad" />
                  <Flow from="concierge.luxorfashion.eth" to="Hedera HCS" amt="≈$0.0008 / audit record" tone="bad" />
                </div>
                <p className="mt-5 text-[12.5px] leading-relaxed text-mute">
                  The concierge earns USDC for curation, spends part of it buying verified market data from the merchant agent, and pays for its own
                  audit trail. Prices adapt to treasury health: as the float falls it raises its fee to protect its margin.
                </p>
              </div>
              <div className="card p-6">
                <div className="eyebrow mb-4">Agent wallets · Hedera Testnet</div>
                <Wallet name="Concierge" id={l.agent.id} b={l.agent.balance} />
                <Wallet name="Merchant signal agent" id={l.merchant.id} b={l.merchant.balance} />
              </div>
              <div className="card overflow-hidden">
                <div className="border-b hairline px-6 py-4">
                  <div className="eyebrow">USDC flows · mirror node</div>
                </div>
                {l.transfers.length === 0 ? (
                  <div className="p-6 text-sm text-dim">No USDC movements yet.</div>
                ) : (
                  <ul className="divide-y divide-line">
                    {l.transfers.slice(0, 12).map((t) => (
                      <li key={t.id} className="flex items-center justify-between gap-3 px-6 py-3 text-[13px]">
                        <div>
                          <div className={t.kind === "funding" ? "text-ivory" : t.usdc > 0 ? "text-ok" : "text-bad"}>
                            {t.usdc > 0 ? "+" : ""}
                            {t.usdc.toFixed(2)} USDC
                          </div>
                          <div className="text-[11.5px] text-dim">
                            {t.kind ? `${FLOW_LABEL[t.kind] ?? t.kind} · ` : ""}
                            {t.usdc > 0 ? "from" : "to"} {t.counterparty ?? "—"} · {new Date(Number(t.at.split(".")[0]) * 1000).toLocaleString()}
                          </div>
                        </div>
                        <Hash value={t.id} href={explorer.hashscanTx(t.id)} head={10} tail={6} />
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <div className="card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b hairline px-6 py-4">
                <div className="eyebrow">Immutable audit trail</div>
                <div className="flex gap-1">
                  {FILTERS.map((x) => (
                    <button key={x} onClick={() => setF(x)} className={cx("rounded-full px-3 py-1 text-[11.5px] capitalize", f === x ? "bg-white/[0.08] text-ivory" : "text-dim hover:text-ivory")}>
                      {x}
                    </button>
                  ))}
                </div>
              </div>
              {events.length === 0 ? (
                <div className="p-6">
                  <Empty title="No records yet">Every mandate, decision and payment is written here as it happens.</Empty>
                </div>
              ) : (
                <ol className="scroll-thin max-h-[880px] divide-y divide-line overflow-y-auto">
                  {events.map((e) => {
                    const k = KIND[e.kind] ?? { label: e.kind, tone: "mute" as const };
                    return (
                      <li key={e.sequence} className="px-6 py-4">
                        <div className="flex items-center justify-between gap-3">
                          <div className="flex items-center gap-3">
                            <span className="font-mono text-[11px] text-dim">#{e.sequence}</span>
                            <Pill tone={k.tone}>{k.label}</Pill>
                            {typeof e.usd === "number" && <span className={cx("text-[13px]", e.kind === "x402.revenue" ? "text-ok" : "text-bad")}>{e.kind === "x402.revenue" ? "+" : "−"}{usd(e.usd, 2)}</span>}
                          </div>
                          <span className="text-[11.5px] text-dim">{new Date(e.at).toLocaleString()}</span>
                        </div>
                        <EventBody e={e} />
                        {e.ref && (
                          <div className="mt-1.5">
                            <Hash value={e.ref} href={e.kind === "settlement" || e.kind === "governance" ? explorer.sepoliaTx(e.ref) : e.ref.includes("@") ? explorer.hashscanTx(e.ref.replace(/^(\d+\.\d+\.\d+)@(\d+)\.(\d+)$/, (_, a, b, c) => `${a}-${b}-${c.padStart(9, "0")}`)) : undefined} head={10} tail={8} />
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function EventBody({ e }: { e: Ev }) {
  const d = e.data;
  if (e.kind === "decision")
    return (
      <div className="mt-2">
        <div className="text-[13px]">
          <span className="text-gold-2">{String(d.decision).replace(/_/g, " ")}</span> · {usd(Number(d.amount ?? 0))}
          {Number(d.savings) > 0 && <span className="text-ok"> · saved {usd(Number(d.savings))}</span>}
        </div>
        {Array.isArray(d.rationale) && (
          <ul className="mt-1 space-y-0.5 text-[12px] text-mute">
            {(d.rationale as string[]).map((r, i) => (
              <li key={i}>› {r}</li>
            ))}
          </ul>
        )}
      </div>
    );
  return (
    <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-0.5 text-[12px] text-mute">
      {Object.entries(d)
        .filter(([, v]) => v !== null && typeof v !== "object")
        .slice(0, 6)
        .map(([k, v]) => (
          <span key={k}>
            <span className="text-dim">{k}</span> {String(v).length > 40 ? `${String(v).slice(0, 18)}…${String(v).slice(-8)}` : String(v)}
          </span>
        ))}
    </div>
  );
}

function Flow({ from, to, amt, tone }: { from: string; to: string; amt: string; tone: "ok" | "bad" }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border hairline p-3">
      <div className="min-w-0 flex-1">
        <div className="truncate">{from}</div>
        <div className="truncate text-[11.5px] text-dim">→ {to}</div>
      </div>
      <span className={cx("whitespace-nowrap text-[12px]", tone === "ok" ? "text-ok" : "text-bad")}>{amt}</span>
    </div>
  );
}

function Wallet({ name, id, b }: { name: string; id: string | null; b: { hbar: number; usdc: number } | null }) {
  return (
    <div className="flex items-center justify-between border-b hairline py-3 last:border-0">
      <div>
        <div className="text-[13px]">{name}</div>
        {id ? (
          <a href={explorer.hashscanAccount(id)} target="_blank" rel="noreferrer" className="font-mono text-[11.5px] text-dim hover:text-gold-2">
            {id}
          </a>
        ) : (
          <span className="text-[11.5px] text-dim">not provisioned</span>
        )}
      </div>
      <div className="text-right text-[13px]">
        <div>{b ? `${b.usdc.toFixed(2)} USDC` : "—"}</div>
        <div className="text-[11.5px] text-dim">{b ? `${b.hbar.toFixed(2)} ℏ` : ""}</div>
      </div>
    </div>
  );
}
