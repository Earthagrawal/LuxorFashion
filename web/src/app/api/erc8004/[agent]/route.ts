import { NextResponse, type NextRequest } from "next/server";
import { CONCIERGE_ENS, MERCHANT_ENS } from "@/lib/config";

export const runtime = "nodejs";

const REGISTRY = "eip155:11155111:0x8004A818BFB912233c491871b3d84c89A494BD9e";

/** ERC-8004 agent registration file (tokenURI target) for each Luxor agent. */
export async function GET(req: NextRequest, ctx: { params: Promise<{ agent: string }> }) {
  const { agent } = await ctx.params;
  const origin = req.nextUrl.origin;
  const merchant = agent === "merchant";
  if (!merchant && agent !== "concierge") return NextResponse.json({ error: "unknown agent" }, { status: 404 });
  const ens = merchant ? MERCHANT_ENS : CONCIERGE_ENS;
  const agentId = merchant ? process.env.ERC8004_MERCHANT_ID : process.env.ERC8004_CONCIERGE_ID;
  return NextResponse.json({
    type: "https://eips.ethereum.org/EIPS/eip-8004#registration-v1",
    name: ens,
    description: merchant
      ? "Luxor merchant agent — live luxury inventory, ES256-signed AP2 CartMandates and paid price signals over x402."
      : "Luxor concierge — autonomous luxury shopping agent that earns over x402, buys signals, and settles through a governed treasury.",
    image: `${origin}/icon.svg`,
    services: [
      { name: "ENS", endpoint: ens },
      { name: "A2A", endpoint: `${origin}/api/a2a/merchant`, version: "0.3.0" },
      { name: "x402", endpoint: merchant ? `${origin}/api/x402/merchant-signal` : `${origin}/api/x402/concierge` },
      { name: "web", endpoint: origin },
    ].filter((s) => merchant || s.name !== "A2A"),
    registrations: agentId ? [{ agentId: Number(agentId), agentRegistry: REGISTRY }] : [],
    supportedTrust: ["reputation", "crypto-economic"],
    x402Support: true,
    active: true,
  });
}
