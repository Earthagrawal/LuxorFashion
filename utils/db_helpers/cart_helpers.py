from Connectors.database_client import get_db_connection
from Models.mandate_models import CartMandate

def sync_cart(user_id: str, session_id: str, cart_mandate: CartMandate, status: str = "active"):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Upsert Cart_Inventory
    cursor.execute("""
        SELECT ID FROM Cart_Inventory WHERE User_ID = ? AND Session_ID = ?
    """, (user_id, session_id))
    
    row = cursor.fetchone()
    if row:
        cart_id = row[0]
        cursor.execute("""
            UPDATE Cart_Inventory SET Status = ? WHERE ID = ?
        """, (status, cart_id))
    else:
        cursor.execute("""
            INSERT INTO Cart_Inventory (User_ID, Session_ID, Status)
            VALUES (?, ?, ?)
        """, (user_id, session_id, status))
        cart_id = cursor.lastrowid
        
    # 2. Clear old items and insert new ones
    cursor.execute("DELETE FROM Cart_Items WHERE Cart_ID = ?", (cart_id,))
    
    for sku in cart_mandate.sku_list:
        qty = getattr(sku, "selected_qty", getattr(sku, "quantity", 1))
        cursor.execute("""
            INSERT INTO Cart_Items (Cart_ID, SKU_ID, Qty)
            VALUES (?, ?, ?)
        """, (cart_id, sku.sku_id, qty))
        
    conn.commit()
    conn.close()
