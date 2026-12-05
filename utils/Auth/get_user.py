from fastmcp.server.context import Context
from utils.logging_utils.logger import setup_auth_logging

auth_logger = setup_auth_logging()

def _get_user(ctx: Context = None) -> dict:
    """
    Extract the authenticated user from the MCP connection's Bearer token.
    
    Uses FastMCP's `get_access_token()` API which reads the verified
    AccessToken from the Starlette HTTP scope (set by BearerAuthBackend).
    Our `load_access_token()` populates the `claims` dict with JWT
    payload fields (sub, name, merchant, email, scopes).
    
    Returns: {"id": ..., "name": ..., "merchant": ..., "email": ..., "scopes": [...]}
    Raises ValueError if no user is found.
    """
    try:
        from fastmcp.server.dependencies import get_access_token
        token = get_access_token()
        if token:
            claims = getattr(token, 'claims', {})
            if claims and claims.get('sub'):
                return {
                    "id": claims["sub"],
                    "name": claims.get("name") or claims.get("preferred_username", ""),
                    "merchant": claims.get("merchant", ""),
                    "email": claims.get("email", ""),
                    "scopes": claims.get("scopes", token.scopes or []),
                }
            # Fallback: use client_id if no claims (shouldn't happen with our provider)
            if token.client_id:
                return {
                    "id": token.client_id,
                    "name": "",
                    "merchant": "",
                    "email": "",
                    "scopes": token.scopes or [],
                }
    except Exception as e:
        auth_logger.error(f"[AUTH] Failed to extract user from context: {e}")
    raise ValueError("No authenticated user found on this MCP connection")
