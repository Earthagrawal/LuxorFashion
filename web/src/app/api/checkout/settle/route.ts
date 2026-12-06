import { NextResponse, type NextRequest } from "next/server";
import { settleOrder } from "@/lib/agents/orchestrator";
import type { CartMandate, IndentMandate, PaymentMandate, PublicJwk } from "@/lib/ap2/mandates";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const body = (await req.json()) as { indent: IndentMandate; cart: CartMandate; payment: PaymentMandate; shopperJwk: PublicJwk };
  try {
    return NextResponse.json(await settleOrder(body));
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 400 });
  }
}
