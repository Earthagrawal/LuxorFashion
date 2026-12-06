import { GoogleGenAI } from "@google/genai";
import { CATEGORIES, COLOR_SWATCH } from "@/data/catalog";
import type { SearchFilters } from "./merchant";

export type ParsedIntent = {
  filters: SearchFilters;
  budget_usd: number | null;
  /** Target price for a conditional (price-drop) order, if the shopper asked for one. */
  target_price: number | null;
  reply: string;
  engine: "gemini" | "rules";
};

const COLORS = Object.keys(COLOR_SWATCH);
const OCCASIONS = ["Evening Wear", "Business", "Casual Luxury", "Everyday Luxury", "Sporty Luxury", "Travel", "Festive"];

const SYSTEM = `You are the Luxor concierge, a discreet luxury fashion shopping agent.
Extract structured search filters from the shopper's request.
Allowed categories: ${CATEGORIES.join(" | ")}.
Allowed colors: ${COLORS.join(" | ")}.
Allowed occasions: ${OCCASIONS.join(" | ")}.
gender: Men | Women | null.
If the shopper mentions a budget ("under $800"), set budget_usd and max_price.
If they want to buy only when the price drops ("buy if it drops to 600", "wait for a sale"), set target_price.
keywords: up to 5 descriptive words (materials, item types like sneaker, tote, jacket).
reply: one elegant sentence (max 30 words) acknowledging the request, no prices invented.`;

const SCHEMA = {
  type: "object",
  properties: {
    category: { type: "string", nullable: true },
    color: { type: "string", nullable: true },
    gender: { type: "string", nullable: true },
    occasion: { type: "string", nullable: true },
    material: { type: "string", nullable: true },
    max_price: { type: "number", nullable: true },
    budget_usd: { type: "number", nullable: true },
    target_price: { type: "number", nullable: true },
    keywords: { type: "array", items: { type: "string" } },
    reply: { type: "string" },
  },
  required: ["keywords", "reply"],
};

let client: GoogleGenAI | null = null;
function gemini(): GoogleGenAI | null {
  if (!process.env.GEMINI_API_KEY) return null;
  client ??= new GoogleGenAI({ apiKey: process.env.GEMINI_API_KEY });
  return client;
}

export async function parseIntent(query: string): Promise<ParsedIntent> {
  const ai = gemini();
  if (ai) {
    try {
      const res = await ai.models.generateContent({
        model: process.env.GEMINI_MODEL ?? "gemini-3.5-flash-lite",
        contents: query,
        config: { systemInstruction: SYSTEM, responseMimeType: "application/json", responseSchema: SCHEMA, temperature: 0.2 },
      });
      const j = JSON.parse(res.text ?? "{}") as Record<string, unknown>;
      const pick = (k: string, allowed?: string[]) => {
        const v = j[k];
        if (typeof v !== "string" || !v) return null;
        if (!allowed) return v;
        return allowed.find((a) => a.toLowerCase() === v.toLowerCase()) ?? null;
      };
      const num = (k: string) => (typeof j[k] === "number" && (j[k] as number) > 0 ? (j[k] as number) : null);
      const budget = num("budget_usd") ?? num("max_price");
      return {
        filters: {
          category: pick("category", CATEGORIES),
          color: pick("color", COLORS),
          gender: pick("gender", ["Men", "Women"]),
          occasion: pick("occasion", OCCASIONS),
          material: pick("material"),
          max_price: budget,
          keywords: Array.isArray(j.keywords) ? (j.keywords as string[]).slice(0, 5) : [],
        },
        budget_usd: budget,
        target_price: num("target_price"),
        reply: typeof j.reply === "string" ? j.reply : "Here is what I curated for you.",
        engine: "gemini",
      };
    } catch {
      // fall through to the deterministic parser
    }
  }
  return parseRules(query);
}

/** Deterministic parser used when the LLM is unavailable or rate-limited. */
export function parseRules(query: string): ParsedIntent {
  const q = query.toLowerCase();
  const find = (list: string[]) => list.find((x) => q.includes(x.toLowerCase().split(" ")[0])) ?? null;
  const money = [...q.matchAll(/\$?\s?(\d{2,5})(?:\s?(?:usd|dollars|\$))?/g)].map((m) => Number(m[1]));
  const dropMatch = q.match(/(?:drop|falls?|sale|below|under)\D{0,12}(\d{2,5})/);
  const wantsDrop = /drop|falls?|wait|sale|cheaper/.test(q);
  const category =
    CATEGORIES.find((c) => q.includes(c.toLowerCase().split(/[ ,&(]/)[0].replace(/s$/, ""))) ??
    (/(sneaker|shoe|pump|derby)/.test(q) ? "Shoes" : /(bag|tote|clutch|crossbody)/.test(q) ? "Handbags" : /(jacket|coat|blouson|bomber)/.test(q) ? "Jackets & Outerwear" : /(dress|gown)/.test(q) ? "Dresses" : /(watch)/.test(q) ? "Watches" : null);
  const budget = !wantsDrop && money.length ? Math.max(...money) : null;
  return {
    filters: {
      category,
      color: find(COLORS),
      gender: /\b(women|woman|her|ladies)\b/.test(q) ? "Women" : /\b(men|man|him|gents)\b/.test(q) ? "Men" : null,
      occasion: find(OCCASIONS),
      material: null,
      max_price: budget,
      keywords: q.split(/\W+/).filter((w) => w.length > 3).slice(0, 5),
    },
    budget_usd: budget,
    target_price: wantsDrop && dropMatch ? Number(dropMatch[1]) : null,
    reply: "Here is a curated edit from the Luxor merchant, priced live.",
    engine: "rules",
  };
}
