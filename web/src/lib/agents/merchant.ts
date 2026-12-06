import { CATALOG, getProduct, type Product } from "@/data/catalog";
import { MERCHANT_ENS } from "@/lib/config";
import {
  mandateHash,
  newId,
  publicFromPrivate,
  signMandate,
  signPayload,
  type CartMandate,
  type IndentMandate,
} from "@/lib/ap2/mandates";
import { quote, type LiveQuote } from "./pricing";

export type SearchFilters = {
  category?: string | null;
  color?: string | null;
  gender?: string | null;
  occasion?: string | null;
  material?: string | null;
  max_price?: number | null;
  keywords?: string[];
};

export type ScoredProduct = { product: Product; quote: LiveQuote; score: number };

const norm = (s: string | null | undefined) => (s ?? "").toLowerCase();

/**
 * Merchant catalog search. Category, gender and budget are hard constraints;
 * colour, occasion, material and keywords rank the results. If the category
 * has nothing within the constraints, it widens to the whole catalogue.
 */
export function searchCatalog(f: SearchFilters, limit = 8): ScoredProduct[] {
  const strict = rank(f, true);
  return (strict.length ? strict : rank(f, false)).slice(0, limit);
}

function rank(f: SearchFilters, byCategory: boolean): ScoredProduct[] {
  const now = Date.now();
  const kws = (f.keywords ?? []).map(norm).filter((k) => k.length > 2);
  const results: ScoredProduct[] = [];
  for (const p of CATALOG) {
    if (byCategory && f.category && !norm(p.category).includes(norm(f.category)) && norm(p.type) !== norm(f.category)) continue;
    if (f.gender && p.gender !== "Unisex" && norm(p.gender) !== norm(f.gender)) continue;
    const q = quote(p, now);
    if (f.max_price && q.price > f.max_price) continue;
    const hay = [p.name, p.category, p.type, p.style, p.color, p.material, p.occasion, p.season, p.line].map(norm).join(" ");
    let score = 1;
    if (f.color && norm(p.color) === norm(f.color)) score += 3;
    if (f.occasion && norm(p.occasion).includes(norm(f.occasion))) score += 2;
    if (f.material && norm(p.material).includes(norm(f.material))) score += 2;
    for (const k of kws) if (hay.includes(k.replace(/s$/, ""))) score += 2;
    if (q.markdown) score += 0.5;
    if (!p.inStock) score -= 3;
    results.push({ product: p, quote: q, score });
  }
  return results.sort((a, b) => b.score - a.score || a.quote.price - b.quote.price);
}

function merchantKey(): JsonWebKey {
  const raw = process.env.MERCHANT_AP2_JWK;
  if (!raw) throw new Error("MERCHANT_AP2_JWK is not configured");
  return JSON.parse(raw) as JsonWebKey;
}

export function merchantPublicJwk() {
  return publicFromPrivate(merchantKey());
}

/** Build and sign an immutable CartMandate bound to the shopper's IndentMandate. */
export async function buildCart(
  indent: IndentMandate,
  lines: { sku_id: string; qty: number }[],
  opts: { markdownPct?: number } = {},
): Promise<{ cart: CartMandate; quotes: LiveQuote[] }> {
  const now = Date.now();
  const quotes: LiveQuote[] = [];
  const cartLines = lines.map((l) => {
    const p = getProduct(l.sku_id);
    if (!p) throw new Error(`Unknown SKU ${l.sku_id}`);
    if (!p.inStock) throw new Error(`${p.name} is currently sold out`);
    const q = quote(p, now, opts.markdownPct);
    quotes.push(q);
    return { sku_id: p.id, sku_name: p.name, qty: Math.max(1, Math.min(3, l.qty)), unit_price: q.price, list_price: p.price };
  });
  const cart: CartMandate = {
    type: "CartMandate",
    mandate_id: newId("cart"),
    indent_mandate_hash: await mandateHash(indent),
    session_id: indent.session_id,
    merchant_ens: MERCHANT_ENS,
    timestamp: new Date(now).toISOString(),
    expires_at: new Date(now + 15 * 60 * 1000).toISOString(),
    currency: "USD",
    lines: cartLines,
    total: cartLines.reduce((s, l) => s + l.unit_price * l.qty, 0),
  };
  return { cart: await signMandate(cart, merchantKey()), quotes };
}

/** Merchant-signed price signal, sold over x402 to buyer agents. */
export async function signedSignal(skuIds: string[], markdownPct = 0) {
  const now = Date.now();
  const quotes = skuIds
    .map((id) => getProduct(id))
    .filter((p): p is Product => !!p)
    .map((p) => ({ ...quote(p, now, markdownPct), name: p.name, in_stock: p.inStock }));
  const body = { issuer: MERCHANT_ENS, issued_at: new Date(now).toISOString(), quotes };
  return { ...body, merchant_authorization: await signPayload(body, merchantKey()) };
}
