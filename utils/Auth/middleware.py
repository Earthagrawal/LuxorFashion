from __future__ import annotations
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from utils.Auth.auth_utils import verify_agent_token

logger = logging.getLogger("auth_middleware")

# Paths that must remain public (agent card discovery)
_PUBLIC_PATHS = {
    "/.well-known/agent.json",
    "/.well-known/agent",
    "/agent-card",
}


class ConfigurableBearerTokenMiddleware(BaseHTTPMiddleware):
    """Verify RS256 Bearer token on all incoming requests.

    Exempt paths: agent card discovery endpoints (must be public for
    A2ACardResolver to work before sending authenticated messages).

    On success: sets request.state.user_id, request.state.merchant,
    request.state.user_claims with the verified JWT payload.

    On failure: returns 401 Unauthorized JSON response.
    """

    def __init__(self, app, exempt_prefixes: list[str] | None = None):
        super().__init__(app)
        self.exempt_prefixes = exempt_prefixes or []

    async def dispatch(self, request: Request, call_next):
        # Allow public endpoints (agent card discovery)
        if request.url.path in _PUBLIC_PATHS:
            return await call_next(request)

        # Allow GET requests
        if request.method == "GET":
            return await call_next(request)

        # Allow configured exempt prefixes (like webhooks)
        if any(request.url.path.startswith(prefix) for prefix in self.exempt_prefixes):
            return await call_next(request)

        # Extract Bearer token
        auth_header = request.headers.get("Authorization", "")
        
        if not auth_header.startswith("Bearer "):
            logger.warning(f"[AUTH] Missing or invalid Authorization header on {request.method} {request.url.path}")
            return JSONResponse(
                status_code=401,
                content={"error": "unauthorized", "message": "Bearer token required"},
            )

        token = auth_header[7:]  # Strip "Bearer " prefix
        
        # Verify token cryptographically
        try:
            payload = verify_agent_token(token)
        except ValueError as e:
            logger.warning(f"[AUTH] Token verification failed: {e}")
            return JSONResponse(
                status_code=401,
                content={"error": "unauthorized", "message": str(e)},
            )

        # Attach verified identity to request state
        request.state.user_id = payload.get("sub", "")
        request.state.merchant = payload.get("merchant", "")
        request.state.user_claims = payload
        logger.info(f"[AUTH] Verified user={payload.get('sub', 'unknown')} merchant={payload.get('merchant', '')} on {request.method} {request.url.path}")

        return await call_next(request)
