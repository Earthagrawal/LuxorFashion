from typing import List, Optional
from pydantic import BaseModel, Field
from Models.mandate_models import CartMandate, IndentMandate, SKUItem

class IntentMandateReaderInput(BaseModel):
    """Input for reading an indent mandate and searching products."""
    indent_mandate: IndentMandate = Field(
        description="The IndentMandate object to parse and search products for."
    )
    previous_cart_mandate: Optional[CartMandate] = Field(
        default=None,
        description="Optional previous CartMandate if updating an existing cart."
    )


class CartMandateMakerInput(BaseModel):
    """Input for creating a brand-new cart mandate."""
    indent_mandate: IndentMandate = Field(
        description="The IndentMandate object."
    )
    sku_list: List[SKUItem] = Field(
        description="List of SKUItem objects (output from intent_mandate_reader)."
    )
    merchant_response: str = Field(
        default="Here are the products matching your query.",
        description="Natural language response from the merchant LLM to the user.",
    )


class CartMandateReaderAndNewCreatorInput(BaseModel):
    """Input for reading a previous cart, carrying forward selected items, and creating a new cart."""
    previous_cart_mandate: CartMandate = Field(
        description="The previous CartMandate object."
    )
    indent_mandate: IndentMandate = Field(
        description="The current IndentMandate object."
    )
    new_sku_list: Optional[List[SKUItem]] = Field(
        default=None,
        description="Optional list of new SKUItem objects from intent_mandate_reader. None if checkout_ready=True.",
    )
    merchant_response: str = Field(
        default="Here are the updated products for your cart.",
        description="Natural language response from the merchant LLM.",
    )
