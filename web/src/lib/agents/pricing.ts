import { basePrice, CATALOG, getProduct, type Product } from "@/data/catalog";

/**
 * Merchant live-pricing model. Prices move in 10-minute epochs with a
 * deterministic per-SKU walk so that every serverless instance quotes the
 * same number at the same moment, plus occasional flash markdowns.
 */
export const EPOCH_MS = 10 * 60 * 1000;

function hash32(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export type LiveQuote = {
  sku_id: string;
  list_price: number;
  price: number;
  change_pct: number;
  markdown: boolean;
  epoch: number;
  valid_until: string;
};

export function epochOf(t: number) {
  return Math.floor(t / EPOCH_MS);
}

export function quote(p: Product, at = Date.now(), markdownPct = 0): LiveQuote {
  const epoch = epochOf(at);
  const r = hash32(`${p.id}:${epoch}`) / 0xffffffff;
  // ±4% drift, and roughly 1 in 9 epochs a 12–22% flash markdown.
  let factor = 1 + (r - 0.5) * 0.08;
  const flash = hash32(`flash:${p.id}:${epoch}`) % 9 === 0;
  if (flash) factor = 0.78 + r * 0.1;
  if (markdownPct > 0) factor = Math.min(factor, 1 - markdownPct / 100);
  const base = basePrice(p);
  const price = Math.round(base * factor);
  return {
    sku_id: p.id,
    list_price: p.price,
    price,
    change_pct: Math.round(((price - base) / base) * 1000) / 10,
    markdown: flash || markdownPct > 0,
    epoch,
    valid_until: new Date((epoch + 1) * EPOCH_MS).toISOString(),
  };
}

export function quoteById(id: string, at = Date.now(), markdownPct = 0): LiveQuote | null {
  const p = getProduct(id);
  return p ? quote(p, at, markdownPct) : null;
}

export function allQuotes(at = Date.now()): LiveQuote[] {
  return CATALOG.map((p) => quote(p, at));
}
