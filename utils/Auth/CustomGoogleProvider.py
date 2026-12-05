from fastmcp.server.auth.providers.google import GoogleProvider
from typing import Any
import jwt as pyjwt

class _GoogleIdTokenProvider(GoogleProvider):
    """GoogleProvider subclass that captures the raw Google id_token."""

    async def _extract_upstream_claims(
        self, idp_tokens: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Extract the Google id_token and user info from the token response.

        The id_token is a Google-signed RS256 JWT that downstream agents can
        independently verify using Google's public JWKS endpoint — no shared
        secret required.
        """
        claims: dict[str, Any] = {}

        # Capture the raw id_token (RS256 JWT signed by Google)
        if "id_token" in idp_tokens:
            claims["id_token"] = idp_tokens["id_token"]

        # Also decode basic profile from id_token for local use
        try:
            # Decode without verification — we only need the claims for
            # local display; the downstream agent will do full verification.
            id_payload = pyjwt.decode(
                idp_tokens["id_token"],
                options={"verify_signature": False},
            )
            claims["sub"] = id_payload.get("sub", "")
            claims["email"] = id_payload.get("email", "")
            claims["name"] = id_payload.get("name", "")
            claims["picture"] = id_payload.get("picture", "")
        except Exception:
            pass
        return claims or None
