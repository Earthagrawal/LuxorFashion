"""
Shared Auth Utilities for End-to-End Zero Trust Token Propagation
─────────────────────────────────────────────────────────────────
Verifies Google-signed RS256 ID Tokens using Google's public JWKS
(https://www.googleapis.com/oauth2/v3/certs).

Downstream agents (Merchant Agent, Payment Processor) use this module
to independently verify the caller's identity — no shared secret needed.
The only configuration required is the GOOGLE_CLIENT_ID, which is checked
against the token's "aud" (audience) claim to ensure the token was minted
specifically for this application.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration — the only value agents need to verify tokens
# ---------------------------------------------------------------------------

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")

# ---------------------------------------------------------------------------
# Token verification — uses Google's public JWKS (RS256, no shared secret)
# ---------------------------------------------------------------------------


def verify_agent_token(token: str) -> dict:
    """Verify a Google-signed RS256 ID Token.

    Uses the `google-auth` library to:
      1. Fetch Google's public keys from https://www.googleapis.com/oauth2/v3/certs
      2. Validate the RS256 cryptographic signature
      3. Validate expiration (exp)
      4. Validate the audience (aud) matches our GOOGLE_CLIENT_ID

    Args:
        token: The raw Google id_token JWT string.

    Returns:
        A dict with standardised identity fields:
            sub, email, name, merchant, picture, email_verified

    Raises:
        ValueError: If the token is invalid, expired, or intended for
                    a different application.
    """
    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests

        # Verify signature + expiry + audience against Google's public JWKS
        idinfo = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            GOOGLE_CLIENT_ID,
        )

        # Validate issuer (Google issues from these two URLs)
        issuer = idinfo.get("iss", "")
        if issuer not in ("accounts.google.com", "https://accounts.google.com"):
            raise ValueError(f"Invalid issuer: {issuer}")

        # Map to the standardised payload expected by downstream agents
        mapped_payload = {
            "sub": idinfo.get("sub", ""),
            "email": idinfo.get("email", ""),
            "name": idinfo.get("name", ""),
            "picture": idinfo.get("picture", ""),
            "email_verified": idinfo.get("email_verified", False),
            "merchant": "luxor_fashion",
        }

        logger.info(
            "[AUTH] Google ID Token verified: sub=%s email=%s",
            mapped_payload["sub"],
            mapped_payload["email"],
        )
        return mapped_payload

    except ValueError as e:
        # google-auth raises ValueError for expired / invalid tokens
        logger.warning("[AUTH] Google ID Token verification failed: %s", e)
        raise ValueError(str(e))
    except Exception as e:
        logger.error("[AUTH] Unexpected error verifying Google ID Token: %s", e)
        raise ValueError(str(e))