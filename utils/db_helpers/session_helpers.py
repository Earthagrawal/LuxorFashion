import uuid
import datetime
from Connectors.database_client import get_db_connection

def create_session(user_id: str, session_name: str = "default_session") -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    session_id = str(uuid.uuid4())
    cursor.execute("""
        INSERT INTO User_Session (User_ID, Session_ID, Session_Name)
        VALUES (?, ?, ?)
    """, (user_id, session_id, session_name))
    
    conn.commit()
    conn.close()
    return session_id

def get_active_session(user_id: str) -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT Session_ID FROM User_Session 
        WHERE User_ID = ? 
        ORDER BY Session_init DESC 
        LIMIT 1
    """, (user_id,))
    
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return row[0]
    return None
