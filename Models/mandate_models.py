"""
Pydantic models for all three mandate types:
  - IndentMandate (Intent Mandate)
  - CartMandate
  - PaymentMandate

AP2 Mandate Signing:
  Each mandate carries an optional cryptographic signature field
  (user_authorization or merchant_authorization) that "seals" its
  contents.  The signable_payload() method returns a dict with the
  signature field stripped so the same canonical bytes can be
  reproduced for both signing and verification.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Base class with AP2 canonical payload helper
# ---------------------------------------------------------------------------

class SignableMandate(BaseModel):
    """Mixin that provides a canonical JSON payload for signing/verification.

    Any field whose name ends with '_authorization' is excluded from the
    payload so that the signature is computed over the *content* only.
    """

    def signable_payload(self) -> bytes:
        """Return deterministic UTF-8 bytes of the mandate content.

        * Excludes all ``*_authorization`` fields.
        * Keys are sorted alphabetically.
        * No extra whitespace (compact JSON).
        """
        data = self.model_dump()
        # Strip signature fields
        for key in list(data.keys()):
            if key.endswith("_authorization"):
                data.pop(key)
        return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Locale(str, Enum):
    HINDI = "hindi"
    ENGLISH = "english"
    HINGLISH = "hinglish"


# ---------------------------------------------------------------------------
# SKU Item  (used inside CartMandate)
# ---------------------------------------------------------------------------

class SKUItem(BaseModel):
    """Single product/SKU entry inside a cart mandate."""
    sku_name: str
    sku_id: str
    max_quantity: int = 1
    mrp: float
    final_price: float
    variant: Dict[str, Any] = Field(
        default_factory=dict,
        description="defines how many size of which color available, if specificed else none. e.g. {'red': ['S','M','L'], 'blue': ['M','L']}",
    )
    rating: Optional[float] = None
    return_policy: Optional[str] = None
    qty: Optional[int] = Field(default=0, description="Total stock available for this SKU")
    in_stock: bool = Field(default=False, description="True if any stock exists")
    tags: List[str] = Field(default_factory=list, description="Style tags, themes, or features of this apparel")
    brand: Optional[str] = Field(default=None, description="Brand/manufacturer name")
    segment: Optional[str] = Field(default=None, description="Segment of the product")
    gender: Optional[str] = Field(default=None, description="Gender of the product")
    color: Optional[str] = Field(default=None, description="Color of the product")
    image_url: Optional[str] = Field(default=None, description="URL of the product image")
    selected: bool = Field(default=False, description="True => user selected this sku for cart, false => user did not select this sku for cart")
    selected_qty: int = Field(default=1, description="Number of units selected by user for purchase")


# ---------------------------------------------------------------------------
# Indent (Intent) Mandate
# ---------------------------------------------------------------------------

class IndentMandate(SignableMandate):
    """
    Represents the user's shopping intent.
    Mutable: created once per session, then updated on every follow-up.
    Signed by the User / Shopping Agent (SA) using ES256.
    """
    mandate_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str = Field(description="Session ID of login")
    user_id: str = Field(description="App user ID")
    timestamp: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="Time of login / creation",
    )
    locale: Locale = Locale.ENGLISH
    user_query: str = Field(description="Natural query asked by user")
    updated_user_query: Optional[str] = Field(
        default=None,
        description="Created from user_query + conversational_history[-1]",
    )
    extracted_entities: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Entities extracted from user query (may be partial)",
    )
    conversational_history: List[str] = Field(
        default_factory=list,
        description="List of all queries asked by user",
    )
    delivery_address: Optional[str] = None
    checkout_ready: bool = Field(
        default=False,
        description="True when user confirms checkout; False while still browsing",
    )

    # --- FUTURE / CONDITIONAL PAYMENT FIELDS ---
    condition_type: Optional[str] = Field(
        default=None,
        description="Condition to wait for, e.g., 'price_drop'",
    )
    target_value: Optional[float] = Field(
        default=None,
        description="Target value for the condition, e.g., target price",
    )
    cart_level_trigger: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Cart-level trigger (Flow 2). E.g. {'condition': 'price_drop', 'target': 100}. Applied to total cart price.",
    )
    item_level_triggers: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Per-item triggers (Flow 2/3). List of {'sku_id': ..., 'condition': 'price_drop', 'target': 50}.",
    )

    # --- AP2 MANDATE SIGNING ---
    user_authorization: Optional[str] = Field(
        default=None,
        description="ES256 signature over the canonical payload, created by the User/SA",
    )
    
    # --- EMAIL NOTIFICATION DATA ---
    user_email: Optional[str] = Field(
        default=None,
        description="User email for notifications",
    )

    class Config:
        use_enum_values = True


# ---------------------------------------------------------------------------
# Cart Mandate
# ---------------------------------------------------------------------------

class CartMandate(SignableMandate):
    """
    Non-mutable snapshot of the cart at a point in time.
    Every user interaction creates a new cart mandate.
    Signed by the Merchant Agent (MA) using ES256.
    """
    mandate_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_query: str = Field(
        description="Same as updated_user_query from indent mandate",
    )
    session_id: str
    merchant_id: Optional[str] = None
    timestamp: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
    )
    checkout_ready: bool = False
    conversation_history: List[str] = Field(
        default_factory=list,
        description="List of responses from merchant : to be put in natural language by merchant llm",
    )
    sku_list: List[SKUItem] = Field(
        default_factory=list,
        description="List of SKU items in this cart snapshot",
    )

    # --- FUTURE / CONDITIONAL PAYMENT FIELDS ---
    condition_type: Optional[str] = Field(
        default=None,
        description="Inherited from IndentMandate for background eval",
    )
    target_value: Optional[float] = Field(
        default=None,
        description="Inherited from IndentMandate for background eval",
    )

    # --- AP2 MANDATE SIGNING ---
    merchant_authorization: Optional[str] = Field(
        default=None,
        description="ES256 signature over the canonical payload, created by the Merchant",
    )


# ---------------------------------------------------------------------------
# Payment Mandate
# ---------------------------------------------------------------------------

class PaymentSkuEntry(BaseModel):
    """Lightweight SKU reference inside a payment mandate."""
    sku_id: str
    name: str
    count: int


class PaymentMandate(SignableMandate):
    """
    Created from the final indent + cart mandates when checkout_ready=True.
    Signed by the User / Shopping Agent (SA) using ES256.
    """
    mandate_id: str = Field(
        description="Sum/concat of indent mandate id + cart mandate id",
    )
    session_id: str
    user_id: str = Field(description="App user ID")
    payment_session_id: Optional[str] = Field(
        default=None,
        description="Payment gateway session ID",
    )
    billing_address: Optional[str] = Field(
        default=None,
        description="By default = delivery address",
    )
    delivery_address: Optional[str] = None
    sku_id: List[PaymentSkuEntry] = Field(
        default_factory=list,
        description="List of {sku_id, name, count}",
    )
    amount: float = Field(
        default=0.0,
        description="Total amount of items in cart",
    )
    billing_mode: Optional[str] = Field(
        default=None,
        description="Taken from credential provider",
    )
    idempotency_key: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Prevents duplicate charges",
    )
    currency: Optional[str] = Field(
        default=None,
        description="Filled by SA after payment method finalisation from CP",
    )
    payment_gateway_name: Optional[str] = Field(
        default=None,
        description="Null by default; filled by MPP",
    )

    # --- FUTURE / CONDITIONAL PAYMENT FIELDS ---
    is_conditional_setup: bool = Field(
        default=False,
        description="True if this is a token authorization setup (£1), not an immediate charge",
    )
    condition_type: Optional[str] = Field(
        default=None,
        description="Trigger condition for the future payment, e.g., 'price_drop'",
    )
    target_value: Optional[float] = Field(
        default=None,
        description="Target price or value for the condition",
    )
    payment_token_id: Optional[str] = Field(
        default=None,
        description="Token ID (or Customer ID) generated for future recurring charges",
    )

    # --- AP2 MANDATE SIGNING ---
    user_authorization: Optional[str] = Field(
        default=None,
        description="ES256 signature over the canonical payload, created by the User/SA",
    )

    # --- EMAIL NOTIFICATION DATA ---
    user_email: Optional[str] = Field(
        default=None,
        description="User email for notifications",
    )
    access_token: Optional[str] = Field(
        default=None,
        description="OAuth2 access token for sending notifications via XOAUTH2",
    )