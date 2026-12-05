# /////////////////////////////////
# 1. MASTER GRAPH SCHEMA & METADATA
# /////////////////////////////////

GRAPH_SCHEMA = [
    {"source": "Article", "destination": "Style", "rel": "HAS_STYLE"},
    {"source": "Style", "destination": "Article", "rel": "STYLE_OF"},
    {"source": "Style", "destination": "Material", "rel": "HAS_MATERIAL"},
    {"source": "Material", "destination": "Style", "rel": "MATERIAL_OF"},
    {"source": "Article", "destination": "Color", "rel": "HAS_COLOR"},
    {"source": "Color", "destination": "Article", "rel": "COLOR_OF"},
    {"source": "Article", "destination": "Segment", "rel": "HAS_SEGMENT"},
    {"source": "Segment", "destination": "Article", "rel": "SEGMENT_OF"},
    {"source": "Article", "destination": "Line", "rel": "HAS_LINE"},
    {"source": "Line", "destination": "Article", "rel": "LINE_OF"},
    {"source": "Article", "destination": "Tier", "rel": "HAS_TIER"},
    {"source": "Tier", "destination": "Article", "rel": "TIER_OF"},
    {"source": "Article", "destination": "Gender", "rel": "FOR_GENDER"},
    {"source": "Gender", "destination": "Article", "rel": "GENDER_OF"},
    {"source": "Article", "destination": "Season", "rel": "FOR_SEASON"},
    {"source": "Season", "destination": "Article", "rel": "SEASON_FOR"},
    {"source": "Article", "destination": "Size", "rel": "HAS_SIZE"},
    {"source": "Size", "destination": "Article", "rel": "SIZE_OF"},
    {"source": "Article", "destination": "Store", "rel": "STOCKED_IN"},
    
    # Optional implicit reverses/geography mappings that could be traversed
    {"source": "Store", "destination": "Article", "rel": "STOCKS_ARTICLE"},
    {"source": "Store", "destination": "Region", "rel": "LOCATED_IN"},
    {"source": "Region", "destination": "Store", "rel": "CONTAINS_STORE"},
    {"source": "Article", "destination": "City", "rel": "AVAILABLE_IN_CITY"},
    {"source": "City", "destination": "Article", "rel": "CITY_HAS_ARTICLE"},

    # Global Clusters
    {"source": "Article", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Style", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Color", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Material", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Segment", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Line", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Tier", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Gender", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Season", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Size", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Store", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "City", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Region", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"},
    {"source": "Article", "destination": "Occasion", "rel": "SUITED_FOR"},
    {"source": "Occasion", "destination": "Article", "rel": "OCCASION_OF"},
    {"source": "Occasion", "destination": "Cluster", "rel": "BELONGS_TO_CLUSTER"}
]

FILTER_METADATA = {
    'Article': "The foundational fashion item or article of clothing (e.g., 'M45900' or 'Multipass').",
    'Style': "Article style and material combination (e.g., 'STY-Crocodile_Leather-M45900').",
    'Color': "Specific color identifier (e.g., 'NOIR').",
    'Material': "Primary material composition of the article (e.g., 'Calfskin Leather', 'Monogram Canvas').",
    'Segment': "The product group, type, or segment (e.g., 'Handbags - Shoulder Bag').",
    'Line': "The brand line or signature collection (e.g., 'Monogram').",
    'Tier': "General classification of product exclusivity (e.g., 'Premium').",
    'Gender': "The target gender demographic (e.g., 'Women', 'Unisex', 'Men').",
    'Season': "Collection release season (e.g., 'Core Collection', 'Spring/Summer').",
    'Size': "The size identifier (e.g., 'OS' or '39').",
    'Store': "Specific retail location or branch identifier.",
    'City': "The city where a store is located (e.g., 'Paris').",
    'Region': "The geographic region for a store (e.g., 'EMEA').",
    'Occasion': "Usage context or appropriate event for the article (e.g., 'Partywear', 'Wedding Wear', 'Everyday Luxury')."
}

# ////////////////////////////////////////////
# CORE: from tool kwargs → run Cypher → return
# ////////////////////////////////////////////
FILTER_KWARG_TO_NODE_TYPE = {
    "articles": "Article",
    "styles": "Style",
    "colors": "Color",
    "materials": "Material",
    "segments": "Segment",
    "lines": "Line",
    "tiers": "Tier",
    "genders": "Gender",
    "seasons": "Season",
    "sizes": "Size",
    "stores": "Store",
    "cities": "City",
    "regions": "Region",
    "occasions": "Occasion"
}