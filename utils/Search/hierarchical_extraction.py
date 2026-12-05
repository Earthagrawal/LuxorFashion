"""
Module: hierarchical_extraction.py
─────────────────────────────────────────────────────────────────────────────
Hierarchical Entity Extraction Engine for Luxor Fashion Commerce.
Extracts canonical hierarchy slots with strict 'NA' defaulting and multi-item
intent detection (for UNION queries).
─────────────────────────────────────────────────────────────────────────────
"""

import json
import logging
from typing import Dict, Any, List
from Models.models import NaturalQueryRequest

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Canonical Taxonomy Enums (with mandatory 'NA' for unconstrained slots)
# ---------------------------------------------------------------------------

TAXONOMY: Dict[str, List[str]] = {
    "gender": ["Women", "Men", "Unisex", "NA"],
    "category": [
        "Handbags",
        "Shoes",
        "Jackets & Outerwear",
        "Shirts, Polos & T-Shirts",
        "Dresses",
        "Pants",
        "Wallets & Small Leather Goods",
        "Travel & Luggage",
        "Sunglasses",
        "Belts",
        "Jewellery (Bracelets)",
        "Watches",
        "Accessories & Lifestyle",
        "Fragrances",
        "NA"
    ],
    "subcategory": [
        # Handbags
        "Handbags - Clutch", "Handbags - Crossbody", "Handbags - Shoulder Bag", "Handbags - Tote",
        # Shoes
        "Shoes - Classic", "Shoes - Pump", "Shoes - Sneaker",
        # Jackets & Outerwear
        "Jackets & Outerwear - Cardigan", "Jackets & Outerwear - Coat", "Jackets & Outerwear - Jacket", "Jackets & Outerwear - Parka", "Jackets & Outerwear - Pullover",
        # Shirts, Polos & T-Shirts
        "Shirts, Polos & T-Shirts - Shirt", "Shirts, Polos & T-Shirts - Polo", "Shirts, Polos & T-Shirts - T-Shirt",
        # Dresses
        "Dresses - Dress",
        # Pants
        "Pants - Jeans", "Pants - Pants", "Pants - Ski Pants",
        # Wallets & Small Leather Goods
        "Wallets & Small Leather Goods - Card Holder", "Wallets & Small Leather Goods - Pouch", "Wallets & Small Leather Goods - Wallet",
        # Travel & Luggage
        "Travel & Luggage - Duffle", "Travel & Luggage - Keepall", "Travel & Luggage - Rolling Luggage",
        # Sunglasses
        "Sunglasses - Aviator", "Sunglasses - Cat Eye", "Sunglasses - Classic", "Sunglasses - Square",
        # Belts
        "Belts - Classic", "Belts - Reversible", "Belts - Statement",
        # Jewellery
        "Jewellery (Bracelets) - Chain", "Jewellery (Bracelets) - Cord", "Jewellery (Bracelets) - Cuff",
        "Jewellery (Bracelets) - Earring", "Jewellery (Bracelets) - Necklace", "Jewellery (Bracelets) - Ring",
        # Watches
        "Watches - Clock", "Watches - Strap", "Watches - Watches", "Watches - Watch Case",
        # Accessories & Lifestyle
        "Accessories & Lifestyle - Bag Charm & Key Holder", "Accessories & Lifestyle - Lifestyle",
        # Fragrances
        "Fragrances - Travel Spray",
        "NA"
    ],
    "type": [
        "Reversible",
        "Bomber",
        "Leather",
        "Varsity",
        "Puffer",
        "Trucker",
        "Blouson",
        "Workwear",
        "Collarless",
        "NA"
    ],
    "line": [
        "Monogram",
        "Damier",
        "Epi",
        "Capucines",
        "LV AEROGRAM",
        "Core",
        "NA"
    ],
    "color": [
        "Black",
        "White",
        "Blue",
        "Red",
        "Brown",
        "Pink",
        "Green",
        "Grey",
        "Beige",
        "Gold",
        "Silver",
        "Yellow",
        "Orange",
        "Purple",
        "Multicolor",
        "NA"
    ],
    "material": [
        "Leather",
        "Calfskin Leather",
        "Monogram Canvas",
        "Crocodile Leather",
        "Lambskin",
        "Epi Leather",
        "Denim",
        "Silk",
        "Cotton",
        "Wool",
        "Rubber",
        "NA"
    ],
    "tier": ["Core", "Premium", "NA"],
    "season": [
        "CONTINUITY",
        "Core Collection",
        "FW25",
        "SS25",
        "SS26",
        "FW26",
        "Cruise 25",
        "Pre-Fall 25",
        "NA"
    ],
    "occasion": [
        "Everyday Luxury",
        "Evening Wear",
        "Business",
        "Festive",
        "Casual Luxury",
        "Sporty Luxury",
        "Travel",
        "NA"
    ],
    "city": [
        "Paris",
        "London",
        "New York",
        "Los Angeles",
        "Miami",
        "Tokyo",
        "Singapore",
        "Shanghai",
        "Dubai",
        "Sydney",
        "Milan",
        "Geneva",
        "NA"
    ]
}


def build_hierarchical_extraction_prompt(query: str) -> str:
    """Build the prompt enforcing the exact grounded hierarchy."""
    return f"""You are an expert luxury catalog query parser.
Analyze the user query. Determine if the user is asking for:
1. A SINGLE product intent (e.g. "black leather shoulder bag", "sneakers for men"). Set "is_multi_item": false with 1 item in "items".
2. MULTIPLE distinct product intents (e.g. "black shirt and yellow shirts", "red handbag and white sneakers"). Set "is_multi_item": true with a separate item object in "items" for each requested product.

### CRITICAL EXTRACTION RULES:
1. For every slot in "grounded_filters", choose STRICTLY from the allowed values in the Taxonomy below.
2. If a slot is NOT mentioned or NOT clearly implied, you MUST set its value to "NA".
3. Lowest Grounding Principle:
   - When a specific subcategory is mentioned, ground both "category" AND "subcategory":
     * "key pouch", "pouch", "pochette cles", "toilet pouch", "pencil pouch" -> category: "Wallets & Small Leather Goods", subcategory: "Wallets & Small Leather Goods - Pouch"
     * "bag charm", "key charm", "key holder", "keychain", "dragonne" -> category: "Accessories & Lifestyle", subcategory: "Accessories & Lifestyle - Bag Charm & Key Holder"
     * "card holder", "cardholder" -> category: "Wallets & Small Leather Goods", subcategory: "Wallets & Small Leather Goods - Card Holder"
     * "wallet", "pocket organizer" -> category: "Wallets & Small Leather Goods", subcategory: "Wallets & Small Leather Goods - Wallet"
     * "t-shirt", "t shirt", "tee" -> subcategory: "Shirts, Polos & T-Shirts - T-Shirt"
     * "polo", "polo shirt" -> subcategory: "Shirts, Polos & T-Shirts - Polo"
     * "shirt", "silk shirt", "button-down", "dress shirt" -> subcategory: "Shirts, Polos & T-Shirts - Shirt"
     * "sneakers", "trainers" -> category: "Shoes", subcategory: "Shoes - Sneaker"
     * "pumps", "heels" -> category: "Shoes", subcategory: "Shoes - Pump"
     * "ring", "rings" -> category: "Jewellery (Bracelets)", subcategory: "Jewellery (Bracelets) - Ring"
     * "earring", "earrings", "studs", "hoops" -> category: "Jewellery (Bracelets)", subcategory: "Jewellery (Bracelets) - Earring"
     * "necklace", "pendant" -> category: "Jewellery (Bracelets)", subcategory: "Jewellery (Bracelets) - Necklace"
     * "cuff", "bracelet" -> category: "Jewellery (Bracelets)", subcategory: "Jewellery (Bracelets) - Cuff"
     * "cord bracelet", "lockit cord" -> category: "Jewellery (Bracelets)", subcategory: "Jewellery (Bracelets) - Cord"
     * "chain bracelet", "gold chain" -> category: "Jewellery (Bracelets)", subcategory: "Jewellery (Bracelets) - Chain"
     * "classic belt" -> category: "Belts", subcategory: "Belts - Classic"
     * "reversible belt" -> category: "Belts", subcategory: "Belts - Reversible"
     * "statement belt" -> category: "Belts", subcategory: "Belts - Statement"
     * "dress", "fitted dress", "toweling dress", "shirt dress", "gown" -> category: "Dresses", subcategory: "Dresses - Dress"
     * "pants", "trousers" -> category: "Pants", subcategory: "Pants - Pants"
     * "jeans", "denim pants" -> category: "Pants", subcategory: "Pants - Jeans"
     * "ski pants", "down pants" -> category: "Pants", subcategory: "Pants - Ski Pants"
     * "watch", "watches", "wristwatch", "wristwatches", "automatic watch", "diver watch", "timepiece", "tambour" -> category: "Watches", subcategory: "Watches - Watches"
     * "watch case", "watch box", "3 watch case" -> category: "Watches", subcategory: "Watches - Watch Case"
     * "watch strap", "rubber strap", "canvas strap", "strap" -> category: "Watches", subcategory: "Watches - Strap"
     * "table clock", "trunk clock", "clock", "clock charm" -> category: "Watches", subcategory: "Watches - Clock"
     * "teapot", "dog bowl", "dog harness", "dog collar", "poop bag holder", "cat door sign", "napkin rings", "shoe box", "headband", "lifestyle" -> category: "Accessories & Lifestyle", subcategory: "Accessories & Lifestyle - Lifestyle"
   - When a BROAD/GENERAL category is requested (e.g. "belt", "leather belt", "black belt", "jackets", "outfits", "jewellery", "women accessories", "accessories", "lifestyle", "bags", "shoes", "luggage", "sunglasses", "perfume/fragrance", "dresses", "pants", "jeans") without specifying a sub-type, ground the "category" and set "subcategory": "NA" so all styles in that category match. Note: "watch" / "watches" is NOT broad and MUST ground to "Watches - Watches". Never default general queries like "leather belt" to "Belts - Classic".
4. Jacket Type Extraction:
   - When searching for jackets, ground the "type" slot if specified:
     * "reversible jacket", "reversible bomber", "reversible blouson" -> type: "Reversible"
     * "bomber jacket", "bomber" -> type: "Bomber"
     * "leather jacket" -> type: "Leather", material: "Leather"
     * "puffer jacket", "down jacket" -> type: "Puffer"
     * "trucker jacket", "denim trucker" -> type: "Trucker"
     * "varsity jacket" -> type: "Varsity"
     * "workwear jacket" -> type: "Workwear"
     * Otherwise for generic jackets without a specific style type, set "type": "NA".
5. Negative Intent: Put excluded attributes (e.g. "without Monogram", "not black") in "negative_filters", otherwise set to "NA".
6. Color Mapping: Extract the standard English color name:
   - "black", "noir", "dark", "onyx" -> "Black"
   - "white", "blanc", "ivory", "cream" -> "White"
   - "red", "rouge", "cherry", "cerise" -> "Red"
   - "blue", "bleu", "navy", "denim" -> "Blue"
   - "brown", "marron", "chocolate", "tan" -> "Brown"
   - "grey", "gray", "gris", "gunmetal", "slate" -> "Grey"
   - "green", "vert", "olive", "emerald" -> "Green"
   - "pink", "rose", "fuchsia" -> "Pink"
   - "beige", "nude", "taupe", "sand", "vanille" -> "Beige"
   - "gold", "golden", "metallic gold", "yellow gold" -> "Gold"
   - "silver", "argent", "metallic", "chrome", "steel" -> "Silver"
   - "yellow", "lemon", "mustard", "canary" -> "Yellow" (Note: "yellow" is distinct from "Gold")
   - "orange", "tangerine", "coral" -> "Orange"
   - "purple", "mauve", "lilac", "violet", "lavender" -> "Purple"
   - "multicolor", "multi", "floral", "rainbow", "multi-color", "colorful" -> "Multicolor"
7. Strict Occasion Rule:
   - DO NOT extract or infer "occasion" from context (e.g. "birthday", "father", "mom", "dinner", "gift", "outfit", "weekend", "work").
   - ONLY extract "occasion" if the user EXPLICITLY and LITERALLY specifies an occasion term (e.g., "party wear", "evening wear", "formal", "wedding", "festive", "business meeting").
   - If no explicit occasion is named, or if user mentions "occasion in na", "no occasion", or "any occasion", you MUST ALWAYS set "occasion": "NA".

### TAXONOMY VALUES:
{json.dumps(TAXONOMY, indent=2)}

### OUTPUT JSON SCHEMA:
{{
  "user_query": "{query}",
  "is_multi_item": true/false,
  "items": [
    {{
      "item_label": "<descriptive_identifier_e.g._black_shirt>",
      "grounded_filters": {{
        "gender": "<Women | Men | Unisex | NA>",
        "category": "<Category value from taxonomy | NA>",
        "subcategory": "<Subcategory value from taxonomy | NA>",
        "type": "<Type value from taxonomy | NA>",
        "line": "<Line value from taxonomy | NA>",
        "color": "<Color value from taxonomy | NA>",
        "material": "<Material value from taxonomy | NA>",
        "tier": "<Core | Premium | NA>",
        "season": "<Season value from taxonomy | NA>",
        "occasion": "<Occasion value from taxonomy | NA>",
        "city": "<City value from taxonomy | NA>"
      }},
      "negative_filters": {{
        "line": "<Line value to exclude | NA>",
        "color": "<Color value to exclude | NA>",
        "material": "<Material value to exclude | NA>"
      }}
    }}
  ]
}}

USER QUERY: "{query}"
"""


def extract_hierarchical_filters(query: str, llm) -> dict:
    """Extract grounded hierarchical slots and multi-item intents using LLM."""
    prompt = build_hierarchical_extraction_prompt(query)
    try:
        logger.info(f"[EXTRACT] Invoking LLM for query: '{query}'")
        response = llm.invoke(prompt)
        content = response.content.strip()
        if content.startswith("```json"): content = content[7:]
        elif content.startswith("```"): content = content[3:]
        if content.endswith("```"): content = content[:-3]
        
        parsed = json.loads(content.strip())
        logger.info(f"[EXTRACT] Successfully extracted {len(parsed.get('items', []))} item intents")
        return parsed
    except Exception as e:
        logger.error(f"[EXTRACT] Failed to parse LLM extraction response: {e}")
        return {
            "user_query": query,
            "is_multi_item": False,
            "items": [{
                "item_label": "default_query",
                "grounded_filters": {},
                "negative_filters": {}
            }]
        }
