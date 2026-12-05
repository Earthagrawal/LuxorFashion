"""
AP2 Mandate Signing Utilities (ES256 / ECDSA P-256)
----------------------------------------------------
Provides key generation, signing, and verification for AP2 mandates.

Design:
  - Keys are generated once per role (User/SA, Merchant) and persisted
    as PEM strings inside the SQLite keystore ``<project_root>/databases/ap2_keystore.db``.
  - ``sign_mandate()`` takes any ``SignableMandate`` instance, computes
    its canonical payload via ``signable_payload()``, signs it with the
    given private key, and returns a base64url-encoded signature string.
  - ``verify_mandate()`` takes the mandate and a public key, recomputes
    the canonical payload, and checks the signature.

All I/O explicitly uses UTF-8 encoding to avoid platform-dependent issues.
"""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes, serialization

from cryptography.exceptions import InvalidSignature

if TYPE_CHECKING:
    from Models.mandate_models import SignableMandate

logger = logging.getLogger(__name__)

import queue
import sqlite3
from contextlib import contextmanager

# ---------------------------------------------------------------------------
# Key Database  (project_root/databases/ap2_keystore.db)
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_AP2_DB_PATH = _PROJECT_ROOT / "databases" / "ap2_keystore.db"
_AP2_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

_DDL = '''
    CREATE TABLE IF NOT EXISTS ap2_keys (
        entity_id TEXT,
        role TEXT,
        private_key TEXT,
        public_key TEXT,
        PRIMARY KEY (entity_id, role)
    )
'''


class _ConnectionPool:
    """Thread-safe SQLite connection pool backed by :class:`queue.Queue`.

    Connections are created eagerly at instantiation and returned to the pool
    after each use — no connection is ever opened or closed during a normal
    request cycle, which eliminates per-call file-descriptor overhead.

    Usage::

        with _db_pool.get_conn() as conn:
            conn.execute("SELECT ...")
    """

    def __init__(self, db_path: str, pool_size: int = 5) -> None:
        self._pool: queue.Queue[sqlite3.Connection] = queue.Queue(maxsize=pool_size)
        for _ in range(pool_size):
            conn = sqlite3.connect(db_path, check_same_thread=False)
            conn.execute(_DDL)
            conn.commit()
            self._pool.put(conn)
        logger.info(
            f"[AP2-CRYPTO] SQLite connection pool initialised "
            f"(size={pool_size}, db={db_path})"
        )

    @contextmanager
    def get_conn(self):
        """Borrow a connection from the pool; return it when done.

        Blocks until a connection is available (``queue.Queue.get`` with no
        timeout — suitable for short-lived DB calls).
        """
        conn = self._pool.get()          # blocks until one is free
        try:
            yield conn
            conn.commit()                # auto-commit on clean exit
        except Exception:
            conn.rollback()
            raise
        finally:
            self._pool.put(conn)         # always return to pool


# Module-level singleton pool — created once when the module is first imported.
_db_pool = _ConnectionPool(str(_AP2_DB_PATH), pool_size=5)

# ---------------------------------------------------------------------------
# Key generation  (idempotent — only creates if missing)
# ---------------------------------------------------------------------------

def ensure_es256_keypair(role: str, entity_id: str) -> ec.EllipticCurvePrivateKey:
    """Ensure an ES256 (P-256) key pair exists for *role* + *entity_id* and return the private key.

    - If the keypair **already exists** in the DB: loads and returns it (one SELECT, no extra round-trip).
    - If the keypair is **new**: generates, persists, and returns the key object directly
      (no second SELECT needed).

    Args:
        role: A short identifier such as ``"user"`` or ``"merchant"``.
        entity_id: The ID of the specific user or session this key belongs to.

    Returns:
        The ES256 ``ec.EllipticCurvePrivateKey`` object ready for signing.
    """
    with _db_pool.get_conn() as conn:
        # Fetch the private key PEM directly — avoids a second DB query on cache hit.
        cursor = conn.execute(
            "SELECT private_key FROM ap2_keys WHERE role = ? AND entity_id = ?",
            (role, entity_id),
        )
        row = cursor.fetchone()
        if row:
            logger.info(f"[AP2-CRYPTO] ES256 keypair for '{role}' (id: {entity_id}) already exists in DB.")
            key = serialization.load_pem_private_key(row[0].encode("utf-8"), password=None)
            if not isinstance(key, ec.EllipticCurvePrivateKey):
                raise TypeError(f"Expected EC private key, got {type(key)}")
            return key

        # ── New keypair ──────────────────────────────────────────────────────
        logger.info(f"[AP2-CRYPTO] Generating ES256 keypair for '{role}' (id: {entity_id})...")
        private_key = ec.generate_private_key(ec.SECP256R1())

        priv_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")

        pub_pem = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("utf-8")

        conn.execute(
            "INSERT INTO ap2_keys (entity_id, role, private_key, public_key) VALUES (?, ?, ?, ?)",
            (entity_id, role, priv_pem, pub_pem),
        )
        logger.info(f"[AP2-CRYPTO] ES256 keypair for '{role}' (id: {entity_id}) saved to DB.")

        # Return the key object directly — no second DB round-trip needed.
        return private_key


def load_private_key(role: str, entity_id: str) -> ec.EllipticCurvePrivateKey:
    """Load the ES256 private key for *role* and *entity_id*."""
    with _db_pool.get_conn() as conn:
        cursor = conn.execute("SELECT private_key FROM ap2_keys WHERE role = ? AND entity_id = ?", (role, entity_id))
        row = cursor.fetchone()
        if not row:
            raise FileNotFoundError(
                f"ES256 private key not found for role '{role}' and entity '{entity_id}'. "
                f"Call ensure_es256_keypair('{role}', '{entity_id}') first."
            )
        
        priv_pem = row[0].encode("utf-8")
        key = serialization.load_pem_private_key(priv_pem, password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise TypeError(f"Expected EC private key, got {type(key)}")
        return key


def load_public_key(role: str, entity_id: str) -> ec.EllipticCurvePublicKey:
    """Load the ES256 public key for *role* and *entity_id*."""
    with _db_pool.get_conn() as conn:
        cursor = conn.execute("SELECT public_key FROM ap2_keys WHERE role = ? AND entity_id = ?", (role, entity_id))
        row = cursor.fetchone()
        if not row:
            raise FileNotFoundError(
                f"ES256 public key not found for role '{role}' and entity '{entity_id}'. "
                f"Call ensure_es256_keypair('{role}', '{entity_id}') first."
            )
        
        pub_pem = row[0].encode("utf-8")
        key = serialization.load_pem_public_key(pub_pem)
        if not isinstance(key, ec.EllipticCurvePublicKey):
            raise TypeError(f"Expected EC public key, got {type(key)}")
        return key


# ---------------------------------------------------------------------------
# Signing
# ---------------------------------------------------------------------------

def sign_mandate(mandate: "SignableMandate", private_key: ec.EllipticCurvePrivateKey) -> str:
    """Sign a mandate's canonical payload using ES256.

    Returns a base64url-encoded signature string (no padding) suitable
    for storing in the ``*_authorization`` field of the mandate.
    """
    payload_bytes = mandate.signable_payload()

    # ECDSA sign (the cryptography library hashes internally with SHA-256)
    der_signature = private_key.sign(payload_bytes, ec.ECDSA(hashes.SHA256()))

    # Encode to base64url for safe JSON storage
    sig_b64 = base64.urlsafe_b64encode(der_signature).rstrip(b"=").decode("ascii")

    logger.info(
        f"[AP2-CRYPTO] Signed mandate {getattr(mandate, 'mandate_id', '?')} "
        f"({len(payload_bytes)} payload bytes)"
    )
    return sig_b64


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

class MandateTamperedError(Exception):
    """Raised when a mandate's cryptographic signature does not match its content."""
    pass


def verify_mandate(
    mandate: "SignableMandate",
    signature_b64: str,
    public_key: ec.EllipticCurvePublicKey,
) -> bool:
    """Verify a mandate's signature using ES256.

    Args:
        mandate: The mandate object (signature field is ignored during payload computation).
        signature_b64: The base64url-encoded signature string from the ``*_authorization`` field.
        public_key: The ES256 public key of the expected signer.

    Returns:
        ``True`` if the signature is valid.

    Raises:
        MandateTamperedError: If the signature does not match the content.
    """
    payload_bytes = mandate.signable_payload()

    # Restore padding for base64 decoding
    padding = 4 - len(signature_b64) % 4
    if padding != 4:
        signature_b64 += "=" * padding
    der_signature = base64.urlsafe_b64decode(signature_b64)

    try:
        public_key.verify(der_signature, payload_bytes, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        mandate_id = getattr(mandate, "mandate_id", "unknown")
        logger.warning(
            f"[AP2-CRYPTO] TAMPER DETECTED on mandate {mandate_id}! "
            f"Signature does not match payload."
        )
        raise MandateTamperedError(
            f"Mandate {mandate_id} has been tampered with. "
            f"The cryptographic signature does not match the content."
        )

    logger.info(
        f"[AP2-CRYPTO] Mandate {getattr(mandate, 'mandate_id', '?')} "
        f"signature verified successfully."
    )
    return True
