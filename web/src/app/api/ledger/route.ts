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
  // P&L from on-ledger USDC flows of the agent account (source of truth) …
  const revenue = transfers.filter((t) => t.usdc > 0 && t.result === "SUCCESS").reduce((s, t) => s + t.usdc, 0);
  const spend = transfers.filter((t) => t.usdc < 0 && t.result === "SUCCESS").reduce((s, t) => s - t.usdc, 0);
  // … plus HCS fees the agent paid for its own audit trail.
  const hcsFees = events.filter((e) => e.payer === agentId).length * HCS_FEE_USD;
  const counterparties = new Set(transfers.filter((t) => t.usdc > 0 && t.counterparty).map((t) => t.counterparty));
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
    transfers,
    events,
  });
}
