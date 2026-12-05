"""
seed_demo_catalog.py — Load a sample Luxor Fashion catalog into Neo4j
──────────────────────────────────────────────────────────────────────
Creates ~47 demo Articles that use ONLY the taxonomy values accepted by
utils/Search/hierarchical_extraction.py (so LLM-extracted filters match
exactly), plus Stores/Cities/Regions with STOCKED_IN inventory edges and
attribute nodes (Color, Material, Segment, ...) with Gemini vector indexes.

Every node this script creates is tagged `seed = 'luxor-demo'`, and a re-run
first deletes only those nodes, so it is safe to run repeatedly.

Usage (from project root):
    .venv/Scripts/python scripts/seed_demo_catalog.py              # seed + embeddings
    .venv/Scripts/python scripts/seed_demo_catalog.py --no-embed   # skip Gemini calls
    .venv/Scripts/python scripts/seed_demo_catalog.py --clear      # only delete demo data
"""

import os
import sys
import time
import argparse
import logging
from urllib.parse import quote_plus

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

from Connectors.neo4j_client import get_driver  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("seed_demo_catalog")

SEED_TAG = "luxor-demo"
CURRENCY = "GBP"

# ─────────────────────────────────────────────────────────────────────────────
# Stores (city / region)
# ─────────────────────────────────────────────────────────────────────────────
STORES = [
    {"id": "STR-PAR", "name": "Luxor Paris Saint-Honoré", "city": "Paris", "region": "EMEA"},
    {"id": "STR-LON", "name": "Luxor London New Bond Street", "city": "London", "region": "EMEA"},
    {"id": "STR-MIL", "name": "Luxor Milan Via Montenapoleone", "city": "Milan", "region": "EMEA"},
    {"id": "STR-DXB", "name": "Luxor Dubai Mall", "city": "Dubai", "region": "Middle East"},
    {"id": "STR-NYC", "name": "Luxor New York Fifth Avenue", "city": "New York", "region": "Americas"},
    {"id": "STR-TYO", "name": "Luxor Tokyo Ginza", "city": "Tokyo", "region": "APAC"},
    {"id": "STR-SIN", "name": "Luxor Singapore Marina Bay", "city": "Singapore", "region": "APAC"},
]

# Placeholder-image colours per catalog colour (background, text)
COLOR_HEX = {
    "Black": ("111111", "d4af37"), "White": ("f4f1ea", "222222"), "Blue": ("1f3a5f", "f4f1ea"),
    "Red": ("8b1e2d", "f4f1ea"), "Brown": ("5c3a21", "f4f1ea"), "Pink": ("e8b4c0", "3a1f27"),
    "Green": ("2f4f3a", "f4f1ea"), "Grey": ("6b6b6b", "f4f1ea"), "Beige": ("d9c7a7", "3a2f1f"),
    "Gold": ("b8912f", "111111"), "Silver": ("c0c0c0", "111111"), "Yellow": ("e6c229", "111111"),
    "Orange": ("d9732b", "111111"), "Purple": ("5b3f73", "f4f1ea"), "Multicolor": ("7a4a8c", "f4f1ea"),
    None: ("2b2b2b", "d4af37"),
}

# ─────────────────────────────────────────────────────────────────────────────
# Articles
# (id, name, gender, category, subcategory, type, color, material, line, tier,
#  season, occasion, size, price, sale_price or None)
# ─────────────────────────────────────────────────────────────────────────────
A = [
    # Handbags
    ("LXR-HB-001", "Aurelia Tote", "Women", "Handbags", "Handbags - Tote", None, "Black", "Calfskin Leather", "Core", "Premium", "Core Collection", "Everyday Luxury", "OS", 2150.0, None),
    ("LXR-HB-002", "Celeste Shoulder Bag", "Women", "Handbags", "Handbags - Shoulder Bag", None, "Beige", "Monogram Canvas", "Monogram", "Premium", "FW25", "Everyday Luxury", "OS", 1850.0, None),
    ("LXR-HB-003", "Noor Crossbody", "Women", "Handbags", "Handbags - Crossbody", None, "Red", "Epi Leather", "Epi", "Core", "SS25", "Casual Luxury", "OS", 1420.0, 1199.0),
    ("LXR-HB-004", "Minuit Evening Clutch", "Women", "Handbags", "Handbags - Clutch", None, "Gold", "Lambskin", "Core", "Premium", "FW25", "Evening Wear", "OS", 1290.0, None),
    ("LXR-HB-005", "Sable Crocodile Shoulder Bag", "Women", "Handbags", "Handbags - Shoulder Bag", None, "Brown", "Crocodile Leather", "Core", "Premium", "Cruise 25", "Evening Wear", "OS", 4900.0, None),
    ("LXR-HB-006", "Rosa Mini Crossbody", "Women", "Handbags", "Handbags - Crossbody", None, "Pink", "Lambskin", "Core", "Core", "SS26", "Casual Luxury", "OS", 980.0, None),
    # Shoes
    ("LXR-SH-001", "Atlas Leather Sneaker", "Men", "Shoes", "Shoes - Sneaker", None, "White", "Calfskin Leather", "Core", "Core", "SS25", "Casual Luxury", "42", 690.0, None),
    ("LXR-SH-002", "Volt Runner Sneaker", "Unisex", "Shoes", "Shoes - Sneaker", None, "Black", "Rubber", "Core", "Core", "FW25", "Sporty Luxury", "41", 720.0, 599.0),
    ("LXR-SH-003", "Étoile Pump 90", "Women", "Shoes", "Shoes - Pump", None, "Red", "Lambskin", "Core", "Premium", "FW25", "Evening Wear", "38", 840.0, None),
    ("LXR-SH-004", "Heritage Derby", "Men", "Shoes", "Shoes - Classic", None, "Brown", "Calfskin Leather", "Core", "Core", "CONTINUITY", "Business", "43", 910.0, None),
    ("LXR-SH-005", "Nova Sneaker", "Women", "Shoes", "Shoes - Sneaker", None, "Pink", "Calfskin Leather", "Core", "Core", "SS26", "Casual Luxury", "38", 650.0, None),
    # Jackets & Outerwear
    ("LXR-JK-001", "Reversible Monogram Blouson", "Men", "Jackets & Outerwear", "Jackets & Outerwear - Jacket", "Reversible", "Blue", "Monogram Canvas", "Monogram", "Premium", "FW25", "Casual Luxury", "M", 2950.0, None),
    ("LXR-JK-002", "Midnight Leather Jacket", "Men", "Jackets & Outerwear", "Jackets & Outerwear - Jacket", "Leather", "Black", "Lambskin", "Core", "Premium", "FW25", "Evening Wear", "L", 4200.0, None),
    ("LXR-JK-003", "Alpine Puffer Jacket", "Unisex", "Jackets & Outerwear", "Jackets & Outerwear - Jacket", "Puffer", "Green", "Cotton", "Core", "Core", "FW25", "Travel", "M", 2300.0, 1950.0),
    ("LXR-JK-004", "Indigo Denim Trucker", "Men", "Jackets & Outerwear", "Jackets & Outerwear - Jacket", "Trucker", "Blue", "Denim", "Core", "Core", "SS25", "Casual Luxury", "M", 1150.0, None),
    ("LXR-JK-005", "Varsity Wool Jacket", "Men", "Jackets & Outerwear", "Jackets & Outerwear - Jacket", "Varsity", "Red", "Wool", "Core", "Premium", "FW26", "Sporty Luxury", "L", 2600.0, None),
    ("LXR-JK-006", "Camel Wool Coat", "Women", "Jackets & Outerwear", "Jackets & Outerwear - Coat", None, "Beige", "Wool", "Core", "Premium", "FW25", "Business", "S", 3400.0, None),
    ("LXR-JK-007", "Soft Knit Cardigan", "Women", "Jackets & Outerwear", "Jackets & Outerwear - Cardigan", None, "Grey", "Wool", "Core", "Core", "Pre-Fall 25", "Everyday Luxury", "S", 1250.0, None),
    ("LXR-JK-008", "Jade Silk Bomber", "Women", "Jackets & Outerwear", "Jackets & Outerwear - Jacket", "Bomber", "Green", "Silk", "Core", "Premium", "SS26", "Evening Wear", "S", 2750.0, None),
    # Shirts, Polos & T-Shirts
    ("LXR-TP-001", "Riviera Silk Shirt", "Men", "Shirts, Polos & T-Shirts", "Shirts, Polos & T-Shirts - Shirt", None, "Multicolor", "Silk", "Core", "Premium", "SS25", "Casual Luxury", "M", 980.0, None),
    ("LXR-TP-002", "Signature Cotton Tee", "Unisex", "Shirts, Polos & T-Shirts", "Shirts, Polos & T-Shirts - T-Shirt", None, "White", "Cotton", "Core", "Core", "CONTINUITY", "Everyday Luxury", "M", 420.0, None),
    ("LXR-TP-003", "Noir Piqué Polo", "Men", "Shirts, Polos & T-Shirts", "Shirts, Polos & T-Shirts - Polo", None, "Black", "Cotton", "Core", "Core", "SS25", "Sporty Luxury", "L", 560.0, None),
    ("LXR-TP-004", "Oxford Poplin Shirt", "Men", "Shirts, Polos & T-Shirts", "Shirts, Polos & T-Shirts - Shirt", None, "Blue", "Cotton", "Core", "Core", "Core Collection", "Business", "M", 640.0, None),
    ("LXR-TP-005", "Sunburst Logo Tee", "Unisex", "Shirts, Polos & T-Shirts", "Shirts, Polos & T-Shirts - T-Shirt", None, "Yellow", "Cotton", "Core", "Core", "SS26", "Casual Luxury", "M", 450.0, 380.0),
    # Dresses
    ("LXR-DR-001", "Gala Silk Gown", "Women", "Dresses", "Dresses - Dress", None, "Black", "Silk", "Core", "Premium", "FW25", "Evening Wear", "S", 3900.0, None),
    ("LXR-DR-002", "Fleur Midi Dress", "Women", "Dresses", "Dresses - Dress", None, "Multicolor", "Silk", "Core", "Premium", "SS26", "Festive", "S", 2100.0, None),
    ("LXR-DR-003", "Ivory Knit Dress", "Women", "Dresses", "Dresses - Dress", None, "White", "Wool", "Core", "Core", "Pre-Fall 25", "Business", "M", 1650.0, None),
    # Pants
    ("LXR-PT-001", "Selvedge Slim Jeans", "Men", "Pants", "Pants - Jeans", None, "Blue", "Denim", "Core", "Core", "SS25", "Casual Luxury", "32", 720.0, None),
    ("LXR-PT-002", "Tailored Wool Trousers", "Men", "Pants", "Pants - Pants", None, "Grey", "Wool", "Core", "Core", "Core Collection", "Business", "32", 890.0, None),
    ("LXR-PT-003", "Summit Ski Pants", "Unisex", "Pants", "Pants - Ski Pants", None, "Black", "Cotton", "Core", "Premium", "FW25", "Sporty Luxury", "M", 1350.0, None),
    # Wallets & Small Leather Goods
    ("LXR-SL-001", "Compact Monogram Wallet", "Unisex", "Wallets & Small Leather Goods", "Wallets & Small Leather Goods - Wallet", None, "Brown", "Monogram Canvas", "Monogram", "Core", "CONTINUITY", "Everyday Luxury", "OS", 560.0, None),
    ("LXR-SL-002", "Slim Epi Card Holder", "Men", "Wallets & Small Leather Goods", "Wallets & Small Leather Goods - Card Holder", None, "Black", "Epi Leather", "Epi", "Core", "CONTINUITY", "Business", "OS", 330.0, None),
    ("LXR-SL-003", "Sand Leather Pouch", "Women", "Wallets & Small Leather Goods", "Wallets & Small Leather Goods - Pouch", None, "Beige", "Calfskin Leather", "Core", "Core", "SS25", "Everyday Luxury", "OS", 720.0, None),
    # Travel & Luggage
    ("LXR-TR-001", "Voyager Duffle 50", "Unisex", "Travel & Luggage", "Travel & Luggage - Duffle", None, "Brown", "Monogram Canvas", "Monogram", "Premium", "CONTINUITY", "Travel", "OS", 2800.0, None),
    ("LXR-TR-002", "Horizon Rolling Luggage 55", "Unisex", "Travel & Luggage", "Travel & Luggage - Rolling Luggage", None, "Grey", "Calfskin Leather", "Core", "Premium", "Core Collection", "Travel", "OS", 4100.0, None),
    # Sunglasses
    ("LXR-SG-001", "Solstice Aviator", "Unisex", "Sunglasses", "Sunglasses - Aviator", None, "Gold", None, "Core", "Core", "SS25", "Casual Luxury", "OS", 520.0, None),
    ("LXR-SG-002", "Chat Noir Cat Eye", "Women", "Sunglasses", "Sunglasses - Cat Eye", None, "Black", None, "Core", "Core", "SS26", "Evening Wear", "OS", 480.0, None),
    # Belts
    ("LXR-BT-001", "Signature Reversible Belt 40mm", "Men", "Belts", "Belts - Reversible", None, "Black", "Calfskin Leather", "Core", "Core", "CONTINUITY", "Business", "90", 610.0, None),
    ("LXR-BT-002", "Statement Chain Belt", "Women", "Belts", "Belts - Statement", None, "Gold", "Calfskin Leather", "Core", "Premium", "FW25", "Evening Wear", "80", 780.0, None),
    # Jewellery
    ("LXR-JW-001", "Halo Gold Ring", "Women", "Jewellery (Bracelets)", "Jewellery (Bracelets) - Ring", None, "Gold", None, "Core", "Premium", "Core Collection", "Festive", "52", 1100.0, None),
    ("LXR-JW-002", "Lumière Pendant Necklace", "Women", "Jewellery (Bracelets)", "Jewellery (Bracelets) - Necklace", None, "Silver", None, "Core", "Premium", "FW25", "Evening Wear", "OS", 1350.0, None),
    ("LXR-JW-003", "Link Chain Bracelet", "Unisex", "Jewellery (Bracelets)", "Jewellery (Bracelets) - Chain", None, "Silver", None, "Core", "Core", "CONTINUITY", "Everyday Luxury", "OS", 890.0, None),
    ("LXR-JW-004", "Petal Stud Earrings", "Women", "Jewellery (Bracelets)", "Jewellery (Bracelets) - Earring", None, "Gold", None, "Core", "Premium", "SS26", "Festive", "OS", 760.0, None),
    # Watches
    ("LXR-WT-001", "Meridian Automatic 41", "Men", "Watches", "Watches - Watches", None, "Silver", None, "Core", "Premium", "Core Collection", "Business", "41mm", 5900.0, None),
    ("LXR-WT-002", "Diver Rubber Strap", "Unisex", "Watches", "Watches - Strap", None, "Black", "Rubber", "Core", "Core", "CONTINUITY", "Sporty Luxury", "OS", 390.0, None),
    # Accessories & Lifestyle
    ("LXR-AC-001", "Lumen Bag Charm", "Women", "Accessories & Lifestyle", "Accessories & Lifestyle - Bag Charm & Key Holder", None, "Gold", None, "Core", "Core", "SS25", "Everyday Luxury", "OS", 410.0, None),
    # Fragrances
    ("LXR-FR-001", "Nuit Dorée Travel Spray", "Unisex", "Fragrances", "Fragrances - Travel Spray", None, None, None, "Core", "Premium", "CONTINUITY", "Evening Wear", "4x7.5ml", 290.0, None),
]

# Articles that are deliberately sold out (to demo stock handling)
OUT_OF_STOCK = {"LXR-HB-005"}


def _short_type(subcategory: str) -> str:
    return subcategory.split(" - ", 1)[1] if " - " in subcategory else subcategory


def build_articles():
    articles = []
    for idx, row in enumerate(A):
        (aid, name, gender, cat, sub, typ, color, material, line, tier,
         season, occasion, size, price, sale) = row
        kind = _short_type(sub).lower()
        bits = [b for b in [color.lower() if color and color != "Multicolor" else None,
                            material.lower() if material else None] if b]
        desc = (f"The {name} is a {' '.join(bits)} {kind}".replace("  ", " ")
                + f" from the Luxor {season} collection, designed for {occasion.lower()}.")
        bg, fg = COLOR_HEX.get(color, COLOR_HEX[None])
        image_url = f"https://placehold.co/600x750/{bg}/{fg}/png?text={quote_plus(name)}"

        # Stocked in 2–3 stores (deterministic rotation)
        n_stores = 2 + (idx % 2)
        stores = [STORES[(idx + k * 3) % len(STORES)]["id"] for k in range(n_stores)]
        stock = [] if aid in OUT_OF_STOCK else [
            {"store_id": sid, "available_stock": 3 + ((idx * 7 + k * 5) % 18)}
            for k, sid in enumerate(stores)
        ]
        if aid in OUT_OF_STOCK:
            stock = [{"store_id": stores[0], "available_stock": 0}]

        articles.append({
            "id": aid, "name": name, "description": desc,
            "gender": gender, "category": cat, "subcategory": sub,
            "type": typ or "NA", "color": color, "color_en": color,
            "material": material, "line": line, "tier": tier,
            "season": season, "occasion": occasion, "size": size,
            "price": price, "selling_price": sale if sale else price, "mrp": price,
            "currency": CURRENCY, "image_url": image_url,
            "stock": stock,
        })
    return articles


# ─────────────────────────────────────────────────────────────────────────────
# Neo4j writes
# ─────────────────────────────────────────────────────────────────────────────
VECTOR_LABELS = ["Article", "Color", "Material", "Segment", "Line", "Tier",
                 "Season", "Occasion", "Size", "Store", "City", "Region"]

# Gemini free tier allows 100 embed requests/minute (each text counts as one).
EMBED_CHUNK = 80

# Attribute property on Article -> (Label, relationship)
ATTRIBUTE_RELS = [
    ("color", "Color", "HAS_COLOR"),
    ("subcategory", "Segment", "HAS_SEGMENT"),
    ("line", "Line", "HAS_LINE"),
    ("tier", "Tier", "HAS_TIER"),
    ("gender", "Gender", "FOR_GENDER"),
    ("season", "Season", "FOR_SEASON"),
    ("size", "Size", "HAS_SIZE"),
    ("occasion", "Occasion", "SUITED_FOR"),
]


def clear_demo(session):
    res = session.run("MATCH (n {seed: $tag}) DETACH DELETE n RETURN count(n) AS c", tag=SEED_TAG).single()
    logger.info(f"Deleted {res['c']} existing demo nodes.")


def create_constraints(session):
    for label in ["Article", "Store", "City", "Region", "Color", "Material", "Segment",
                  "Line", "Tier", "Gender", "Season", "Size", "Occasion", "Style"]:
        session.run(f"CREATE CONSTRAINT {label.lower()}_id_unique IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.id IS UNIQUE")


def write_graph(session, articles):
    # Regions, cities, stores
    session.run("""
        UNWIND $stores AS s
        MERGE (r:Region {id: s.region}) SET r.name = s.region, r.seed = $tag
        MERGE (c:City {id: s.city})     SET c.name = s.city,   c.seed = $tag
        MERGE (st:Store {id: s.id})     SET st.name = s.name, st.city = s.city,
                                            st.region = s.region, st.seed = $tag
        MERGE (st)-[:LOCATED_IN]->(r)
        MERGE (r)-[:CONTAINS_STORE]->(st)
    """, stores=STORES, tag=SEED_TAG)

    # Articles (all hierarchical-search properties live on the node)
    session.run("""
        UNWIND $articles AS a
        MERGE (n:Article {id: a.id})
        SET n.name = a.name, n.description = a.description, n.gender = a.gender,
            n.category = a.category, n.subcategory = a.subcategory, n.type = a.type,
            n.color = a.color, n.color_en = a.color_en, n.material = a.material,
            n.line = a.line, n.tier = a.tier, n.season = a.season, n.occasion = a.occasion,
            n.size = a.size, n.price = a.price, n.currency = a.currency,
            n.image_url = a.image_url, n.seed = $tag
    """, articles=articles, tag=SEED_TAG)

    # Inventory edges + city availability
    session.run("""
        UNWIND $articles AS a
        MATCH (n:Article {id: a.id})
        UNWIND a.stock AS inv
        MATCH (st:Store {id: inv.store_id})
        MATCH (c:City {id: st.city})
        MERGE (n)-[r:STOCKED_IN]->(st)
        SET r.available_stock = inv.available_stock,
            r.selling_price = a.selling_price, r.mrp = a.mrp
        MERGE (st)-[:STOCKS_ARTICLE]->(n)
        FOREACH (_ IN CASE WHEN inv.available_stock > 0 THEN [1] ELSE [] END |
            MERGE (n)-[:AVAILABLE_IN_CITY]->(c)
            MERGE (c)-[:CITY_HAS_ARTICLE]->(n))
    """, articles=articles, tag=SEED_TAG)

    # Attribute nodes + relationships
    for prop, label, rel in ATTRIBUTE_RELS:
        session.run(f"""
            UNWIND $articles AS a
            WITH a WHERE a[$prop] IS NOT NULL AND a[$prop] <> 'NA'
            MATCH (n:Article {{id: a.id}})
            MERGE (x:{label} {{id: a[$prop]}}) SET x.name = a[$prop], x.seed = $tag
            MERGE (n)-[:{rel}]->(x)
        """, articles=articles, prop=prop, tag=SEED_TAG)

    # Style -> Material (Article -[:HAS_STYLE]-> Style -[:HAS_MATERIAL]-> Material)
    session.run("""
        UNWIND $articles AS a
        WITH a WHERE a.material IS NOT NULL
        MATCH (n:Article {id: a.id})
        MERGE (m:Material {id: a.material}) SET m.name = a.material, m.seed = $tag
        MERGE (s:Style {id: 'STY-' + replace(a.material, ' ', '_') + '-' + a.id})
        SET s.name = a.material + ' ' + a.name, s.seed = $tag
        MERGE (n)-[:HAS_STYLE]->(s)
        MERGE (s)-[:HAS_MATERIAL]->(m)
    """, articles=articles, tag=SEED_TAG)


class _RateLimitedEmbedder:
    """Embeds texts in chunks, pausing to stay under the per-minute quota."""

    def __init__(self, model):
        self.model = model
        self.sent_in_window = 0

    def embed(self, texts):
        out = []
        for i in range(0, len(texts), EMBED_CHUNK):
            chunk = texts[i:i + EMBED_CHUNK]
            if self.sent_in_window + len(chunk) > EMBED_CHUNK:
                logger.info("Pausing 62s for Gemini embedding rate limit…")
                time.sleep(62)
                self.sent_in_window = 0
            for attempt in range(3):
                try:
                    out.extend(self.model.embed_documents(chunk))
                    break
                except Exception as e:  # 429 from the free tier
                    if "RESOURCE_EXHAUSTED" not in str(e) or attempt == 2:
                        raise
                    logger.info("Rate limited by Gemini; retrying in 62s…")
                    time.sleep(62)
            self.sent_in_window += len(chunk)
        return out


def write_embeddings(session):
    from Connectors.llm_client import get_embedding_model, EMBEDDING_DIMENSIONS

    embedder = _RateLimitedEmbedder(get_embedding_model())
    for label in VECTOR_LABELS:
        rows = session.run(
            f"MATCH (n:{label} {{seed: $tag}}) "
            f"RETURN n.id AS id, coalesce(n.name, n.id) + coalesce(' — ' + n.description, '') AS text",
            tag=SEED_TAG,
        ).data()
        if not rows:
            continue
        vectors = embedder.embed([r["text"] for r in rows])
        session.run(
            f"UNWIND $rows AS r MATCH (n:{label} {{id: r.id}}) "
            f"CALL db.create.setNodeVectorProperty(n, 'embedding', r.vec)",
            rows=[{"id": r["id"], "vec": v} for r, v in zip(rows, vectors)],
        )
        session.run(
            f"CREATE VECTOR INDEX {label.lower()}_vector_index IF NOT EXISTS "
            f"FOR (n:{label}) ON (n.embedding) OPTIONS {{indexConfig: {{"
            f"`vector.dimensions`: {EMBEDDING_DIMENSIONS}, `vector.similarity_function`: 'cosine'}}}}"
        )
        logger.info(f"Embedded {len(rows):>3} {label} nodes -> {label.lower()}_vector_index")


def main():
    parser = argparse.ArgumentParser(description="Seed the Luxor demo catalog into Neo4j.")
    parser.add_argument("--no-embed", action="store_true", help="Skip Gemini embeddings / vector indexes.")
    parser.add_argument("--clear", action="store_true", help="Only delete existing demo data.")
    args = parser.parse_args()

    driver = get_driver()
    with driver.session() as session:
        clear_demo(session)
        if args.clear:
            return
        create_constraints(session)
        articles = build_articles()
        write_graph(session, articles)
        logger.info(f"Wrote {len(articles)} articles across {len(STORES)} stores.")
        if not args.no_embed:
            write_embeddings(session)

        summary = session.run(
            "MATCH (a:Article {seed: $tag}) RETURN count(a) AS articles", tag=SEED_TAG
        ).single()
        counts = session.run("""
            MATCH (n {seed: $tag}) UNWIND labels(n) AS l
            RETURN l AS label, count(*) AS c ORDER BY c DESC
        """, tag=SEED_TAG).data()
        logger.info("Node counts: " + ", ".join(f"{r['label']}={r['c']}" for r in counts))
        logger.info(f"Done. {summary['articles']} articles ready in {os.getenv('NEO4J_URI', 'bolt://localhost:7687')}")


if __name__ == "__main__":
    main()
