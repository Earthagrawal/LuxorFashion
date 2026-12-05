from utils.logging_utils.logger import setup_auth_logging
from fastmcp.server.dependencies import get_access_token

auth_logger = setup_auth_logging()

def _get_raw_token() -> str | None:
    """Get the Google id_token for forwarding to downstream agents.

    Extracts the raw Google-signed RS256 id_token from the upstream_claims
    embedded by _GoogleIdTokenProvider.  Downstream agents verify this
    against Google's public JWKS — no shared secret needed.

    Falls back to the FastMCP proxy token if the id_token is unavailable.
    """
    try:
        token = get_access_token()
        if not token:
            return None

        # Prefer the Google id_token (RS256, verifiable via Google JWKS)
        claims = getattr(token, "claims", {}) or {}
        upstream = claims.get("upstream_claims", {})
        google_id_token = upstream.get("id_token") if isinstance(upstream, dict) else None

        if google_id_token:
            auth_logger.info("[AUTH] Forwarding Google id_token to downstream agent")
            return google_id_token

        # Fallback: forward the FastMCP proxy token
        auth_logger.warning("[AUTH] Google id_token not available, falling back to proxy token")
        return token.token
    except Exception:
        return None
