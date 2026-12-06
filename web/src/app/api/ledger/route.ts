import { NextResponse } from "next/server";
import { accountBalances, topicMessages, usdcTransfers } from "@/lib/hedera/mirror";
import { conciergePrice, HCS_FEE_USD } from "@/lib/agents/economics";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const topic = process.env.HCS_TOPIC_ID ?? null;
  const agentId = process.env.HEDERA_AGENT_ID ?? null;
  const merchantId = process.env.HEDERA_MERCHANT_ID ?? null;
  const [events, agentBal, merchantBal, transfers] = await Promise.all([
    topic ? topicMessages(topic, 100) : Promise.resolve([]),
    agentId ? accountBalances(agentId) : Promise.resolve(null),
    merchantId ? accountBalances(merchantId) : Promise.resolve(null),
    agentId ? usdcTransfers(agentId, 100) : Promise.resolve([]),
  ]);
  // Classify each on-ledger USDC movement by the x402 settlement the agent anchored to HCS for it.
  // Only matched settlements count toward P&L; anything else (e.g. treasury top-ups) is funding.
  const toPath = (ref: string) => ref.replace("@", "-").replace(/\.(\d+)$/, "-$1");
  const revenueRefs = new Set(events.filter((e) => e.kind === "x402.revenue" && e.ref).map((e) => toPath(e.ref!)));
  const costRefs = new Set(events.filter((e) => e.kind === "x402.cost" && e.ref).map((e) => toPath(e.ref!)));
  const classified = transfers.map((t) => ({
    ...t,
    kind: revenueRefs.has(t.id) ? "x402.revenue" : costRefs.has(t.id) ? "x402.cost" : t.usdc > 0 ? "funding" : "transfer",
  }));
  const ok = (t: (typeof classified)[number]) => t.result === "SUCCESS";
  const revenue = classified.filter((t) => ok(t) && t.kind === "x402.revenue").reduce((s, t) => s + t.usdc, 0);
  const spend = classified.filter((t) => ok(t) && t.kind === "x402.cost").reduce((s, t) => s - t.usdc, 0);
  // … plus HCS fees the agent paid for its own audit trail.
  const hcsFees = events.filter((e) => e.payer === agentId).length * HCS_FEE_USD;
  const counterparties = new Set(classified.filter((t) => t.kind === "x402.revenue" && t.counterparty).map((t) => t.counterparty));
  return NextResponse.json({
    topic,
    agent: { id: agentId, balance: agentBal },
    merchant: { id: merchantId, balance: merchantBal },
    pnl: {
      revenue: +revenue.toFixed(4),
      spend: +spend.toFixed(4),
      hcsFees: +hcsFees.toFixed(4),
      net: +(revenue - spend - hcsFees).toFixed(4),
      payingCounterparties: counterparties.size,
      pricing: conciergePrice(agentBal?.usdc ?? null),
    },
    transfers: classified,
    events,
  });
}
