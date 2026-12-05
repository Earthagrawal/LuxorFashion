"""
simulate_price_drop.py — Neo4j Price Drop Simulator + Webhook Trigger
══════════════════════════════════════════════════════════════════════
Interactive CLI to:
  1. Connect to Neo4j and list products with current SKU prices.
  2. Let the user pick a product and set a new (lower) price.
  3. Mutate the SKU price in Neo4j.
  4. POST the change to the MPP webhook to trigger any conditional orders.

Usage:
    python simulate_price_drop.py
"""

import json
import os
import requests
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

# ── Neo4j connection ──
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

# ── MPP Webhook ──
MPP_PORT = os.getenv("MPP_PORT", "8003")
WEBHOOK_URL = f"https://easypharmacyac2-erf4eacdedh2bth2.eastus-01.azurewebsites.net/webhook/catalog_update"


def get_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))


def list_products(driver):
    """Fetch all products with their SKU prices AND product-level ID.
    
    Returns both:
      - sku_id: Neo4j SKU node ID (e.g., "SKU-VIC-011") — used for Neo4j updates
      - product_id: Product node ID (e.g., "P011") — used in mandate matching
    """
    query = """
        MATCH (p:Product)-[:AVAILABLE_AS]->(sku:SKU)
        RETURN p.name AS product_name,
               p.id AS product_id,
               sku.id AS sku_id,
               sku.name AS sku_name,
               sku.price AS price,
               sku.stock AS stock
        ORDER BY p.name, sku.price
    """
    with driver.session() as session:
        results = session.run(query)
        return [dict(r) for r in results]


def update_sku_price(driver, sku_id: str, new_price: float):
    """Update a specific SKU's price in Neo4j."""
    query = """
        MATCH (sku:SKU {id: $sku_id})
        SET sku.price = $new_price
        RETURN sku.id AS sku_id, sku.name AS name, sku.price AS price
    """
    with driver.session() as session:
        result = session.run(query, sku_id=sku_id, new_price=new_price)
        record = result.single()
        if record:
            return dict(record)
        return None


def trigger_webhook(product_id: str, sku_id: str, new_price: float):
    """POST the price update to the MPP webhook.
    
    Sends the product_id (P011) as `sku_id` in the payload because
    that's the ID format stored in payment mandates. Also sends the
    Neo4j sku_id for reference.
    """
    payload = {
        "sku_id": product_id,       # This is what mandates store (e.g., "P011")
        "neo4j_sku_id": sku_id,     # For audit/debug (e.g., "SKU-VIC-011")
        "new_price": new_price,
        "status": "in_stock",
    }
    try:
        resp = requests.post(WEBHOOK_URL, json=payload, timeout=15)
        return resp.json()
    except requests.exceptions.ConnectionError:
        return {"error": f"Could not connect to MPP webhook at {WEBHOOK_URL}. Is the server running?"}
    except Exception as e:
        return {"error": str(e)}


def main():
    print("\n" + "=" * 60)
    print("  📉 Neo4j Price Drop Simulator")
    print("=" * 60)

    driver = get_driver()

    # 1. List all products
    print("\n🔍 Fetching products from Neo4j...")
    skus = list_products(driver)

    if not skus:
        print("❌ No products found in the database.")
        driver.close()
        return

    # Group by product
    products = {}
    for s in skus:
        name = s["product_name"]
        if name not in products:
            products[name] = []
        products[name].append(s)

    print(f"\n📦 Found {len(products)} products:\n")
    product_list = list(products.keys())
    for i, name in enumerate(product_list, 1):
        first_sku = products[name][0]
        prices = [s["price"] for s in products[name]]
        price_range = f"£{min(prices)}" if min(prices) == max(prices) else f"£{min(prices)} - £{max(prices)}"
        pid = first_sku.get("product_id", "?")
        print(f"  [{i}] {name} (ID: {pid}, {price_range}, {len(products[name])} SKU(s))")

    # 2. User selects a product
    while True:
        try:
            choice = int(input("\n🎯 Select product number: ")) - 1
            if 0 <= choice < len(product_list):
                break
            print("  ❌ Invalid choice. Try again.")
        except (ValueError, EOFError):
            print("  ❌ Enter a valid number.")

    selected_name = product_list[choice]
    selected_skus = products[selected_name]

    print(f"\n📋 SKUs for '{selected_name}':")
    for i, s in enumerate(selected_skus, 1):
        stock_str = f", stock={s['stock']}" if s.get("stock") is not None else ""
        pid = s.get("product_id", "?")
        print(f"  [{i}] {s['sku_id']} (Product: {pid}) — {s['sku_name']} — £{s['price']}{stock_str}")

    # Select SKU
    if len(selected_skus) == 1:
        sku_choice = 0
    else:
        while True:
            try:
                sku_choice = int(input("\n🎯 Select SKU number: ")) - 1
                if 0 <= sku_choice < len(selected_skus):
                    break
                print("  ❌ Invalid choice.")
            except (ValueError, EOFError):
                print("  ❌ Enter a valid number.")

    target_sku = selected_skus[sku_choice]
    current_price = target_sku["price"]
    product_id = target_sku.get("product_id", target_sku["sku_id"])

    # 3. Get new price
    print(f"\n💰 Current price of '{target_sku['sku_name']}': £{current_price}")
    print(f"   Product ID (mandate key): {product_id}")
    print(f"   Neo4j SKU ID: {target_sku['sku_id']}")
    while True:
        try:
            new_price = float(input("💸 Enter new price: £"))
            if new_price >= 0:
                break
            print("  ❌ Price must be non-negative.")
        except (ValueError, EOFError):
            print("  ❌ Enter a valid number.")

    # 4. Apply the change in Neo4j
    print(f"\n⏳ Updating price in Neo4j: £{current_price} → £{new_price}...")
    result = update_sku_price(driver, target_sku["sku_id"], new_price)

    if result:
        print(f"  ✅ Neo4j updated: {result['sku_id']} → £{result['price']}")
    else:
        print(f"  ❌ Failed to update SKU in Neo4j!")
        driver.close()
        return

    # 5. Trigger the webhook (using product_id, NOT sku_id)
    print(f"\n🔔 Triggering MPP webhook at {WEBHOOK_URL}...")
    print(f"   Sending product_id={product_id} (not Neo4j sku_id={target_sku['sku_id']})")
    webhook_result = trigger_webhook(product_id, target_sku["sku_id"], new_price)
    print(f"  📨 Webhook response: {json.dumps(webhook_result)}")

    driver.close()
    print("\n✅ Done!\n")


if __name__ == "__main__":
    main()
