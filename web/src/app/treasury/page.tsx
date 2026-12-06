"use client";

import { useCallback, useEffect, useState } from "react";
import { explorer } from "@/lib/config";
import type { GovernedResult } from "@/lib/bloxchain/treasury";
import { useStore } from "@/lib/client/store";
import { api, cx, Empty, Hash, Pill, SectionHead, Spinner, Stat, usd } from "@/components/ui";

type Activity = { txId: string; status: string; kind: string; requester: string; target: string; txHash: string; history: { status: string; txHash: string }[] };
type Snap =
  | { ready: false; factory: string; error?: string }
  | {
      ready: true;
      account: string;
      settlement: string;
      rogue: string;
      factory: string;
      balanceEth: string;
      merchantReceivedEth: string;
      routineCapUsd: number;
      weiPerUsd: string;
      pending: string[];
      activity: Activity[];
      roles: { owner: string | null; agent: string | null; broadcaster: string | null };
    };

export default function TreasuryPage() {
  const [s, setS] = useState<Snap | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [last, setLast] = useState<{ label: string; r: GovernedResult } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const orders = useStore((x) => x.orders);

  const load = useCallback(async () => setS(await api<Snap>("/api/treasury").catch((e) => ({ ready: false, factory: "", error: String(e) }) as Snap)), []);
  useEffect(() => {
    load();
    const i = setInterval(load, 20_000);
    return () => clearInterval(i);
  }, [load]);

  async function act(action: "approve" | "cancel" | "rogue", txId?: string) {
    setBusy(`${action}${txId ?? ""}`);
    setErr(null);
    try {
      const { result } = await api<{ result: GovernedResult }>("/api/treasury/action", { action, txId });
      setLast({ label: action === "rogue" ? "Rogue agent attempt" : action === "approve" ? `Owner approved #${txId}` : `Owner cancelled #${txId}`, r: result });
      await load();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const orderFor = (txId: string) => orders.find((o) => o.settlement?.txId === txId);

  return (
    <div className="space-y-10">
      <SectionHead
        eyebrow="Bloxchain Protocol · governed BasicAccount · Sepolia"
        title={
          <>
            The agent shops.
            <br />
            <span className="italic gold-text">The contract decides.</span>
          </>
        }
      >
        <button onClick={() => act("rogue")} disabled={!s?.ready || !!busy} className="flex items-center gap-2 rounded-full border border-bad/50 bg-bad/10 px-5 py-2.5 text-sm text-bad hover:bg-bad/20 disabled:opacity-40">
          {busy === "rogue" && <Spinner />} Simulate rogue agent
        </button>
      </SectionHead>

      {s && !s.ready && (
        <Empty title="Treasury not provisioned">Run scripts/deploy-bloxchain-account.ts to mint the governed account from the official BasicFactory {s.factory}.</Empty>
      )}
      {!s && <div className="skeleton h-40 rounded-2xl" />}

      {s?.ready && (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Stat label="Treasury balance" value={`${Number(s.balanceEth).toFixed(5)} ETH`} sub={<Hash value={s.account} href={explorer.sepoliaAddr(s.account)} />} />
            <Stat label="Routine cap" value={usd(s.routineCapUsd)} sub="agent settles autonomously below this" tone="gold" />
            <Stat label="Awaiting owner" value={s.pending.length} sub="time-locked requests" tone={s.pending.length ? "bad" : undefined} />
            <Stat label="Paid to merchant" value={`${Number(s.merchantReceivedEth).toFixed(5)} ETH`} sub="payee of the allowlisted contract" />
          </div>

          {last && (
            <div className={cx("rise rounded-2xl border p-5", last.r.status === "REVERTED" ? "border-bad/50 bg-bad/[0.07]" : last.r.status === "CANCELLED" ? "border-line-2" : "border-ok/40 bg-ok/[0.05]")}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="display text-2xl">{last.label}</div>
                <Pill tone={last.r.status === "REVERTED" ? "bad" : last.r.status === "COMPLETED" ? "ok" : "mute"}>{last.r.status}</Pill>
              </div>
              {last.r.status === "REVERTED" && (
                <p className="mt-2 text-sm text-mute">
                  The agent tried to route {usd(480)} to a non-allowlisted settlement contract. GuardController rejected it on-chain with{" "}
                  <span className="font-mono text-bad">{last.r.reason}</span> — the transaction was mined and reverted; no funds moved.
                </p>
              )}
              <div className="mt-3">
                <Hash value={last.r.hash} href={explorer.sepoliaTx(last.r.hash)} head={14} tail={10} />
              </div>
            </div>
          )}
          {err && <div className="rounded-xl border border-bad/40 bg-bad/10 p-4 text-sm text-bad">{err}</div>}

          <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
            {/* Policy */}
            <div className="card p-6">
              <div className="eyebrow mb-4">On-chain policy</div>
              <div className="space-y-3">
                <Role who="Owner · human shopper" addr={s.roles.owner} rights="Approves or cancels held orders · signs all configuration" tone="gold" />
                <Role who="SHOPPING_AGENT role" addr={s.roles.agent} rights="May sign settleRoutine · may only request settleReviewed" tone="hedera" />
                <Role who="Broadcaster" addr={s.roles.broadcaster} rights="Relays signed meta-transactions · cannot originate payments" tone="mute" />
              </div>
              <div className="mt-6 space-y-2 text-[13px]">
                <Rule ok>
                  Allowlisted target: <Hash value={s.settlement} href={explorer.sepoliaAddr(s.settlement)} /> <span className="text-dim">(LuxorSettlement)</span>
                </Rule>
                <Rule ok>settleRoutine(bytes32) ≤ {usd(s.routineCapUsd)} — executes immediately</Rule>
                <Rule ok>settleReviewed(bytes32) — 24h time-lock, owner approval required</Rule>
                <Rule>
                  Any other target — reverted by GuardController (e.g. <Hash value={s.rogue} href={explorer.sepoliaAddr(s.rogue)} />)
                </Rule>
              </div>
              <div className="mt-6 text-[11.5px] text-dim">
                Account minted from official BasicFactory <Hash value={s.factory} href={explorer.sepoliaAddr(s.factory)} />
              </div>
            </div>

            {/* Review queue */}
            <div className="card p-6">
              <div className="flex items-center justify-between">
                <div className="eyebrow">Review-before-settle queue</div>
                <Pill tone={s.pending.length ? "warn" : "ok"} dot={!!s.pending.length}>
                  {s.pending.length} pending
                </Pill>
              </div>
              {s.pending.length === 0 && (
                <div className="py-12 text-center text-sm text-dim">Nothing awaiting review. Orders above {usd(s.routineCapUsd)} will appear here.</div>
              )}
              <ul className="mt-4 space-y-3">
                {s.pending.map((id) => {
                  const o = orderFor(id);
                  const a = s.activity.find((x) => x.txId === id);
                  return (
                    <li key={id} className="rounded-xl border border-warn/30 bg-warn/[0.04] p-4">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="text-[12px] text-dim">Request #{id}</div>
                          <div className="display text-xl">{o ? o.cart.lines.map((l) => l.sku_name).join(", ") : "Agent settlement request"}</div>
                          {o && <div className="text-sm text-gold-2">{usd(o.cart.total)}</div>}
                          {a && <Hash value={a.txHash} href={explorer.sepoliaTx(a.txHash)} />}
                        </div>
                        <div className="flex shrink-0 flex-col gap-2">
                          <button disabled={!!busy} onClick={() => act("approve", id)} className="btn-gold flex items-center justify-center gap-2 rounded-full px-4 py-2 text-[12px] font-semibold">
                            {busy === `approve${id}` && <Spinner />} Approve
                          </button>
                          <button disabled={!!busy} onClick={() => act("cancel", id)} className="btn-ghost flex items-center justify-center gap-2 rounded-full px-4 py-2 text-[12px]">
                            {busy === `cancel${id}` && <Spinner />} Cancel
                          </button>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          </div>

          {/* Activity */}
          <div className="card overflow-hidden">
            <div className="flex items-center justify-between border-b hairline px-6 py-4">
              <div className="eyebrow">Governed activity · TransactionEvent log</div>
              <a className="text-[12px] text-gold hover:text-gold-2" href={explorer.sepoliaAddr(s.account)} target="_blank" rel="noreferrer">
                Etherscan ↗
              </a>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead className="text-left text-[10.5px] uppercase tracking-wider text-dim">
                  <tr>
                    <th className="px-6 py-3">#</th>
                    <th className="px-3 py-3">Operation</th>
                    <th className="px-3 py-3">Lifecycle</th>
                    <th className="px-3 py-3">Requester</th>
                    <th className="px-6 py-3">Tx</th>
                  </tr>
                </thead>
                <tbody>
                  {s.activity.map((a) => (
                    <tr key={a.txId} className="border-t hairline">
                      <td className="px-6 py-3 font-mono text-dim">{a.txId}</td>
                      <td className="px-3 py-3">{a.kind === "routine" ? "settleRoutine" : a.kind === "reviewed" ? "settleReviewed" : a.kind === "config" ? "policy configuration" : "operation"}</td>
                      <td className="px-3 py-3">
                        <div className="flex flex-wrap gap-1">
                          {a.history.map((h, i) => (
                            <a key={i} href={explorer.sepoliaTx(h.txHash)} target="_blank" rel="noreferrer">
                              <Pill tone={h.status === "COMPLETED" ? "ok" : h.status === "PENDING" ? "warn" : h.status === "CANCELLED" ? "mute" : "bad"}>{h.status}</Pill>
                            </a>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <Hash value={a.requester} />
                      </td>
                      <td className="px-6 py-3">
                        <Hash value={a.txHash} href={explorer.sepoliaTx(a.txHash)} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Role({ who, addr, rights, tone }: { who: string; addr: string | null; rights: string; tone: "gold" | "hedera" | "mute" }) {
  return (
    <div className="flex items-start justify-between gap-3 rounded-xl border hairline p-3">
      <div>
        <div className="text-[13px]">{who}</div>
        <div className="text-[12px] text-dim">{rights}</div>
      </div>
      <Pill tone={tone}>{addr ? `${addr.slice(0, 6)}…${addr.slice(-4)}` : "—"}</Pill>
    </div>
  );
}

function Rule({ ok, children }: { ok?: boolean; children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2">
      <span className={cx("mt-0.5", ok ? "text-ok" : "text-bad")}>{ok ? "✓" : "✕"}</span>
      <span className="text-mute">{children}</span>
    </div>
  );
}
