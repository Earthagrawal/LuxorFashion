from Connectors.database_client import get_db_connection

def create_order(user_id: str, session_id: str, mandate_id: str, total_amount: float, status: str = "PENDING", razorpay_payment_id: str = None, razorpay_order_id: str = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # First, get Cart_ID from Cart_Inventory
    cursor.execute("SELECT ID FROM Cart_Inventory WHERE User_ID = ? AND Session_ID = ?", (user_id, session_id))
    row = cursor.fetchone()
    cart_id = row[0] if row else None
    
    cursor.execute("""
        INSERT INTO Orders_Payments (User_ID, Cart_ID, Mandate_ID, Razorpay_Payment_ID, Razorpay_Order_ID, Billing_Mode, Total_Amount, Status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (user_id, cart_id, mandate_id, razorpay_payment_id, razorpay_order_id, "PREPAID", total_amount, status))
    
    conn.commit()
    conn.close()

def create_schedule(mandate_id: str, sku_id: str, trigger_condition: str, target_price: float, expires_in: int = 7):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO Schedules (Mandate_ID, SKU_ID, Trigger_Condition, Target_Price, Status, Expires_IN)
        VALUES (?, ?, ?, ?, 'ACTIVE', ?)
    """, (mandate_id, sku_id, trigger_condition, target_price, expires_in))
    
    conn.commit()
    conn.close()
