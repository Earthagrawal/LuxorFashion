import { swatchFor, type Product } from "@/data/catalog";

/** Editorial line-art silhouettes, one per category (viewBox 0 0 200 200). */
const SHAPES: Record<string, string> = {
  Handbags:
    "M52 88 h96 l10 76 a8 8 0 0 1 -8 9 H50 a8 8 0 0 1 -8 -9 z M74 88 c0 -30 52 -30 52 0 M88 120 h24 v10 h-24z",
  Shoes:
    "M28 146 c0 -14 6 -22 16 -26 l22 -8 c10 -4 16 -14 20 -26 c2 -6 8 -8 14 -6 l14 6 c6 3 8 10 10 16 c4 10 14 14 28 16 c16 2 24 10 24 22 v10 a6 6 0 0 1 -6 6 H34 a6 6 0 0 1 -6 -6 z M28 150 h148 M96 92 l12 6 M92 102 l12 6 M88 112 l12 6 M60 120 c10 6 30 8 48 4",
  "Jackets & Outerwear":
    "M70 40 l30 14 l30 -14 l34 22 l-12 50 l-14 -6 v80 H62 v-80 l-14 6 l-12 -50 z M100 54 v132 M84 70 l16 30 l16 -30 M80 130 h10 M110 130 h10",
  "Shirts, Polos & T-Shirts":
    "M72 44 l28 10 l28 -10 l36 24 l-14 26 l-18 -8 v94 H68 V86 l-18 8 l-14 -26 z M88 46 c4 12 20 12 24 0",
  Dresses: "M84 34 h32 l-4 30 c18 8 30 50 44 122 H44 c14 -72 26 -114 44 -122 z M88 64 h24 M72 120 c20 6 36 6 56 0",
  Pants: "M66 36 h68 l12 150 h-34 l-12 -104 l-12 104 H54 z M66 52 h68 M100 36 v46",
  "Wallets & Small Leather Goods": "M44 70 h112 a8 8 0 0 1 8 8 v56 a8 8 0 0 1 -8 8 H44 a8 8 0 0 1 -8 -8 V78 a8 8 0 0 1 8 -8z M36 92 h128 M130 108 h22 v14 h-22z",
  "Travel & Luggage":
    "M58 62 h84 a10 10 0 0 1 10 10 v96 a10 10 0 0 1 -10 10 H58 a10 10 0 0 1 -10 -10 V72 a10 10 0 0 1 10 -10z M82 62 v-18 h36 v18 M76 62 v116 M124 62 v116 M64 186 h10 M126 186 h10",
  Sunglasses:
    "M28 92 h144 M40 92 c0 30 50 30 50 0 M110 92 c0 30 50 30 50 0 M90 96 c4 -6 16 -6 20 0 M28 92 l-6 -12 M172 92 l6 -12",
  Belts: "M24 96 h128 v20 H24 z M152 90 h26 v32 h-26 z M160 100 h10 v12 h-10z M48 106 h4 M64 106 h4 M80 106 h4",
  "Jewellery (Bracelets)":
    "M100 52 l14 18 l-14 14 l-14 -14 z M100 84 m-44 0 a44 44 0 1 0 88 0 a44 44 0 1 0 -88 0 M100 84 m-34 0 a34 34 0 1 0 68 0",
  Watches:
    "M84 28 h32 l4 34 M84 28 l-4 34 M80 138 l4 34 h32 l4 -34 M100 100 m-40 0 a40 40 0 1 0 80 0 a40 40 0 1 0 -80 0 M100 100 v-24 M100 100 l16 10 M140 100 h6",
  "Accessories & Lifestyle": "M100 40 m-14 0 a14 14 0 1 0 28 0 a14 14 0 1 0 -28 0 M100 54 v20 M100 74 l-30 40 l30 56 l30 -56 z M70 114 h60",
  Fragrances: "M80 36 h40 v24 H80 z M92 60 v12 h16 v-12 M62 72 h76 a10 10 0 0 1 10 10 v86 a10 10 0 0 1 -10 10 H62 a10 10 0 0 1 -10 -10 V82 a10 10 0 0 1 10 -10z M74 118 h52",
};

export function ProductArt({ product, className = "" }: { product: Product; className?: string }) {
  const { bg, ink } = swatchFor(product);
  const d = SHAPES[product.category] ?? SHAPES["Accessories & Lifestyle"];
  const id = product.id.replace(/[^a-z0-9]/gi, "");
  return (
    <svg viewBox="0 0 200 200" preserveAspectRatio="xMidYMid slice" className={className} role="img" aria-label={product.name}>
      <defs>
        <radialGradient id={`g${id}`} cx="35%" cy="25%" r="90%">
          <stop offset="0%" stopColor={ink} stopOpacity="0.22" />
          <stop offset="55%" stopColor={bg} stopOpacity="1" />
          <stop offset="100%" stopColor="#000" stopOpacity="0.55" />
        </radialGradient>
        <linearGradient id={`s${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor={ink} />
          <stop offset="100%" stopColor={ink} stopOpacity="0.55" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill={bg} />
      <rect width="200" height="200" fill={`url(#g${id})`} />
      <ellipse cx="100" cy="186" rx="64" ry="6" fill="#000" opacity="0.28" />
      <path d={d} fill="none" stroke={`url(#s${id})`} strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
      <text x="26" y="24" fill={ink} opacity="0.55" fontSize="7.5" letterSpacing="2.4" fontFamily="var(--font-inter), sans-serif">
        {product.line.toUpperCase()} · {product.season.toUpperCase()}
      </text>
      <text x="174" y="190" textAnchor="end" fill={ink} opacity="0.4" fontSize="7" letterSpacing="1.5" fontFamily="var(--font-jetbrains), monospace">
        {product.id}
      </text>
    </svg>
  );
}
