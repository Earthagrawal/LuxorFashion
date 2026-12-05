"""
Module: hierarchical_run_search.py
─────────────────────────────────────────────────────────────────────────────
End-to-end execution pipeline for the Hierarchical Facet Search Engine.
Handles extraction, Cypher compilation, Neo4j query execution, and SKU mapping.
─────────────────────────────────────────────────────────────────────────────
"""

import os
import time
import json
import logging
from typing import Dict, Any, List
from Connectors.neo4j_client import get_driver
from Connectors.llm_client import get_llm
from utils.Search.hierarchical_extraction import extract_hierarchical_filters
from utils.Search.hierarchical_cypher_builders import build_hierarchical_cypher_query

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def run_hierarchical_search(query: str, limit: int = 20) -> Dict[str, Any]:
    """
    Execute end-to-end hierarchical facet search against Neo4j.
    """
    _t_start = time.time()
    
    # Clean query from UI/agent decorators (e.g. '@fn17 ...')
    clean_query = query
    if clean_query.startswith("@"):
        parts = clean_query.split(" ", 1)
        if len(parts) > 1:
            clean_query = parts[1]

    logger.info(f"[HIERARCHICAL-SEARCH] Processing search for query: '{clean_query}'")

    llm = get_llm()
    driver = get_driver()

    # Step 1: LLM Extraction
    _t0 = time.time()
    extraction = extract_hierarchical_filters(clean_query, llm)
    logger.info(f"[PERF] Extraction step: {time.time() - _t0:.3f}s")
    logger.debug(f"[ENTITY EXTRACTION RESULT]: {json.dumps(extraction)}")

    # Step 2: Cypher Compilation
    _t0 = time.time()
    cypher_query, params = build_hierarchical_cypher_query(extraction, limit=limit)
    logger.info(f"[PERF] Cypher compilation: {time.time() - _t0:.4f}s")
    logger.debug(f"[COMPILED CYPHER QUERY]: {cypher_query} | PARAMS: {params}")

    # Step 3: Neo4j Execution
    _t0 = time.time()
    products: List[Dict[str, Any]] = []

    try:
        with driver.session() as session:
            db_res = session.run(cypher_query, params)
            for record in db_res:
                selling_price = record.get("selling_price")
                mrp = record.get("mrp")
                
                # Available stock directly from STOCKED_IN relationship
                stock_avail = record.get("available_stock")
                total_stock = record.get("total_stock")
                
                stock_count = stock_avail if stock_avail is not None else (total_stock if total_stock is not None else 100)
                in_stock = bool(record.get("in_stock", True)) and (stock_count > 0)
                
                base_price = float(record.get("price") or 0.0)
                final_price = float(selling_price if selling_price is not None else base_price or 1999.0)
                final_mrp = float(mrp if mrp is not None else final_price)

                prod_dict = {
                    "id": record.get("id"),
                    "name": record.get("name") or "Luxury Article",
                    "description": record.get("description", ""),
                    "category": record.get("category"),
                    "subcategory": record.get("subcategory"),
                    "type": record.get("type", "NA"),
                    "gender": record.get("gender"),
                    "color": record.get("color"),
                    "color_en": record.get("color_en") or record.get("color"),
                    "material": record.get("material"),
                    "line": record.get("line"),
                    "tier": record.get("tier"),
                    "season": record.get("season"),
                    "price": final_price,
                    "final_price": final_price,
                    "mrp": final_mrp,
                    "available_stock": int(stock_count),
                    "qty": int(stock_count),
                    "image_url": record.get("image_url", ""),
                    "in_stock": in_stock,
                    "matched_item": record.get("matched_item"),
                    "tags": [t for t in [record.get("category"), record.get("subcategory"), record.get("type"), record.get("color"), record.get("color_en"), record.get("material"), record.get("line")] if t and t != "NA"]
                }
                products.append(prod_dict)

        logger.info(f"[PERF] Neo4j query execution: {time.time() - _t0:.3f}s (Returned {len(products)} products)")

    except Exception as e:
        logger.warning(f"[HIERARCHICAL-SEARCH] Neo4j query failed ({e}), using fallback")
        raise

    logger.info(f"[PERF] Total Hierarchical Search Pipeline: {time.time() - _t_start:.3f}s")
    return {
        "query": query,
        "extraction": extraction,
        "cypher_query": cypher_query,
        "parameters": params,
        "results": products
    }

