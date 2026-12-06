import { NextResponse, type NextRequest } from "next/server";
import { ownerApprove, ownerCancel, rogueAttempt } from "@/lib/bloxchain/treasury";
import { anchor } from "@/lib/hedera/hcs";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const { action, txId } = (await req.json()) as { action: "approve" | "cancel" | "rogue"; txId?: string };
  try {
    const result =
      action === "approve" ? await ownerApprove(BigInt(txId!)) : action === "cancel" ? await ownerCancel(BigInt(txId!)) : await rogueAttempt();
    const a = await anchor({
      kind: "governance",
      agent: action === "rogue" ? "concierge" : "owner",
      ref: result.hash,
      data: { action, txId: result.txId, status: result.status, reason: result.reason ?? null },
    }).catch(() => null);
    return NextResponse.json({ result, anchor: a });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 400 });
  }
}
