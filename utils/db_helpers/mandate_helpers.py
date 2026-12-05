import json
from typing import TypeVar, Type, Optional
from Connectors.database_client import get_db_connection
from pydantic import BaseModel

T = TypeVar('T', bound=BaseModel)

def save_mandate(user_id: str, session_id: str, mandate_type: str, mandate_obj: BaseModel):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    payload_json = mandate_obj.model_dump_json()
    
    # Extract signatures if they exist
    signature = getattr(mandate_obj, "merchant_authorization", None)
    if not signature:
        signature = getattr(mandate_obj, "user_authorization", None)
        
    cursor.execute("""
        SELECT ID FROM Mandates 
        WHERE User_ID = ? AND Session_ID = ? AND Mandate_Type = ?
    """, (user_id, session_id, mandate_type))
    
    row = cursor.fetchone()
    if row:
        cursor.execute("""
            UPDATE Mandates
            SET Raw_Mandate_Payload = ?, User_Signature = ?, Status = 'ACTIVE', Created_at = CURRENT_TIMESTAMP
            WHERE ID = ?
        """, (payload_json, signature, row[0]))
    else:
        cursor.execute("""
            INSERT INTO Mandates (User_ID, Session_ID, Mandate_Type, Raw_Mandate_Payload, User_Signature, Status)
            VALUES (?, ?, ?, ?, ?, 'ACTIVE')
        """, (user_id, session_id, mandate_type, payload_json, signature))
    
    conn.commit()
    conn.close()

def get_mandate(user_id: str, session_id: str, mandate_type: str, model_class: Type[T]) -> Optional[T]:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT Raw_Mandate_Payload FROM Mandates
        WHERE User_ID = ? AND Session_ID = ? AND Mandate_Type = ?
        ORDER BY Created_at DESC LIMIT 1
    """, (user_id, session_id, mandate_type))
    
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return model_class.model_validate_json(row[0])
    return None
