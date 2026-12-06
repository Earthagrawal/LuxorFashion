import { NextResponse } from "next/server";
import { getConcierge, getMerchant } from "@/lib/ens/directory";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const fresh = new URL(req.url).searchParams.has("fresh");
  const [merchant, concierge] = await Promise.allSettled([getMerchant(fresh), getConcierge(fresh)]);
  const v = <T,>(r: PromiseSettledResult<T>) => (r.status === "fulfilled" ? r.value : { error: String((r as PromiseRejectedResult).reason) });
  return NextResponse.json({ merchant: v(merchant), concierge: v(concierge) });
}
