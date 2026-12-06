"use client";

import { useCallback, useEffect, useState } from "react";
import type { AgentProfile } from "@/lib/ens/resolve";
import { explorer } from "@/lib/config";
import { cx, Empty, Hash, Pill, SectionHead, Spinner } from "@/components/ui";

type Res = { merchant: AgentProfile | { error: string }; concierge: AgentProfile | { error: string } };

export default function AgentsPage() {
  const [data, setData] = useState<Res | null>(null);
  const [loading, setLoading] = useState(false);
  const load = useCallback(async (fresh = false) => {
    setLoading(true);
    try {
      setData(await (await fetch(`/api/agents${fresh ? "?fresh=1" : ""}`, { cache: "no-store" })).json());
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-10">
      <SectionHead
        eyebrow="ENSv2 · Sepolia · live resolution"
        title={
          <>
            Agents with names,
            <br />
            <span className="italic gold-text">not endpoints.</span>
          </>
        }
      >
        <button onClick={() => load(true)} className="btn-ghost flex items-center gap-2 rounded-full px-5 py-2.5 text-sm">
          {loading && <Spinner />} Re-resolve from chain
        </button>
      </SectionHead>
      <p className="max-w-3xl text-[15px] leading-relaxed text-mute">
        Luxor hard-codes no agent URLs, keys or payment rails. The concierge reads everything it needs about its counterparty from ENS at
        request time: where to reach it (ENSIP-26), which on-chain registry vouches for it (ENSIP-25), which accounts it operates with signed
        consent (ENSIP-28), and which assets it wants to be paid in (ENSIP-31). Change a record and the fleet re-routes.
      </p>

      <div className="grid gap-6 xl:grid-cols-2">
        {!data && (
          <>
            <div className="skeleton h-[560px] rounded-2xl" />
            <div className="skeleton h-[560px] rounded-2xl" />
          </>
        )}
        {data && <AgentCard role="Merchant / price-signal agent" p={data.merchant} />}
        {data && <AgentCard role="Shopping concierge agent" p={data.concierge} />}
      </div>

      <FlowDiagram />
    </div>
  );
}

function AgentCard({ role, p }: { role: string; p: AgentProfile | { error: string } }) {
  if ("error" in p) return <Empty title="Resolution failed">{p.error}</Empty>;
  const has = !!p.resolver;
  return (
    <div className="card overflow-hidden">
      <div className="relative border-b hairline p-6">
        <div className="pointer-events-none absolute -right-10 -top-16 h-48 w-48 rounded-full bg-ens/10 blur-3xl" />
        <div className="eyebrow">{role}</div>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <a href={explorer.ensName(p.name)} target="_blank" rel="noreferrer" className="display text-3xl hover:text-gold-2">
            {p.name}
          </a>
          {has ? <Pill tone="ok">resolves</Pill> : <Pill tone="bad">no resolver</Pill>}
        </div>
        {p.description && <p className="mt-2 text-sm text-mute">{p.description}</p>}
        <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[12px] text-dim">
          <span>
            addr <Hash value={p.address ?? "—"} href={p.address ? explorer.sepoliaAddr(p.address) : undefined} />
          </span>
          <span>
            resolver <Hash value={p.resolver ?? "—"} href={p.resolver ? explorer.sepoliaAddr(p.resolver) : undefined} />
          </span>
          <span>
            namehash <Hash value={p.node} />
          </span>
        </div>
      </div>

      <Section ensip="ENSIP-26" title="Agent text records">
        <Rec k="agent-context" v={p.context} long />
        {(["a2a", "mcp", "web", "x402"] as const).map((k) => (
          <Rec key={k} k={`agent-endpoint[${k}]`} v={p.endpoints[k] ?? null} link />
        ))}
      </Section>

      <Section ensip="ENSIP-25" title="Registry verification">
        {p.registration ? (
          <div className="space-y-2">
            <Rec k="registry (ERC-7930)" v={p.registration.registry} mono />
            <Rec k="agentId" v={p.registration.agentId} />
            <div className="flex items-center justify-between gap-4 rounded-lg bg-white/[0.02] px-3 py-2">
              <span className="truncate font-mono text-[11px] text-dim">{p.registration.key}</span>
              <Pill tone={p.registration.verified ? "ok" : "bad"}>{p.registration.verified ? "verified" : "unverified"}</Pill>
            </div>
          </div>
        ) : (
          <div className="text-sm text-dim">No registry pointer published.</div>
        )}
      </Section>

      <Section ensip="ENSIP-28" title="Owned accounts · signed consent">
        {p.ownedAccounts.length ? (
          <ul className="space-y-2">
            {p.ownedAccounts.map((a) => (
              <li key={`${a.chainId}-${a.account}`} className="flex items-center justify-between gap-3 rounded-lg bg-white/[0.02] px-3 py-2">
                <div className="min-w-0">
                  <div className="text-[12px] text-mute">{a.chainId === 11155111 ? "Sepolia" : a.chainId === 296 ? "Hedera Testnet" : `chain ${a.chainId}`}</div>
                  <Hash value={a.account} href={a.chainId === 11155111 ? explorer.sepoliaAddr(a.account) : undefined} head={10} tail={8} />
                </div>
                <div className="text-right">
                  <Pill tone={a.verified ? "ok" : "bad"}>{a.verified ? "EIP-712 consent ✓" : (a.reason ?? "invalid")}</Pill>
                  {a.expiresAt && <div className="mt-1 text-[10.5px] text-dim">expires {new Date(a.expiresAt * 1000).toLocaleDateString()}</div>}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <div className="text-sm text-dim">No owned accounts listed.</div>
        )}
      </Section>

      <Section ensip="ENSIP-31" title="Payment preferences · ERC-7930">
        {p.paymentPreference.error && <div className="mb-2 text-sm text-bad">{p.paymentPreference.error}</div>}
        {p.paymentPreference.entries.length ? (
          <ol className="space-y-2">
            {p.paymentPreference.entries.map((e, i) => (
              <li key={e.hex} className="flex items-center justify-between gap-3 rounded-lg bg-white/[0.02] px-3 py-2">
                <div className="flex items-center gap-3">
                  <span className="display text-lg text-gold">{i + 1}</span>
                  <span className="text-[13px]">{e.label}</span>
                </div>
                <Hash value={e.hex} head={10} tail={6} />
              </li>
            ))}
          </ol>
        ) : (
          !p.paymentPreference.error && <div className="text-sm text-dim">No preference published.</div>
        )}
      </Section>

      <Section ensip="AP2" title="Mandate signing key">
        <Rec k="ap2-signing-jwk" v={p.ap2Jwk} mono long />
      </Section>
      <div className="px-6 pb-5 text-right text-[11px] text-dim">resolved {new Date(p.resolvedAt).toLocaleTimeString()} via Universal Resolver</div>
    </div>
  );
}

function Section({ ensip, title, children }: { ensip: string; title: string; children: React.ReactNode }) {
  return (
    <div className="border-b hairline px-6 py-5 last:border-0">
      <div className="mb-3 flex items-center gap-3">
        <Pill tone="ens">{ensip}</Pill>
        <span className="text-[13px] text-ivory/90">{title}</span>
      </div>
      {children}
    </div>
  );
}

function Rec({ k, v, link, mono, long }: { k: string; v: string | null; link?: boolean; mono?: boolean; long?: boolean }) {
  return (
    <div className={cx("grid gap-1 py-1.5 text-[13px]", long ? "" : "sm:grid-cols-[180px_1fr]")}>
      <span className="font-mono text-[11.5px] text-dim">{k}</span>
      {v ? (
        link ? (
          <a href={v} target="_blank" rel="noreferrer" className="truncate text-ivory/90 hover:text-gold-2">
            {v}
          </a>
        ) : (
          <span className={cx("break-all text-ivory/90", mono && "font-mono text-[11.5px]", long && "line-clamp-4")}>{v}</span>
        )
      ) : (
        <span className="text-dim">—</span>
      )}
    </div>
  );
}

function FlowDiagram() {
  const steps = [
    ["Resolve", "concierge reads merchant.luxorfashion.eth via the ENSv2 Universal Resolver"],
    ["Verify", "ENSIP-25 record proves the registry entry; ENSIP-28 proves operating accounts"],
    ["Connect", "A2A JSON-RPC to agent-endpoint[a2a]; CartMandate checked against ap2-signing-jwk"],
    ["Pay", "ENSIP-31 picks Hedera USDC for signals and Sepolia ETH for settlement"],
  ];
  return (
    <div className="card p-6">
      <div className="eyebrow mb-5">How discovery drives every transaction</div>
      <div className="grid gap-4 md:grid-cols-4">
        {steps.map(([t, d], i) => (
          <div key={t} className="relative rounded-xl border hairline p-4">
            <div className="display text-4xl text-gold/70">0{i + 1}</div>
            <div className="mt-2 text-[15px]">{t}</div>
            <div className="mt-1 text-[12.5px] leading-relaxed text-mute">{d}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
