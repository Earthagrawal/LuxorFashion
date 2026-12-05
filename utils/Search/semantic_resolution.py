import logging
import time

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

NEO4J_LABEL_MAP = {
    'article': 'Article',
    'product': 'Article',
    'color': 'Color',
    'season': 'Season',
    'size': 'Size',
    'store': 'Store',
    'region': 'Region',
    'city': 'City',
    'segment': 'Segment',
    'line': 'Line',
    'tier': 'Tier',
    'pricetier': 'PriceTier',
    'price_tier': 'PriceTier',
    'style': 'Style',
    'occasion': 'Occasion',
    'material': 'Material',
    'fabricfeel': 'FabricFeel',
    'fabric_feel': 'FabricFeel',
}

def resolve_entity_semantically(
    label_type: str,
    extracted_term: str,
    embedding_model,
    driver,
    threshold: float = 0.90
) -> tuple[str, str]:
    """
    Resolve an extracted entity term to the closest matching node in Neo4j
    using vector similarity search.
    """
    logger.warning(f"[DEBUG-SEMANTIC] Input: label_type='{label_type}', term='{extracted_term}', threshold={threshold}")
    neo4j_label = NEO4J_LABEL_MAP.get(label_type.lower())
    if not neo4j_label:
        logger.warning(f"[DEBUG-SEMANTIC] Label '{label_type}' NOT FOUND in NEO4J_LABEL_MAP -> returning as-is")
        return extracted_term, label_type

    index_name = f"{neo4j_label.lower()}_vector_index"
    logger.warning(f"[DEBUG-SEMANTIC] Mapped '{label_type}' -> '{neo4j_label}', using index '{index_name}'")

    try:
        _t0 = time.time()

        query_embedding = embedding_model.embed_query(extracted_term)

        query = f"""
        CALL db.index.vector.queryNodes('{index_name}', 10, $query_embedding)
        YIELD node, score
        WHERE score >= $threshold
        RETURN
            COALESCE(node.name, node.id) AS matched_term,
            score
        ORDER BY score DESC
        LIMIT 1
        """


        with driver.session() as session:
            result = session.run(
                query,
                query_embedding=query_embedding,
                threshold=threshold
            )
            record = result.single()

        logger.warning(
            f"[PERF] neo4j_vector_search '{extracted_term}' ({index_name}): "
            f"{time.time() - _t0:.3f}s"
        )

        if record:
            matched = record["matched_term"]

            logger.warning(
                f"[DEBUG-SEMANTIC] MATCH FOUND: "
                f"'{extracted_term}' -> '{matched}' "
                f"(Score: {record['score']:.3f})"
            )

            return matched, neo4j_label

        else:
            logger.warning(
                f"[DEBUG-SEMANTIC] NO MATCH above threshold "
                f"{threshold} for '{extracted_term}' in index '{index_name}'"
            )

    except Exception as e:
        logger.warning(f"[SEMANTIC] Vector Search Error: {e} -> falling back")  

    logger.warning(f"[DEBUG-SEMANTIC] Returning unresolved: name='{extracted_term}', type='{neo4j_label}'")
    return extracted_term, neo4j_label