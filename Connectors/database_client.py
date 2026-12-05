import sqlite3
import os
import logging

logger = logging.getLogger(__name__)

# Path is now relative to Connectors/database_client.py, pointing to databases/app.db in the root
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "databases", "app.db")

def get_db_connection():
    # databases/ is gitignored, so it may not exist on a fresh clone
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH)

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS Users (
        Entry_ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Client TEXT,
        User_ID TEXT,
        Username TEXT,
        Email TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS User_Session (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        User_ID TEXT,
        Session_init TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        Session_ID TEXT,
        Session_Name TEXT
    );

    CREATE TABLE IF NOT EXISTS Cart_Inventory (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        User_ID TEXT,
        Session_ID TEXT,
        Status TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS Cart_Items (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Cart_ID INTEGER,
        SKU_ID TEXT,
        Qty INTEGER,
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS Mandates (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        User_ID TEXT,
        Session_ID TEXT,
        Mandate_Type TEXT,
        Raw_Mandate_Payload TEXT,
        User_Signature TEXT,
        Condition TEXT,
        Status TEXT,
        Created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS Orders_Payments (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        User_ID TEXT,
        Cart_ID INTEGER,
        Mandate_ID TEXT,
        Razorpay_Payment_ID TEXT,
        Razorpay_Order_ID TEXT,
        Billing_Mode TEXT,
        Total_Amount REAL,
        Status TEXT,
        Delivery_Address TEXT,
        Created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS Schedules (
        ID INTEGER PRIMARY KEY AUTOINCREMENT,
        Mandate_ID TEXT,
        SKU_ID TEXT,
        Trigger_Condition TEXT,
        Target_Price REAL,
        Status TEXT,
        Created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        Expires_IN INTEGER
    );
    """)
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print(f"Database initialized successfully at {DB_PATH}")
