import { NextResponse, type NextRequest } from "next/server";
import { signedSignal } from "@/lib/agents/merchant";
import { withPaywall } from "@/lib/hedera/x402-server";
import { SIGNAL_PRICE_USD } from "@/lib/agents/economics";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";


/** Merchant / price-signal agent: sells signed live quotes for $0.01 USDC on Hedera. */
export async function POST(req: NextRequest) {
  const payTo = process.env.HEDERA_MERCHANT_ID;
  if (!payTo) return NextResponse.json({ error: "merchant Hedera account not configured" }, { status: 503 });
  const body = (await req.json().catch(() => ({}))) as { sku_ids?: string[]; markdown_pct?: number };
  const ids = (body.sku_ids ?? []).slice(0, 10);
  if (!ids.length) return NextResponse.json({ error: "sku_ids required" }, { status: 400 });
  return withPaywall(req, { priceUsd: SIGNAL_PRICE_USD, payTo, description: "Luxor signed live price & inventory signal" }, async () => ({
    signal: await signedSignal(ids, Math.min(40, Math.max(0, Number(body.markdown_pct ?? 0)))),
  }));
}
