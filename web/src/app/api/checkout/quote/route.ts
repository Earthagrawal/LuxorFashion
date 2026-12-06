import { NextResponse, type NextRequest } from "next/server";
import { quoteOrder } from "@/lib/agents/orchestrator";
import type { IndentMandate, PublicJwk } from "@/lib/ap2/mandates";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const body = (await req.json()) as {
    indent: IndentMandate;
    shopperJwk: PublicJwk;
    lines: { sku_id: string; qty: number }[];
    markdownPct?: number;
  };
  try {
    return NextResponse.json(await quoteOrder(body));
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 400 });
  }
}
