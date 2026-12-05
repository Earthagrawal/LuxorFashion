from typing import Optional
from pydantic import BaseModel, Field
from Models.mandate_models import PaymentMandate

class ProcessPaymentInput(BaseModel):
    """Input for processing a payment."""
    payment_mandate: PaymentMandate = Field(
        description="The PaymentMandate object to process the payment for."
    )


class VerifyPaymentInput(BaseModel):
    """Input for verifying a payment."""
    mandate_id: str = Field(
        description="The mandate_id of the payment to verify."
    )
    razorpay_payment_id: Optional[str] = Field(
        default=None,
        description="The Razorpay payment ID returned after payment completion."
    )
    razorpay_order_id: Optional[str] = Field(
        default=None,
        description="The Razorpay order ID."
    )
    razorpay_signature: Optional[str] = Field(
        default=None,
        description="The cryptographic signature from Razorpay for verification."
    )
