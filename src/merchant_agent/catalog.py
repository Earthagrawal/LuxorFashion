"""
Mock product catalog for the Merchant Agent.
In production this would be a database or API call.
"""

PRODUCT_CATALOG = [
    {
        "sku_name": "Men's Classic Cotton T-Shirt",
        "sku_id": "FNL-001",
        "max_quantity": 10,
        "mrp": 25.0,
        "final_price": 19.99,
        "variant": {"color": ["white", "black", "navy"], "size": ["S", "M", "L", "XL"]},
        "rating": 4.6,
        "return_policy": "30-day return window",
        "brand": "Urban Basics",
        "category": "apparel",
        "tags": ["t-shirt", "men", "clothing", "casual", "cotton"],
    },
    {
        "sku_name": "Women's Floral Summer Dress",
        "sku_id": "FNL-002",
        "max_quantity": 5,
        "mrp": 55.0,
        "final_price": 45.0,
        "variant": {"size": ["XS", "S", "M", "L"]},
        "rating": 4.8,
        "return_policy": "15-day return window",
        "brand": "Bloom & Co",
        "category": "apparel",
        "tags": ["dress", "women", "floral", "summer", "casual"],
    },
    {
        "sku_name": "Unisex Classic Blue Denim Jeans",
        "sku_id": "FNL-003",
        "max_quantity": 5,
        "mrp": 80.0,
        "final_price": 59.99,
        "variant": {"waist": ["28", "30", "32", "34", "36"], "length": ["30", "32"]},
        "rating": 4.5,
        "return_policy": "30-day return window",
        "brand": "DenimCrafters",
        "category": "apparel",
        "tags": ["jeans", "denim", "pants", "bottoms", "unisex"],
    },
    {
        "sku_name": "Pro Active Running Sneakers",
        "sku_id": "FNL-004",
        "max_quantity": 3,
        "mrp": 120.0,
        "final_price": 99.99,
        "variant": {"size": ["7", "8", "9", "10", "11", "12"], "color": ["black", "grey", "neon"]},
        "rating": 4.7,
        "return_policy": "15-day return window",
        "brand": "AeroStep",
        "category": "footwear",
        "tags": ["shoes", "sneakers", "running", "sports", "active"],
    },
    {
        "sku_name": "Men's Premium Leather Oxfords",
        "sku_id": "FNL-005",
        "max_quantity": 2,
        "mrp": 150.0,
        "final_price": 129.0,
        "variant": {"size": ["8", "9", "10", "11"], "color": ["black", "brown"]},
        "rating": 4.9,
        "return_policy": "30-day return window",
        "brand": "Lusso",
        "category": "footwear",
        "tags": ["shoes", "formal", "leather", "oxfords", "men"],
    },
    {
        "sku_name": "Polarized Aviator Sunglasses",
        "sku_id": "FNL-006",
        "max_quantity": 5,
        "mrp": 65.0,
        "final_price": 49.50,
        "variant": {"frame_color": ["gold", "silver", "black"]},
        "rating": 4.4,
        "return_policy": "15-day return window",
        "brand": "SunOptics",
        "category": "accessories",
        "tags": ["sunglasses", "eyewear", "aviator", "accessories", "summer"],
    },
    {
        "sku_name": "Minimalist Quartz Wristwatch",
        "sku_id": "FNL-007",
        "max_quantity": 4,
        "mrp": 110.0,
        "final_price": 85.0,
        "variant": {"dial_color": ["white", "black"], "strap": ["leather", "mesh"]},
        "rating": 4.6,
        "return_policy": "30-day return window",
        "brand": "TimePiece Co",
        "category": "accessories",
        "tags": ["watch", "wristwatch", "minimalist", "accessories", "quartz"],
    },
    {
        "sku_name": "Eco-Friendly Canvas Tote Bag",
        "sku_id": "FNL-008",
        "max_quantity": 15,
        "mrp": 20.0,
        "final_price": 14.99,
        "variant": {},
        "rating": 4.8,
        "return_policy": "15-day return window",
        "brand": "EarthFirst",
        "category": "accessories",
        "tags": ["bag", "tote", "canvas", "eco-friendly", "shopping"],
    },
    {
        "sku_name": "Men's RFID Blocking Leather Wallet",
        "sku_id": "FNL-009",
        "max_quantity": 10,
        "mrp": 45.0,
        "final_price": 34.0,
        "variant": {"color": ["black", "tan", "brown"]},
        "rating": 4.5,
        "return_policy": "30-day return window",
        "brand": "SecureCarry",
        "category": "accessories",
        "tags": ["wallet", "leather", "men", "rfid", "accessories"],
    },
    {
        "sku_name": "Hydrating Aloe Face Wash",
        "sku_id": "FNL-010",
        "max_quantity": 10,
        "mrp": 18.0,
        "final_price": 15.0,
        "variant": {},
        "rating": 4.7,
        "return_policy": "No returns on opened items",
        "brand": "PureGlow",
        "category": "grooming",
        "tags": ["skincare", "face wash", "hydrating", "aloe", "grooming", "beauty"],
    },
    {
        "sku_name": "Long-Lasting Matte Lipstick",
        "sku_id": "FNL-011",
        "max_quantity": 8,
        "mrp": 22.0,
        "final_price": 18.50,
        "variant": {"shade": ["ruby red", "nude pink", "coral", "plum"]},
        "rating": 4.3,
        "return_policy": "No returns on opened items",
        "brand": "Aura Cosmetics",
        "category": "beauty",
        "tags": ["lipstick", "makeup", "matte", "lips", "beauty"],
    },
    {
        "sku_name": "Women's High-Waist Yoga Pants",
        "sku_id": "FNL-012",
        "max_quantity": 6,
        "mrp": 40.0,
        "final_price": 29.99,
        "variant": {"size": ["XS", "S", "M", "L", "XL"], "color": ["black", "olive", "navy"]},
        "rating": 4.9,
        "return_policy": "30-day return window",
        "brand": "FlexFit",
        "category": "activewear",
        "tags": ["yoga", "pants", "leggings", "activewear", "gym", "women"],
    },
    {
        "sku_name": "Cozy Fleece Pullover Hoodie",
        "sku_id": "FNL-013",
        "max_quantity": 5,
        "mrp": 60.0,
        "final_price": 45.0,
        "variant": {"size": ["S", "M", "L", "XL", "XXL"], "color": ["grey", "black", "maroon"]},
        "rating": 4.6,
        "return_policy": "15-day return window",
        "brand": "ComfyWear",
        "category": "apparel",
        "tags": ["hoodie", "sweatshirt", "fleece", "winter", "casual"],
    },
    {
        "sku_name": "True Wireless Noise-Cancelling Earbuds",
        "sku_id": "FNL-014",
        "max_quantity": 3,
        "mrp": 149.0,
        "final_price": 119.0,
        "variant": {"color": ["white", "black"]},
        "rating": 4.5,
        "return_policy": "15-day return window",
        "brand": "SoundWave",
        "category": "tech_accessories",
        "tags": ["earbuds", "wireless", "audio", "music", "tech", "headphones"],
    },
    {
        "sku_name": "Active Smart Fitness Band",
        "sku_id": "FNL-015",
        "max_quantity": 4,
        "mrp": 75.0,
        "final_price": 59.99,
        "variant": {"strap_color": ["black", "blue", "pink"]},
        "rating": 4.4,
        "return_policy": "15-day return window",
        "brand": "FitTrack",
        "category": "tech_accessories",
        "tags": ["fitness band", "smartwatch", "tracker", "health", "tech"],
    },
    {
        "sku_name": "Midnight Orchid Eau De Parfum 50ml",
        "sku_id": "FNL-016",
        "max_quantity": 2,
        "mrp": 85.0,
        "final_price": 75.0,
        "variant": {},
        "rating": 4.8,
        "return_policy": "No returns on opened items",
        "brand": "L'Essence",
        "category": "fragrance",
        "tags": ["perfume", "fragrance", "women", "scent", "luxury"],
    },
    {
        "sku_name": "Ocean Breeze Men's Cologne 100ml",
        "sku_id": "FNL-017",
        "max_quantity": 3,
        "mrp": 65.0,
        "final_price": 55.0,
        "variant": {},
        "rating": 4.6,
        "return_policy": "No returns on opened items",
        "brand": "AquaMan",
        "category": "fragrance",
        "tags": ["cologne", "fragrance", "men", "scent"],
    },
    {
        "sku_name": "Vintage Wash Denim Jacket",
        "sku_id": "FNL-018",
        "max_quantity": 4,
        "mrp": 90.0,
        "final_price": 79.0,
        "variant": {"size": ["S", "M", "L", "XL"]},
        "rating": 4.7,
        "return_policy": "30-day return window",
        "brand": "DenimCrafters",
        "category": "apparel",
        "tags": ["jacket", "denim", "outerwear", "vintage", "casual"],
    },
    {
        "sku_name": "Chunky Knit Winter Beanie",
        "sku_id": "FNL-019",
        "max_quantity": 10,
        "mrp": 25.0,
        "final_price": 18.0,
        "variant": {"color": ["mustard", "navy", "cream", "burgundy"]},
        "rating": 4.5,
        "return_policy": "15-day return window",
        "brand": "WinterWarm",
        "category": "accessories",
        "tags": ["beanie", "hat", "winter", "knit", "accessories"],
    },
    {
        "sku_name": "Women's Leather Crossbody Purse",
        "sku_id": "FNL-020",
        "max_quantity": 3,
        "mrp": 130.0,
        "final_price": 95.0,
        "variant": {"color": ["black", "caramel", "blush"]},
        "rating": 4.8,
        "return_policy": "30-day return window",
        "brand": "Lusso",
        "category": "accessories",
        "tags": ["purse", "bag", "leather", "crossbody", "women", "accessories"],
    },
]


def search_products(query: str, entities: dict | None = None) -> list[dict]:
    """
    Simple keyword-based product search against the mock catalog.
    Returns matching products sorted by relevance (number of tag matches).
    """
    query_lower = query.lower()
    query_words = set(query_lower.split())

    # Also include entity values as search terms
    if entities:
        for v in entities.values():
            if isinstance(v, str):
                query_words.update(v.lower().split())
            elif isinstance(v, list):
                for item in v:
                    if isinstance(item, str):
                        query_words.update(item.lower().split())

    scored = []
    for product in PRODUCT_CATALOG:
        score = 0
        tags = product.get("tags", [])
        name_lower = product["sku_name"].lower()
        cat_lower = product.get("category", "").lower()

        for word in query_words:
            # Tag match
            for tag in tags:
                if word in tag:
                    score += 2
            # Name match
            if word in name_lower:
                score += 3
            # Category match
            if word in cat_lower:
                score += 2

        if score > 0:
            scored.append((score, product))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in scored]
