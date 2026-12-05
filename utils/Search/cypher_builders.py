import logging
from typing import List, Optional
from utils.Search.constants import GRAPH_SCHEMA
from Models.models import DiscoveryRequest

logger = logging.getLogger(__name__)


# =====================================================================
# HELPERS — Schema Lookup
# =====================================================================

def get_relation(source: str, dest: str) -> Optional[str]:
    """Look up the relationship type between two node labels in the GRAPH_SCHEMA.
    
    Returns the relationship type string, or None if no edge exists.
    """
    try:
        for edge in GRAPH_SCHEMA:
            if edge["source"] == source and edge["destination"] == dest:
                return edge["rel"]
        return None
    except Exception as e:
        logger.error(f"[CYPHER] Error getting relation between {source} and {dest}: {e}")
        raise RuntimeError(f"Schema lookup failed for {source}->{dest}: {e}") from e


# =====================================================================
# UNIFIED ARTICLE CYPHER BUILDER
# =====================================================================
# Design Principles (FNL Best Practices):
#   1. NEVER start from Article — anchor on the most selective filter entity.
#   2. Use EXISTS {} subqueries for additional filters (avoids Cartesian products).
#   3. Use exact match {id: $param} — no expensive CONTAINS.
#   4. OR logic within the same entity type, AND logic across types.
#   5. Single query returns Article + inventory data from STOCKED_IN edge.
#   6. NOT EXISTS {} for negative intent filters.
# =====================================================================

def build_article_cypher(request: DiscoveryRequest) -> tuple[str, dict]:
    """Build an optimized Cypher query to retrieve Articles with all filters.

    Strategy:
      - Group filter entities by (node_type, negative_intent).
      - Pick the first positive filter group as the MATCH anchor.
      - Remaining positive filters become EXISTS {} subqueries in WHERE.
      - Negative filters become NOT EXISTS {} subqueries in WHERE.
      - Self-filters (Article filtering on Article) use direct property match.
      - Returns Article properties + inventory data via OPTIONAL MATCH on STOCKED_IN.

    Example output for "Red Nike jacket":
        MATCH (anchor_brand:Brand {id: $pos_brand_0})<-[:HAS_BRAND]-(a:Article)
        WHERE EXISTS { MATCH (a)-[:HAS_COLOR]->(:Color {id: $pos_color_0}) }
          AND EXISTS { MATCH (a)-[:HAS_CLASS]->(:Class {id: $pos_class_0}) }
        OPTIONAL MATCH (a)-[inv:STOCKED_IN]->(s:Store)
        WHERE inv.available_stock > 0
        RETURN DISTINCT a, inv.selling_price AS selling_price, inv.mrp AS mrp,
               inv.available_stock AS available_stock, s.id AS store_name
        LIMIT $limit_val
    """
    try:
        params = {}
        
        # ── Group entities by (node_type, negative_intent) ──
        grouped = {}
        self_filters = []       # Article-on-Article filters (positive)
        self_neg_filters = []   # Article-on-Article filters (negative)

        for entity in request.entities:
            if entity.role == "target":
                continue
            if entity.node_type == "Article":
                if entity.negative_intent:
                    self_neg_filters.append(entity)
                else:
                    self_filters.append(entity)
                continue
            key = (entity.node_type, entity.negative_intent)
            grouped.setdefault(key, []).append(entity)

        # Separate positive and negative groups
        positive_groups = {k: v for k, v in grouped.items() if not k[1]}
        negative_groups = {k: v for k, v in grouped.items() if k[1]}

        # ── Decide: pick the first positive group as the MATCH anchor ──
        anchor_group_key = None
        anchor_entities = []
        remaining_positive = {}

        if positive_groups:
            anchor_group_key = next(iter(positive_groups))
            anchor_entities = positive_groups[anchor_group_key]
            remaining_positive = {k: v for k, v in positive_groups.items() if k != anchor_group_key}

        # ── Build the MATCH clause ──
        parts = []

        if anchor_entities:
            anchor_type = anchor_group_key[0]
            rel = get_relation("Article", anchor_type)
            
            if not rel:
                # Fallback: if no relation found, start from Article
                parts.append("MATCH (a:Article)")
                # Put anchor entities back into remaining_positive
                remaining_positive[anchor_group_key] = anchor_entities
            elif len(anchor_entities) == 1:
                # Single anchor entity — inline property match
                param_key = f"pos_{anchor_type}_0".lower()
                params[param_key] = anchor_entities[0].name
                parts.append(
                    f"MATCH (anchor_{anchor_type.lower()}:{anchor_type} {{id: ${param_key}}})"
                    f"<-[:{rel}]-(a:Article)"
                )
            else:
                # Multiple entities of the same type — OR with IN clause
                param_key = f"pos_{anchor_type}_list".lower()
                params[param_key] = [e.name for e in anchor_entities]
                parts.append(
                    f"MATCH (anchor_{anchor_type.lower()}:{anchor_type})"
                    f"<-[:{rel}]-(a:Article)"
                )
                parts.append(f"WHERE anchor_{anchor_type.lower()}.id IN ${param_key}")
        else:
            # No filters at all — match all articles
            parts.append("MATCH (a:Article)")

        # ── Build WHERE clause with EXISTS {} subqueries ──
        where_clauses = []

        # Self-filters (Article name matching)
        if self_filters:
            conditions = []
            for idx, entity in enumerate(self_filters):
                param_key = f"self_article_{idx}"
                params[param_key] = entity.name
                conditions.append(f"a.id = ${param_key}")
            where_clauses.append("(" + " OR ".join(conditions) + ")" if len(conditions) > 1 else conditions[0])

        # Self negative filters
        if self_neg_filters:
            conditions = []
            for idx, entity in enumerate(self_neg_filters):
                param_key = f"self_neg_article_{idx}"
                params[param_key] = entity.name
                conditions.append(f"a.id <> ${param_key}")
            where_clauses.extend(conditions)

        # Remaining positive groups → EXISTS {}
        for (n_type, _), entities in remaining_positive.items():
            rel = get_relation("Article", n_type)
            if not rel:
                continue

            if len(entities) == 1:
                param_key = f"pos_{n_type}_0".lower()
                params[param_key] = entities[0].name
                where_clauses.append(
                    f"EXISTS {{ MATCH (a)-[:{rel}]->(:{n_type} {{id: ${param_key}}}) }}"
                )
            else:
                # Multiple entities of the same type — OR logic inside EXISTS
                param_key = f"pos_{n_type}_list".lower()
                params[param_key] = [e.name for e in entities]
                where_clauses.append(
                    f"EXISTS {{ MATCH (a)-[:{rel}]->(n:{n_type}) WHERE n.id IN ${param_key} }}"
                )

        # Negative groups → NOT EXISTS {}
        for (n_type, _), entities in negative_groups.items():
            rel = get_relation("Article", n_type)
            if not rel:
                continue

            if len(entities) == 1:
                param_key = f"neg_{n_type}_0".lower()
                params[param_key] = entities[0].name
                where_clauses.append(
                    f"NOT EXISTS {{ MATCH (a)-[:{rel}]->(:{n_type} {{id: ${param_key}}}) }}"
                )
            else:
                param_key = f"neg_{n_type}_list".lower()
                params[param_key] = [e.name for e in entities]
                where_clauses.append(
                    f"NOT EXISTS {{ MATCH (a)-[:{rel}]->(n:{n_type}) WHERE n.id IN ${param_key} }}"
                )

        # ── Assemble WHERE ──
        # Check if we already have a WHERE from the anchor (multi-entity IN clause)
        has_anchor_where = any("WHERE" in p for p in parts)
        if where_clauses:
            joiner = "  AND " if has_anchor_where else "WHERE "
            if has_anchor_where:
                parts.append("  AND " + "\n  AND ".join(where_clauses))
            else:
                parts.append("WHERE " + "\n  AND ".join(where_clauses))

        # ── Style Enrichment via Pattern Comprehension ──
        parts.append(
            "RETURN DISTINCT a,\n"
            "  [(a)-[:HAS_SEGMENT]->(s:Segment) | s.name] AS segment,\n"
            "  [(a)-[:HAS_COLOR]->(co:Color) | co.name] AS color,\n"
            "  [(style:Style)-[:HAS_MATERIAL]->(m:Material) WHERE (a)-[:HAS_STYLE]->(style) | m.name] AS materials,\n"
            "  head([(a)-[inv:STOCKED_IN]->() | inv.selling_price]) AS selling_price,\n"
            "  head([(a)-[inv:STOCKED_IN]->() | inv.mrp]) AS mrp,\n"
            "  size([(a)-[:STOCKED_IN]->() | 1]) > 0 AS in_stock"
        )
        parts.append("LIMIT $limit_val")
        params["limit_val"] = request.limit

        cypher = "\n".join(parts)
        logger.info(f"[CYPHER] Built Article query with {len(params)-1} filter params")
        return cypher, params

    except Exception as e:
        logger.error(f"[CYPHER] Article builder failed: {e}", exc_info=True)
        raise RuntimeError(f"Failed to build Article cypher: {e}") from e


# =====================================================================
# BUILDER MAP (for dynamic routing) — FNL only needs Article
# =====================================================================
CYPHER_BUILDER_MAP = {
    "Article": build_article_cypher,
}


# =====================================================================
# ARTICLE DETAILS — single product deep-dive
# =====================================================================

def build_article_details_cypher(article_name: str) -> tuple[str, dict]:
    """
    Build a Cypher query that retrieves the Article node by name or id directly
    using its node properties without cluster relationship traversals.
    """
    try:
        cypher = """
MATCH (a:Article)
WHERE toLower(a.name) = toLower($article_name) OR toLower(a.id) = toLower($article_name)
RETURN a
LIMIT 1
"""
        params = {"article_name": article_name}
        logger.info(f"[CYPHER] Built article details query for: '{article_name}'")
        return cypher.strip(), params
    except Exception as e:
        logger.error(f"[CYPHER] Article details builder failed: {e}", exc_info=True)
        raise RuntimeError(f"Failed to build article details cypher: {e}") from e
