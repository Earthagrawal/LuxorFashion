"""
Module: hierarchical_cypher_builders.py
─────────────────────────────────────────────────────────────────────────────
Deterministic Cypher Query Compiler for the Hierarchical Search Engine.
Builds high-performance parameterized queries against embedded Article node
properties and compiles multi-item UNION requests.
─────────────────────────────────────────────────────────────────────────────
"""

import logging
from typing import Dict, Any, Tuple, List

logger = logging.getLogger(__name__)


def compile_single_item_cypher(item: dict, item_idx: int, limit_per_item: int = 10) -> Tuple[str, Dict[str, Any]]:
    """
    Compile Cypher for one item intent matching directly on (:Article) node properties.
    All slots with value 'NA' are dynamically omitted.
    """
    pos = item.get("grounded_filters", {})
    neg = item.get("negative_filters", {})
    label = item.get("item_label", f"item_{item_idx}")
    
    params: Dict[str, Any] = {}
    conditions: List[str] = []
    
    # 1. Direct Embedded Property Matches
    direct_fields = [
        "gender", "category", "subcategory", "type", "line",
        "color", "material", "tier", "season", "occasion"
    ]
    for field in direct_fields:
        val = pos.get(field)
        if val and val != "NA":
            p_key = f"p_{item_idx}_{field}"
            params[p_key] = val
            if field == "material" and str(val).lower() == "leather":
                conditions.append(f"(a.material CONTAINS ${p_key} OR a.material IN ['Lambskin', 'Calfskin Leather', 'Epi Leather', 'Crocodile Leather'])")
            elif field == "gender" and val in ["Men", "Women"]:
                conditions.append(f"(a.gender = ${p_key} OR a.gender = 'Unisex')")
            elif field == "type":
                conditions.append(f"(a.type = ${p_key} OR a.name CONTAINS ${p_key} OR a.description CONTAINS ${p_key})")
            else:
                conditions.append(f"a.{field} = ${p_key}")
            
    # 2. Direct Property Exclusions (negative intent)
    for field in ["line", "color", "material", "category", "gender", "type"]:
        val = neg.get(field)
        if val and val != "NA":
            p_key = f"neg_{item_idx}_{field}"
            params[p_key] = val
            conditions.append(f"a.{field} <> ${p_key}")
            
    # 3. Relational City Check (if specified)
    if pos.get("city") and pos["city"] != "NA":
        p_key = f"p_{item_idx}_city"
        params[p_key] = pos["city"]
        conditions.append(f"EXISTS {{ MATCH (a)-[:AVAILABLE_IN_CITY]->(:City {{name: ${p_key}}}) }}")
        
    where_clause = "WHERE " + "\n  AND ".join(conditions) if conditions else ""
    
    # Single Item Return Block
    query = f"""MATCH (a:Article)
{where_clause}
RETURN a.id AS id,
       a.name AS name,
       a.description AS description,
       a.category AS category,
       a.subcategory AS subcategory,
       coalesce(a.type, 'NA') AS type,
       a.gender AS gender,
       a.color AS color,
       coalesce(a.color_en, a.color) AS color_en,
       a.material AS material,
       a.line AS line,
       a.tier AS tier,
       a.season AS season,
       a.price AS price,
       a.image_url AS image_url,
       head([(a)-[inv:STOCKED_IN]->() | inv.available_stock]) AS available_stock,
       reduce(s = 0, inv IN [(a)-[i:STOCKED_IN]->() | i] | s + coalesce(inv.available_stock, 0)) AS total_stock,
       head([(a)-[inv:STOCKED_IN]->() | inv.selling_price]) AS selling_price,
       head([(a)-[inv:STOCKED_IN]->() | inv.mrp]) AS mrp,
       size([(a)-[:STOCKED_IN]->() | 1]) > 0 AND coalesce(head([(a)-[inv:STOCKED_IN]->() | inv.available_stock]), 1) > 0 AS in_stock,
       '{label}' AS matched_item
LIMIT {limit_per_item}""".strip()
    
    return query, params


def build_hierarchical_cypher_query(extraction_result: dict, limit: int = 20) -> Tuple[str, Dict[str, Any]]:
    """
    Build single-query or multi-item UNION Cypher query from extraction result.
    """
    items = extraction_result.get("items", [])
    if not items and "grounded_filters" in extraction_result:
        items = [extraction_result]
        
    if not items:
        cypher = """
        MATCH (a:Article)
        RETURN a.id AS id, a.name AS name, a.description AS description,
               a.category AS category, a.subcategory AS subcategory,
               coalesce(a.type, 'NA') AS type,
               a.gender AS gender, a.color AS color, coalesce(a.color_en, a.color) AS color_en,
               a.material AS material,
               a.line AS line, a.tier AS tier, a.season AS season,
               a.price AS price, a.image_url AS image_url,
               head([(a)-[inv:STOCKED_IN]->() | inv.available_stock]) AS available_stock,
               reduce(s = 0, inv IN [(a)-[i:STOCKED_IN]->() | i] | s + coalesce(inv.available_stock, 0)) AS total_stock,
               head([(a)-[inv:STOCKED_IN]->() | inv.selling_price]) AS selling_price,
               head([(a)-[inv:STOCKED_IN]->() | inv.mrp]) AS mrp,
               size([(a)-[:STOCKED_IN]->() | 1]) > 0 AND coalesce(head([(a)-[inv:STOCKED_IN]->() | inv.available_stock]), 1) > 0 AS in_stock,
               'all' AS matched_item
        LIMIT $limit_val
        """.strip()
        return cypher, {"limit_val": limit}
        
    limit_per_item = max(5, limit // len(items)) if len(items) > 1 else limit
    all_queries = []
    all_params: Dict[str, Any] = {}
    
    for idx, item in enumerate(items):
        q, p = compile_single_item_cypher(item, idx, limit_per_item)
        all_queries.append(q)
        all_params.update(p)
        
    final_cypher = "\n\nUNION\n\n".join(all_queries)
    logger.info(f"[CYPHER] Compiled {len(items)} item queries with UNION (Total params: {len(all_params)})")
    return final_cypher, all_params
