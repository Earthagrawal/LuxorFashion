"""
Shared utilities — mandate I/O, ID generation, directory helpers.
"""

import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Type, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent  # agent_commerce/
MANDATES_DIR = BASE_DIR / "mandates"
MANDATES_DIR.mkdir(exist_ok=True)

INDENT_MANDATES_DIR = MANDATES_DIR / "indent"
CART_MANDATES_DIR = MANDATES_DIR / "cart"
PAYMENT_MANDATES_DIR = MANDATES_DIR / "payment"

for _d in (INDENT_MANDATES_DIR, CART_MANDATES_DIR, PAYMENT_MANDATES_DIR):
    _d.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# ID helpers
# ---------------------------------------------------------------------------

def generate_mandate_id() -> str:
    """Return a new UUID-based mandate ID."""
    return str(uuid.uuid4())


def generate_idempotency_key() -> str:
    """Return a new UUID-based idempotency key."""
    return str(uuid.uuid4())


def slugify(text: str) -> str:
    """Create a URL-friendly slug from text."""
    text = text.lower()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[\s_-]+', '-', text).strip('-')
    return text[:30]  # Limit length


# ---------------------------------------------------------------------------
# File I/O
# ---------------------------------------------------------------------------

def save_mandate(mandate: BaseModel, directory: Path, filename: str | None = None) -> str:
    """
    Persist a mandate as a JSON file.
    Returns the absolute path to the saved file.
    """
    directory.mkdir(parents=True, exist_ok=True)
    if filename is None:
        # Default fallback
        mid = getattr(mandate, "mandate_id", generate_mandate_id())
        filename = f"{mid}.json"
    filepath = directory / filename
    content = mandate.model_dump_json()
    filepath.write_text(content, encoding="utf-8")
    logger.info(f"Mandate saved to {filepath}")
    return str(filepath)


def load_mandate(filepath: str | Path, model_class: Type[T]) -> T:
    """
    Load a mandate JSON file and parse it into the given Pydantic model.
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Mandate file not found: {filepath}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return model_class.model_validate(data)


# def verify_and_load_mandate(filepath: str | Path, model_class: Type[T], role: str, auth_field: str) -> T:
#     """
#     Load a mandate and verify its cryptographic signature.
#     If the signature is missing or verification fails, the file is immediately
#     deleted (dropped) to prevent propagation of tampered data.
    
#     Args:
#         role: "user" or "merchant" (determines which public key to load)
#         auth_field: "user_authorization" or "merchant_authorization"
#     """
#     path = Path(filepath)
#     mandate = load_mandate(path, model_class)
    
#     from utils.Auth.crypto_utils import verify_mandate, load_public_key
    
#     signature = getattr(mandate, auth_field, None)
#     if not signature:
#         logger.warning(f"[AP2-CRYPTO] Mandate missing {auth_field} signature: {path}. Dropping file.")
#         path.unlink(missing_ok=True)
#         raise ValueError(f"Mandate is missing cryptographic signature in {auth_field}")
        
#     try:
#         pub_key = load_public_key(role)
#         verify_mandate(mandate, signature, pub_key)
#         return mandate
#     except Exception as e:
#         logger.warning(f"[AP2-CRYPTO] Mandate verification failed for {path}: {e}. Dropping file.")
#         path.unlink(missing_ok=True)
#         raise


def list_mandate_files(directory: Path) -> list[str]:
    """Return sorted list of mandate JSON file paths inside a directory."""
    if not directory.exists():
        return []
    return sorted(
        [str(f) for f in directory.glob("*.json")],
        key=lambda p: os.path.getmtime(p),
    )


def get_latest_mandate_file(directory: Path) -> str | None:
    """Return the most recently modified mandate file in a directory, or None."""
    files = list_mandate_files(directory)
    return files[-1] if files else None
