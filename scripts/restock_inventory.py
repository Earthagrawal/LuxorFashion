import os
import sys
import logging
from dotenv import load_dotenv

# Ensure we can import from utils
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from Connectors.neo4j_client import get_driver

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("restock_inventory")

def restock_all_skus(default_stock: int = 50):
    """
    Resets the 'stock' property of all SKU nodes in the Neo4j database
    to a default value to allow for repeatable demos.
    """
    load_dotenv()
    
    try:
        driver = get_driver()
        with driver.session() as session:
            result = session.run("""
                MATCH (s:SKU)
                SET s.stock = $default_stock
                RETURN count(s) as updated_count
            """, default_stock=default_stock)
            
            record = result.single()
            if record:
                count = record["updated_count"]
                logger.info(f"Successfully restocked {count} SKUs to {default_stock} units.")
            else:
                logger.warning("No SKUs found to restock.")
                
    except Exception as e:
        logger.error(f"Failed to restock inventory: {e}", exc_info=True)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Restock Neo4j SKU inventory.")
    parser.add_argument("--stock", type=int, default=50, help="The default stock quantity to set for all SKUs.")
    args = parser.parse_args()
    
    restock_all_skus(default_stock=args.stock)
