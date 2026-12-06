import { NextResponse } from "next/server";
import { treasurySnapshot } from "@/lib/bloxchain/treasury";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  try {
    return NextResponse.json(await treasurySnapshot());
  } catch (e) {
    return NextResponse.json({ ready: false, error: (e as Error).message }, { status: 500 });
  }
}
