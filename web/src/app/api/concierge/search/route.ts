import { NextResponse, type NextRequest } from "next/server";
import { parseIntent } from "@/lib/agents/concierge";
import { merchantSearch } from "@/lib/agents/orchestrator";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  const { query } = (await req.json()) as { query?: string };
  if (!query || query.length > 500) return NextResponse.json({ error: "query required (≤500 chars)" }, { status: 400 });
  const intent = await parseIntent(query);
  try {
    const { results, discovery } = await merchantSearch(intent.filters);
    return NextResponse.json({ intent, results, discovery });
  } catch (e) {
    return NextResponse.json({ intent, results: [], error: (e as Error).message }, { status: 502 });
  }
}
