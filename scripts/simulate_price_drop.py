"""
simulate_price_drop.py — Neo4j Price Drop Simulator + Webhook Trigger
══════════════════════════════════════════════════════════════════════
  1. List Articles with their current selling price (from STOCKED_IN edges).
  2. Pick an Article and set a new (lower) selling price.
  3. Update every STOCKED_IN.selling_price for that Article in Neo4j.
  4. POST the change to the MPP webhook so any conditional (price-drop)
     orders whose target is met are charged automatically.

Usage (from project root):
    .venv/Scripts/python scripts/simulate_price_drop.py                         # interactive
    .venv/Scripts/python scripts/simulate_price_drop.py --sku LXR-SH-002 --price 499

The webhook goes to the local Payment Processor by default
(http://localhost:$MPP_PORT/webhook/catalog_update). Set MPP_WEBHOOK_URL in
.env to target a deployed / ngrok URL instead.
"""

import os
import sys
import json
import argparse

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

from Connectors.neo4j_client import get_driver  # noqa: E402

MPP_PORT = os.getenv("MPP_PORT", "8003")
WEBHOOK_URL = os.getenv("MPP_WEBHOOK_URL") or f"http://localhost:{MPP_PORT}/webhook/catalog_update"


def list_articles(driver):
    query = """
        MATCH (a:Article)
        OPTIONAL MATCH (a)-[inv:STOCKED_IN]->(:Store)
        WITH a, max(inv.selling_price) AS selling_price, max(inv.mrp) AS mrp,
             sum(coalesce(inv.available_stock, 0)) AS stock
        RETURN a.id AS id, a.name AS name,
               coalesce(selling_price, a.price) AS price,
               coalesce(mrp, a.price) AS mrp, stock
        ORDER BY a.id
    """
    with driver.session() as session:
        return [dict(r) for r in session.run(query)]


def update_article_price(driver, article_id: str, new_price: float):
    query = """
        MATCH (a:Article {id: $id})
        OPTIONAL MATCH (a)-[inv:STOCKED_IN]->(:Store)
        SET inv.selling_price = $new_price
        WITH a, count(inv) AS edges
        RETURN a.id AS id, a.name AS name, edges
    """
    with driver.session() as session:
        record = session.run(query, id=article_id, new_price=new_price).single()
        return dict(record) if record else None


def trigger_webhook(article_id: str, new_price: float):
    # The cart/payment mandates store the Article id as `sku_id`.
    payload = {"sku_id": article_id, "new_price": new_price, "status": "in_stock"}
    try:
        resp = httpx.post(WEBHOOK_URL, json=payload, timeout=30)
        try:
            return resp.json()
        except ValueError:
            return {"status_code": resp.status_code, "body": resp.text[:300]}
    except httpx.ConnectError:
        return {"error": f"Could not connect to {WEBHOOK_URL}. Is the Payment Processor running?"}
    except Exception as e:
        return {"error": str(e)}


def _prompt_float(msg):
    while True:
        try:
            v = float(input(msg))
            if v >= 0:
                return v
            print("  Price must be non-negative.")
        except (ValueError, EOFError):
            print("  Enter a valid number.")


def main():
    parser = argparse.ArgumentParser(description="Drop an Article's price and fire the MPP webhook.")
    parser.add_argument("--sku", help="Article id, e.g. LXR-SH-002")
    parser.add_argument("--price", type=float, help="New selling price")
    args = parser.parse_args()

    driver = get_driver()
    articles = list_articles(driver)
    if not articles:
        print("No Article nodes found. Run scripts/seed_demo_catalog.py first.")
        return
    by_id = {a["id"]: a for a in articles}

    print("\n" + "=" * 60 + "\n  Price Drop Simulator\n" + "=" * 60)
    if args.sku:
        if args.sku not in by_id:
            print(f"Unknown Article id '{args.sku}'.")
            return
        target = by_id[args.sku]
    else:
        print(f"\n{len(articles)} articles:\n")
        for i, a in enumerate(articles, 1):
            print(f"  [{i:>2}] {a['id']:<11} {a['name']:<34} £{a['price']:>8.2f}  (mrp £{a['mrp']:.2f}, stock {a['stock']})")
        while True:
            try:
                idx = int(input("\nSelect article number: ")) - 1
                if 0 <= idx < len(articles):
                    break
            except (ValueError, EOFError):
                pass
            print("  Invalid choice.")
        target = articles[idx]

    print(f"\n{target['name']} ({target['id']}) — current price £{target['price']:.2f}")
    new_price = args.price if args.price is not None else _prompt_float("New price: £")

    result = update_article_price(driver, target["id"], new_price)
    driver.close()
    if not result:
        print("Failed to update the Article in Neo4j.")
        return
    print(f"Neo4j updated: {result['id']} -> £{new_price:.2f} on {result['edges']} store edge(s)")

    print(f"\nPOST {WEBHOOK_URL}")
    print(f"Webhook response: {json.dumps(trigger_webhook(target['id'], new_price), indent=2)}")


if __name__ == "__main__":
    main()
