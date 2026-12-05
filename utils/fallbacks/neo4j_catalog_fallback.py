"""
Fallback logic for Neo4j Graph Search failures.
"""

from merchant_agent.catalog import search_products as catalog_search_products
from Models.mandate_models import SKUItem
from utils.logging_utils.logger import setup_logging

logger = setup_logging("neo4j_fallback")

def execute_neo4j_fallback(query: str, entities: list) -> list:
    """
    Fallback: Uses the hardcoded catalog search if Neo4j fails.
    Products from the fallback catalog are NOT real inventory.
    Mark them all as out-of-stock (qty=0) so the UI can grey them
    out and prevent add-to-cart actions.
    """
    logger.warning(f"[FALLBACK] Executing Neo4j catalog fallback for query: '{query}'")
    catalog_products = catalog_search_products(query, entities)
    sku_items = []
    
    for p in catalog_products:
        sku = SKUItem(
            sku_name=p["sku_name"],
            sku_id=p["sku_id"],
            max_quantity=p["max_quantity"],
            mrp=p["mrp"],
            final_price=p["final_price"],
            variant=p.get("variant", {}),
            rating=p.get("rating"),
            return_policy=p.get("return_policy"),
            qty=0,
            tags=p.get("tags", []),
            brand=p.get("brand"),
            selected=False,
        )
        sku_items.append(sku)
        
    return sku_items
