import { NextResponse } from "next/server";
import { treasuryConfig } from "@/lib/bloxchain/treasury";
import { hcsConfigured } from "@/lib/hedera/hcs";
import { agentHederaConfigured } from "@/lib/hedera/agent-wallet";
import { CONCIERGE_ENS, MERCHANT_ENS } from "@/lib/config";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  return NextResponse.json({
    ens: { merchant: MERCHANT_ENS, concierge: CONCIERGE_ENS },
    treasury: treasuryConfig().ready,
    hedera: agentHederaConfigured(),
    hcs: hcsConfigured(),
    topic: process.env.HCS_TOPIC_ID ?? null,
    llm: !!process.env.GEMINI_API_KEY,
  });
}
