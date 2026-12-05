from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from Models.mandate_models import CartMandate, IndentMandate, PaymentMandate

class IntentMandateCreatorInput(BaseModel):
    """Input for creating a new indent mandate."""
    session_id: str = Field(description="Session ID of the user login.")
    user_id: str = Field(description="App user ID.")
    user_query: str = Field(description="Natural language query asked by the user.")
    locale: str = Field(default="english", description="Language: hindi, english, or hinglish.")
    delivery_address: Optional[str] = Field(default=None, description="Delivery address if provided.")
    condition_type: Optional[str] = Field(default=None, description="Condition to wait for, e.g., 'price_drop'")
    target_value: Optional[float] = Field(default=None, description="Target value for the condition, e.g., target price")
    cart_level_trigger: Optional[Dict[str, Any]] = Field(default=None, description="Cart-level trigger. E.g. {'condition': 'price_drop', 'target': 100}")
    item_level_triggers: Optional[List[Dict[str, Any]]] = Field(default=None, description="Per-item triggers. List of {'sku_id': ..., 'condition': 'price_drop', 'target': 50}")
    user_email: Optional[str] = Field(default=None, description="User email for notifications.")


class IntentMandateUpdatorInput(BaseModel):
    """Input for updating an existing indent mandate."""
    existing_mandate: IndentMandate = Field(
        description="The existing IndentMandate object to update."
    )
    new_user_query: str = Field(
        description="The new follow-up query or action from the user."
    )
    selected_sku_ids: Optional[List[str]] = Field(
        default=None,
        description="List of SKU IDs that the user selected (to record in conversation).",
    )
    checkout_ready: Optional[bool] = Field(
        default=None,
        description="Set to True if user clicked checkout, False if user wants more products.",
    )
    condition_type: Optional[str] = Field(default=None, description="Condition to wait for, e.g., 'price_drop'")
    target_value: Optional[float] = Field(default=None, description="Target value for the condition, e.g., target price")
    item_level_triggers: Optional[List[Dict[str, Any]]] = Field(default=None, description="Per-item triggers from UI selection (Flow 3). List of {'sku_id': ..., 'condition': 'price_drop', 'target': 50}")


class CartMandateReaderInput(BaseModel):
    """Input for reading a cart mandate and presenting it as markdown."""
    cart_mandate: CartMandate = Field(
        description="The CartMandate object to read and present."
    )


class PaymentMandateCreatorInput(BaseModel):
    """Input for creating a payment mandate from indent + cart mandates."""
    indent_mandate: IndentMandate = Field(
        description="The final IndentMandate (with checkout_ready=True)."
    )
    cart_mandate: CartMandate = Field(
        description="The final CartMandate (with checkout_ready=True)."
    )
    billing_mode: str = Field(
        description="Payment mode selected by user (e.g. UPI, Credit Card, Debit Card, COD)."
    )
    currency: str = Field(default="GBP", description="Currency code.")


class PaymentMandateReaderInput(BaseModel):
    """Input for reading a payment mandate and presenting it as markdown."""
    payment_mandate: PaymentMandate = Field(
        description="The PaymentMandate object to read and present."
    )


class ReceiptMakerInput(BaseModel):
    """Input for generating a receipt from a payment mandate."""
    payment_mandate: PaymentMandate = Field(
        description="The completed PaymentMandate with payment_gateway_name filled."
    )
    payment_status: str = Field(
        default="SUCCESS",
        description="Payment status: SUCCESS or FAILED."
    )


class SendToMerchantAgentInput(BaseModel):
    """Input for calling the Merchant Agent via A2A."""
    message: str = Field(
        description="The message to send to Merchant Agent (typically the indent mandate JSON + instructions)."
    )


class SendToPaymentProcessorInput(BaseModel):
    """Input for calling the Payment Processor via A2A."""
    message: str = Field(
        description="The message to send to Payment Processor (typically the payment mandate JSON + instructions)."
    )
