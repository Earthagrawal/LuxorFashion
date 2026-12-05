import os
import logging
import time
from Models.models import ExtractedEntity
from Connectors.neo4j_client import get_driver
from Connectors.llm_client import get_llm, get_embedding_model
from utils.Search.entity_extraction import extract_entities_from_query

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def run_search(query: str, target_type: str, cypher_builder_func, limit: int = 20) -> dict:
    """
    End-to-end search pipeline for the Fashion Retail Knowledge Graph.

    Flow:
      1. Extract entities from the natural language query via LLM + semantic resolution.
      2. Build an optimized Cypher query using the unified Article builder.
      3. Execute the query against Neo4j.
      4. Return enriched Article results (inventory data included inline).

    Args:
        query: The raw natural language query from the user.
        target_type: The Neo4j node label to search for (always "Article" in FNL).
        cypher_builder_func: The builder function to generate the Cypher query.
        limit: Maximum number of results to return.
    """
    try:
        _t_total = time.time()
        logger.warning(f"[SEARCH] Processing '{target_type}' search for query: '{query}'")

        # Lazy singletons — zero cost if already initialized
        driver = get_driver()
        llm = get_llm()
        embedding_model = get_embedding_model()

        # Step 1: Extract entities using our custom LLM + prompt
        _t0 = time.time()
        extracted = extract_entities_from_query(query, llm, embedding_model, driver)
        extracted.limit = limit
        logger.warning(f"[PERF] step1_entity_extraction: {time.time() - _t0:.3f}s")

        # Step 2: Ensure the correct target type
        has_target = False
        for entity in extracted.entities:
            if entity.role == "target":
                entity.node_type = target_type
                has_target = True
                break
        if not has_target:
            extracted.entities.append(
                ExtractedEntity(node_type=target_type, role="target")
            )

        # Step 3: Build Cypher query (unified builder — no multi-hop detection needed)
        _t0 = time.time()
        cypher_query, params = cypher_builder_func(extracted)
        logger.warning(f"[PERF] step3_cypher_build: {time.time() - _t0:.4f}s")

        # Step 4: Execute against Neo4j — results include inventory data inline
        _t0 = time.time()
        results = []
        with driver.session() as session:
            db_res = session.run(cypher_query, params)
            for record in db_res:
                node = record["a"]
                node_props = dict(node)
                node_props.pop("embedding", None)
                node_props.pop("embeddings", None)

                node_id = node.get("id", str(node.element_id))
                res_dict = {
                    "id": node_id,
                    "name": node.get("name", f"Unknown {target_type}"),
                    "type": target_type,
                    **node_props
                }
                
                selling_price = record.get("selling_price")
                mrp = record.get("mrp")
                in_stock = record.get("in_stock")
                
                if selling_price is not None:
                    res_dict["price"] = selling_price
                    res_dict["final_price"] = selling_price
                if mrp is not None:
                    res_dict["mrp"] = mrp
                if in_stock is not None:
                    res_dict["in_stock"] = in_stock

                segments = record.get("segment", [])
                colors = record.get("color", [])
                materials = record.get("materials", [])
                
                if segments and segments[0]:
                    res_dict["segment"] = segments[0]
                if colors and colors[0]:
                    res_dict["color"] = colors[0]

                tags_set = set()
                for s in segments:
                    if s: tags_set.add(s)
                for c in colors:
                    if c: tags_set.add(c)
                for m in materials: 
                    if m: tags_set.add(m)
                
                if tags_set:
                    res_dict["tags"] = list(tags_set)

                results.append(res_dict)

        logger.warning(f"[PERF] step4_neo4j_query: {time.time() - _t0:.3f}s  ({len(results)} rows)")

        logger.warning(f"[PERF] run_search TOTAL: {time.time() - _t_total:.3f}s  → {len(results)} {target_type} results")
        return {
            "target": target_type,
            "cypher_query": cypher_query,
            "parameters": params,
            "results": results
        }
    except RuntimeError as e:
        logger.error(f"[SEARCH] Cypher build error in {target_type}: {e}")
        raise
    except ValueError as e:
        logger.error(f"[SEARCH] Entity extraction error in {target_type}: {e}")
        raise
    except Exception as e:
        logger.error(f"[SEARCH] Error in {target_type} search: {e}", exc_info=True)
        raise RuntimeError(f"[{target_type}] Search failed: {e}") from e


def _filter_null_entries(items: list[dict]) -> list[dict]:
    """Remove entries where all values are None (from OPTIONAL MATCH)."""
    return [item for item in items if any(v is not None for v in item.values())]


def run_product_details(article_name: str) -> dict:
    """
    Fetch comprehensive details for a single Article directly from Article node properties in Neo4j.

    Args:
        article_name: The exact article name / ID to look up.

    Returns:
        dict with article node properties mapped for the product modal UI.
    """
    from utils.Search.cypher_builders import build_article_details_cypher

    try:
        _t_total = time.time()
        logger.info(f"[DETAILS] Fetching article node properties for: '{article_name}'")
        driver = get_driver()

        _t0 = time.time()
        cypher, params = build_article_details_cypher(article_name)
        logger.warning(f"[PERF] details_cypher_build: {time.time() - _t0:.4f}s")

        _t0 = time.time()
        with driver.session() as session:
            result = session.run(cypher, params)
            record = result.single()
        logger.warning(f"[PERF] details_neo4j_query: {time.time() - _t0:.3f}s")

        if not record:
            logger.warning(f"[DETAILS] No article found for: '{article_name}'")
            return {"error": f"Article '{article_name}' not found in the graph."}

        # Extract article node properties directly
        article_node = record["a"]
        article_props = dict(article_node)
        article_props.pop("embedding", None)
        article_props.pop("embeddings", None)

        name = article_props.get("name", article_props.get("id", "Unknown Product"))
        category = article_props.get("category", "")
        subcategory = article_props.get("subcategory", "")
        full_category = f"{category} - {subcategory}" if (category and subcategory) else (category or subcategory or "Fashion Article")

        # Color
        color_val = article_props.get("color") or article_props.get("color_en")
        colors = [{"name": color_val}] if color_val else []

        # Size
        size_val = article_props.get("size")
        sizes = [{"name": size_val}] if size_val else []

        # Attributes extracted directly from Article node properties
        attributes = {}
        if subcategory:
            attributes["Subcategory"] = [{"name": subcategory}]
        if article_props.get("material"):
            attributes["Material"] = [{"name": article_props["material"]}]
        if article_props.get("gender"):
            attributes["Gender"] = [{"name": article_props["gender"]}]
        if article_props.get("line"):
            attributes["Line"] = [{"name": article_props["line"]}]
        if article_props.get("tier"):
            attributes["Tier"] = [{"name": article_props["tier"]}]
        if article_props.get("season"):
            attributes["Season"] = [{"name": article_props["season"]}]
        if article_props.get("occasion"):
            attributes["Occasion"] = [{"name": article_props["occasion"]}]
        if article_props.get("type") and article_props.get("type") != "NA":
            attributes["Type"] = [{"name": article_props["type"]}]

        details = {
            "product": {
                "id": article_props.get("id"),
                "name": name,
                "category": full_category,
                "price": article_props.get("price", 0.0),
                "currency": article_props.get("currency", "GBP"),
                "image_url": article_props.get("image_url", ""),
            },
            "colors": colors,
            "sizes": sizes,
            "attributes": attributes,
            "raw_properties": article_props,
            "actions": ["add_to_cart", "schedule_purchase"]
        }

        logger.warning(f"[PERF] run_product_details TOTAL: {time.time() - _t_total:.3f}s")
        return details

    except Exception as e:
        logger.error(f"[DETAILS] Failed to fetch article details: {e}", exc_info=True)
        return {"error": f"Failed to fetch details for '{article_name}': {str(e)}"}


def enrich_sku_list(sku_list: list[dict]) -> list[dict]:
    """
    Post-enrich a list of SKU dicts.
    """
    for s in sku_list:
        if "in_stock" not in s or s["in_stock"] is None:
            s["in_stock"] = False
        if "qty" in s:
            del s["qty"]  # Remove exact qty if present
        if "price" not in s or s["price"] is None:
            if "final_price" in s and s["final_price"]:
                s["price"] = s["final_price"]
            else:
                s["price"] = 1999.0
    return sku_list
