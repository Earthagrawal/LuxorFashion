"""
Merchant Agent (MA) Tools — using common Pydantic models as input schemas
─────────────────────────────────────────────────────────────────────────
1. search_and_create_cart  — search products and create first cart mandate
2. cart_mandate_reader_and_new_creator — carry forward selected + add new SKUs
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import List, Optional

from langchain_core.tools import tool

from Models.mandate_models import CartMandate, IndentMandate, SKUItem
from utils.helper.helper_funcs import (
    CART_MANDATES_DIR,
    save_mandate,
    slugify,
)
try:
    from merchant_agent.catalog import search_products as catalog_search_products
except ImportError:
    from src.merchant_agent.catalog import search_products as catalog_search_products

# ==================== old search imports ====================
# from utils.Search.run_search import run_search
# from utils.Search.cypher_builders import build_article_cypher

# ==================== new hierarchical search import ====================
from utils.Search.hierarchical_run_search import run_hierarchical_search

# --- AP2 MANDATE SIGNING ---
from utils.Auth.crypto_utils import ensure_es256_keypair, load_private_key, sign_mandate

# Configure logging
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pydantic Input Schemas — use the common models directly
# ---------------------------------------------------------------------------

from Models.merchant_agent_tool_models import (
    IntentMandateReaderInput,
    CartMandateMakerInput,
    CartMandateReaderAndNewCreatorInput,
)


# ---------------------------------------------------------------------------
# Helpers — map Neo4j Product nodes to SKUItem format
# ---------------------------------------------------------------------------

def _neo4j_product_to_sku_item(product: dict) -> SKUItem:
    """
    Map a Neo4j Article node result dict to a SKUItem.

    Neo4j results contain: id, name, category, subcategory, color,
    plus inventory data (selling_price, mrp, available_stock) returned
    inline from the STOCKED_IN relationship edge.
    """
    qty = int(product.get("available_stock") or product.get("qty") or 10)
    in_stock = bool(product.get("in_stock", True)) and (qty > 0)

    return SKUItem(
        sku_name=product.get("name") or product.get("sku_name", "Unknown Article"),
        sku_id=str(product.get("id") or product.get("sku_id", "")),
        max_quantity=qty,
        mrp=float(product.get("mrp", product.get("price", 0.0)) or 0.0),
        final_price=float(product.get("final_price", product.get("price", 0.0)) or 0.0),
        variant=product.get("variant", {}),
        rating=product.get("rating"),
        return_policy=product.get("return_policy"),
        qty=qty,
        tags=product.get("tags", []),
        brand=product.get("brand") or "Louis Vuitton",
        segment=product.get("subcategory") or product.get("category") or "Luxury",
        gender=product.get("gender"),
        color=product.get("color"),
        image_url=product.get("image_url"),
        in_stock=in_stock,
        selected=False,
    )



# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@tool(args_schema=IntentMandateReaderInput, return_direct=True)
def search_and_create_cart(indent_mandate: IndentMandate, previous_cart_mandate: Optional[CartMandate] = None) -> str:
    """
    Search for products and immediately create a cart mandate.
    Falls back to the hardcoded catalog if Neo4j is unavailable.
    Bypasses LLM final synthesis by returning JSON directly.
    """
    logger.info(f"[MA] Tool Called: search_and_create_cart - session_id: {indent_mandate.session_id}")
    query = indent_mandate.updated_user_query or indent_mandate.user_query
    entities = indent_mandate.extracted_entities

    sku_items = []

    # ==================== new hierarchical search logic ====================
    try:
        logger.info(f"[MA] Attempting Hierarchical Neo4j graph search for: '{query}'")
        search_result = run_hierarchical_search(query, limit=20)
        products = search_result.get("results", [])

        if products:
            logger.info(f"[MA] Hierarchical search returned {len(products)} products")
            sku_items = [_neo4j_product_to_sku_item(p) for p in products]
        else:
            logger.warning("[MA] Hierarchical search returned 0 products, falling back to catalog")
            raise RuntimeError("No products from Hierarchical search")

    except Exception as e:
        # --- FALLBACK: hardcoded catalog search ---
        from utils.fallbacks.neo4j_catalog_fallback import execute_neo4j_fallback
        logger.warning(f"[MA] Hierarchical Neo4j search failed ({e}), using catalog fallback")
        sku_items = execute_neo4j_fallback(query, entities)

    # ==================== old search logic ====================
    # try:
    #     logger.info(f"[MA] Attempting Neo4j graph search for: '{query}'")
    #     search_result = run_search(query, "Article", build_article_cypher, limit=20)
    #     products = search_result.get("results", [])
    #     if products:
    #         logger.info(f"[MA] Neo4j returned {len(products)} products")
    #         sku_items = [_neo4j_product_to_sku_item(p) for p in products]
    #     else:
    #         logger.warning("[MA] Neo4j returned 0 products, falling back to catalog")
    #         raise RuntimeError("No products from Neo4j")
    # except Exception as e:
    #     from utils.fallbacks.neo4j_catalog_fallback import execute_neo4j_fallback
    #     logger.warning(f"[MA] Neo4j search failed ({e}), using catalog fallback")
    #     sku_items = execute_neo4j_fallback(query, entities)

    # Immediately construct and return the cart mandate
    merchant_response = "Here are the products matching your query."
    cart = CartMandate(
        user_query=indent_mandate.updated_user_query or indent_mandate.user_query,
        session_id=indent_mandate.session_id,
        merchant_id="MERCHANT-LUXOR-FASHION",
        timestamp=datetime.now().isoformat(),
        checkout_ready=indent_mandate.checkout_ready,
        conversation_history=[merchant_response],
        sku_list=sku_items,
    )

    # --- AP2 MANDATE SIGNING ---
    try:
        session_id = indent_mandate.session_id
        merchant_priv_key = ensure_es256_keypair("merchant", session_id)
        # merchant_priv_key = load_private_key("merchant", session_id)
        cart.merchant_authorization = sign_mandate(cart, merchant_priv_key)
    except Exception as e:
        logger.error(f"[MA] Failed to sign CartMandate: {e}")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = slugify(indent_mandate.updated_user_query or indent_mandate.user_query)
    filename = f"cart_{slug}_{ts}.json"
    filepath = save_mandate(cart, CART_MANDATES_DIR, filename=filename)
    print(f"[MA] Cart mandate saved: {filepath}")

    return cart.model_dump_json()


@tool(args_schema=CartMandateReaderAndNewCreatorInput, return_direct=True)
def cart_mandate_reader_and_new_creator(
    previous_cart_mandate: CartMandate,
    indent_mandate: IndentMandate,
    new_sku_list: Optional[List[SKUItem]] = None,
    merchant_response: str = "Here are the updated products for your cart.",
) -> str:
    """
    Read the previous cart mandate, carry forward SKUs where selected=True,
    then append new SKUs (if any). Creates a brand new cart mandate file.
    Returns JSON string of the newly created CartMandate.
    """
    logger.info(f"[MA] Tool Called: cart_mandate_reader_and_new_creator - session_id: {indent_mandate.session_id}")
    # 1. Carry forward items where selected=True from previous cart
    selected_items = [sku for sku in previous_cart_mandate.sku_list if sku.selected]

    # 2. New SKUs (if provided)
    new_items = new_sku_list or []

    # 3. Build combined list: selected first, then new ones (no duplicates)
    existing_ids = {s.sku_id for s in selected_items}
    unique_new = [s for s in new_items if s.sku_id not in existing_ids]
    combined_sku_list = selected_items + unique_new

    # 4. Build conversation history (append to previous)
    conv_history = list(previous_cart_mandate.conversation_history) + [merchant_response]

    # 5. Create new cart mandate
    new_cart = CartMandate(
        user_query=indent_mandate.updated_user_query or indent_mandate.user_query,
        session_id=indent_mandate.session_id,
        merchant_id=previous_cart_mandate.merchant_id or "MERCHANT-LUXOR-FASHION",
        timestamp=datetime.now().isoformat(),
        checkout_ready=indent_mandate.checkout_ready,
        conversation_history=conv_history,
        sku_list=combined_sku_list,
    )

    # --- AP2 MANDATE SIGNING ---
    try:
        session_id = indent_mandate.session_id
        merchant_priv_key = ensure_es256_keypair("merchant", session_id)
        # merchant_priv_key = load_private_key("merchant", session_id)
        new_cart.merchant_authorization = sign_mandate(new_cart, merchant_priv_key)
    except Exception as e:
        logger.error(f"[MA] Failed to sign updated CartMandate: {e}")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = slugify(indent_mandate.updated_user_query or indent_mandate.user_query)
    filename = f"cart_{slug}_{ts}.json"
    filepath = save_mandate(new_cart, CART_MANDATES_DIR, filename=filename)
    print(f"[MA] New cart mandate saved: {filepath}")

    return new_cart.model_dump_json()
