import sqlite3
from Connectors.database_client import get_db_connection

def upsert_user(user: dict):
    conn = get_db_connection()
    cursor = conn.cursor()
    # Check if user exists
    cursor.execute("SELECT Entry_ID FROM Users WHERE User_ID = ?", (user.get("id"),))
    row = cursor.fetchone()
    
    if not row:
        cursor.execute("""
            INSERT INTO Users (Client, User_ID, Username, Email)
            VALUES (?, ?, ?, ?)
        """, (
            "MCP_Server",
            user.get("id"),
            user.get("name") or user.get("username"),
            user.get("email")
        ))
    else:
        cursor.execute("""
            UPDATE Users 
            SET Username = ?, Email = ?
            WHERE User_ID = ?
        """, (
            user.get("name") or user.get("username"),
            user.get("email"),
            user.get("id")
        ))
    
    conn.commit()
    conn.close()
