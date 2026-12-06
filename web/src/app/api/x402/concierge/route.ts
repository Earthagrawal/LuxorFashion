import { NextResponse, type NextRequest } from "next/server";
import { parseIntent } from "@/lib/agents/concierge";
import { conciergePrice } from "@/lib/agents/economics";
import { decide } from "@/lib/agents/decision";
import { merchantSearch } from "@/lib/agents/orchestrator";
import { ROUTINE_CAP_USD } from "@/lib/bloxchain/treasury";
import { anchor } from "@/lib/hedera/hcs";
import { accountBalances } from "@/lib/hedera/mirror";
import { withPaywall } from "@/lib/hedera/x402-server";
import { CONCIERGE_ENS } from "@/lib/config";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

/**
 * Public, paid concierge service for other agents and buyers.
 * POST { query, target_price? } with an x402 PAYMENT-SIGNATURE header
 * (Hedera testnet USDC). Price adapts to the agent's treasury health.
 */
export async function POST(req: NextRequest) {
  const payTo = process.env.HEDERA_AGENT_ID;
  if (!payTo) return NextResponse.json({ error: "concierge Hedera account not configured" }, { status: 503 });
  const body = (await req.clone().json().catch(() => ({}))) as { query?: string; target_price?: number };
  if (!body.query) return NextResponse.json({ error: "query required" }, { status: 400 });
  const bal = await accountBalances(payTo);
  const { price, tier } = conciergePrice(bal?.usdc ?? null);

  return withPaywall(req, { priceUsd: price, payTo, description: `Luxor concierge curation (${CONCIERGE_ENS})` }, async (paid) => {
    const intent = await parseIntent(body.query!);
    const { results } = await merchantSearch(intent.filters);
    const target = body.target_price ?? intent.target_price;
    const picks = results.slice(0, 5).map((r) => ({
      sku_id: r.product.id,
      name: r.product.name,
      category: r.product.category,
      price: r.quote.price,
      list_price: r.product.price,
      markdown: r.quote.markdown,
      recommendation: decide({
        sku_id: r.product.id,
        name: r.product.name,
        qty: 1,
        current_price: r.quote.price,
        list_price: r.product.price,
        target_price: target ?? null,
        budget_usd: intent.budget_usd,
        in_stock: r.product.inStock,
        auto_cap_usd: ROUTINE_CAP_USD,
        signal_cost_usd: 0,
      }),
    }));
    await anchor({
      kind: "x402.revenue",
      usd: price,
      ref: paid.transaction,
      data: { from: paid.payer, service: "concierge.curate", tier, picks: picks.length },
    }).catch(() => null);
    return { agent: CONCIERGE_ENS, pricing_tier: tier, intent: { ...intent.filters, target_price: target ?? null }, picks };
  });
}

/** Discovery document for the paid service. */
export async function GET() {
  const bal = process.env.HEDERA_AGENT_ID ? await accountBalances(process.env.HEDERA_AGENT_ID) : null;
  return NextResponse.json({
    agent: CONCIERGE_ENS,
    method: "POST",
    body: { query: "string", target_price: "number?" },
    payment: { protocol: "x402", scheme: "exact", network: "hedera:testnet", asset: "USDC 0.0.429274", ...conciergePrice(bal?.usdc ?? null) },
  });
}
