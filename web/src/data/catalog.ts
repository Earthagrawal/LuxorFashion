import raw from "./catalog.json";

export type Product = {
  id: string;
  name: string;
  gender: "Men" | "Women" | "Unisex";
  category: string;
  type: string;
  style: string | null;
  color: string | null;
  material: string | null;
  line: string;
  tier: string;
  season: string;
  occasion: string;
  size: string;
  /** List price in USD. */
  price: number;
  /** Standing markdown in USD, if any. */
  salePrice: number | null;
  inStock: boolean;
};

export const CATALOG: readonly Product[] = raw as Product[];

export const CATEGORIES = Array.from(new Set(CATALOG.map((p) => p.category)));

export function getProduct(id: string): Product | undefined {
  return CATALOG.find((p) => p.id === id);
}

export function basePrice(p: Product): number {
  return p.salePrice ?? p.price;
}

/** Palette used by the generative product art, keyed by catalog colour. */
export const COLOR_SWATCH: Record<string, { bg: string; ink: string }> = {
  Black: { bg: "#151413", ink: "#c9a45c" },
  White: { bg: "#ece6da", ink: "#2a2622" },
  Blue: { bg: "#1d2c44", ink: "#e9dcc3" },
  Red: { bg: "#5e1620", ink: "#efd9b4" },
  Brown: { bg: "#4a2e1b", ink: "#ecd3ab" },
  Pink: { bg: "#d9aeb6", ink: "#3b1f26" },
  Green: { bg: "#23392c", ink: "#e5d3ae" },
  Grey: { bg: "#555350", ink: "#efe7d8" },
  Beige: { bg: "#cdb994", ink: "#33281b" },
  Gold: { bg: "#a07c2f", ink: "#14110c" },
  Silver: { bg: "#b4b2ad", ink: "#1b1a18" },
  Yellow: { bg: "#d6b33c", ink: "#1b170c" },
  Orange: { bg: "#c0652a", ink: "#1b120b" },
  Purple: { bg: "#4b3360", ink: "#eadcc4" },
  Multicolor: { bg: "#5a3e6e", ink: "#f0dcb0" },
};

export function swatchFor(p: Product) {
  return COLOR_SWATCH[p.color ?? ""] ?? { bg: "#24211d", ink: "#c9a45c" };
}
