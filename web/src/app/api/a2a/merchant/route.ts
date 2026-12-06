import { NextResponse, type NextRequest } from "next/server";
import { buildCart, merchantPublicJwk, searchCatalog, type SearchFilters } from "@/lib/agents/merchant";
import type { IndentMandate } from "@/lib/ap2/mandates";
import { MERCHANT_ENS } from "@/lib/config";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/** A2A agent card for the Luxor merchant agent. */
export async function GET(req: NextRequest) {
  const origin = req.nextUrl.origin;
  return NextResponse.json({
    protocolVersion: "0.3.0",
    name: "Luxor Merchant Agent",
    ens: MERCHANT_ENS,
    description: "Curated luxury apparel inventory, live pricing and ES256-signed AP2 CartMandates.",
    url: `${origin}/api/a2a/merchant`,
    preferredTransport: "JSONRPC",
    capabilities: { streaming: false, pushNotifications: false },
    defaultInputModes: ["application/json"],
    defaultOutputModes: ["application/json"],
    skills: [
      { id: "catalog.search", name: "Catalog search", description: "Filter and rank the live catalog." },
      { id: "cart.mandate", name: "Signed cart", description: "Return an ES256-signed AP2 CartMandate bound to an IndentMandate." },
      { id: "price.signal", name: "Paid price signal", description: "x402-gated signed price quotes (Hedera USDC).", endpoint: `${origin}/api/x402/merchant-signal` },
    ],
    ap2: { signing: "ES256", jwk: merchantPublicJwk() },
  });
}

type Rpc = { jsonrpc?: "2.0"; id?: string | number; method: string; params: Record<string, unknown> };

export async function POST(req: NextRequest) {
  const body = (await req.json()) as Rpc;
  const reply = (result: unknown) => NextResponse.json({ jsonrpc: "2.0", id: body.id ?? null, result });
  const fail = (code: number, message: string) => NextResponse.json({ jsonrpc: "2.0", id: body.id ?? null, error: { code, message } }, { status: 400 });
  try {
    switch (body.method) {
      case "catalog.search": {
        const results = searchCatalog(body.params.filters as SearchFilters, Number(body.params.limit ?? 8));
        return reply({ merchant: MERCHANT_ENS, results });
      }
      case "cart.mandate": {
        const indent = body.params.indent as IndentMandate;
        const lines = body.params.lines as { sku_id: string; qty: number }[];
        if (!indent || indent.type !== "IndentMandate" || !indent.user_authorization) return fail(-32602, "signed IndentMandate required");
        if (indent.merchant_ens !== MERCHANT_ENS) return fail(-32602, "IndentMandate is addressed to a different merchant");
        const { cart, quotes } = await buildCart(indent, lines, { markdownPct: Number(body.params.markdown_pct ?? 0) });
        return reply({ cart, quotes });
      }
      default:
        return fail(-32601, `unknown method ${body.method}`);
    }
  } catch (e) {
    return fail(-32000, (e as Error).message);
  }
}
