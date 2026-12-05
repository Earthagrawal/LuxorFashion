"""
Shopping Agent (SA) Tools — Pydantic input schemas using common models
─────────────────────────────────────────────────────────────────────
1. intent_mandate_creator     — create indent mandate from user query
2. intent_mandate_updator     — update existing indent mandate (followup)
3. cart_mandate_reader        — read cart mandate → presentable markdown
4. payment_mandate_creator    — indent + cart → payment mandate
5. payment_mandate_reader     — read payment mandate → markdown
6. receipt_maker              — generate receipt from payment mandate
7. credential_provider        — return available payment methods
8. send_to_merchant_agent     — A2A call to MA
9. send_to_payment_processor  — A2A call to MPP
"""

from __future__ import annotations


import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from langchain_core.tools import tool
from Connectors.llm_client import get_llm
from pydantic import BaseModel, Field

# Configure logging
logger = logging.getLogger(__name__)

from Models.mandate_models import (
    CartMandate,
    IndentMandate,
    Locale,
    PaymentMandate,
    PaymentSkuEntry,
    SKUItem,
)
from utils.helper.helper_funcs import (
    INDENT_MANDATES_DIR,
    PAYMENT_MANDATES_DIR,
    save_mandate,
    slugify,
)

# --- AP2 MANDATE SIGNING ---
from utils.Auth.crypto_utils import ensure_es256_keypair, load_private_key, sign_mandate

load_dotenv()

# ---------------------------------------------------------------------------
# LLM for query refinement (used by intent_mandate_updator)
# ---------------------------------------------------------------------------

_query_llm = get_llm(json_mode=False)


# ═══════════════════════════════════════════════════════════════════════════
# Pydantic Input Schemas
# ═══════════════════════════════════════════════════════════════════════════

from Models.shopping_agent_tool_models import (
    IntentMandateCreatorInput,
    IntentMandateUpdatorInput,
    CartMandateReaderInput,
    PaymentMandateCreatorInput,
    PaymentMandateReaderInput,
    ReceiptMakerInput,
    SendToMerchantAgentInput,
    SendToPaymentProcessorInput,
)


# ═══════════════════════════════════════════════════════════════════════════
# Tool 1: Intent Mandate Creator
# ═══════════════════════════════════════════════════════════════════════════

@tool(args_schema=IntentMandateCreatorInput)
def intent_mandate_creator(
    session_id: str,
    user_id: str,
    user_query: str,
    locale: str = "english",
    delivery_address: Optional[str] = None,
    condition_type: Optional[str] = None,
    target_value: Optional[float] = None,
    cart_level_trigger: Optional[Dict[str, Any]] = None,
    item_level_triggers: Optional[List[Dict[str, Any]]] = None,
    user_email: Optional[str] = None,
) -> str:
    """
    Create a new indent mandate from the user's query.
    This is called once at the start of a shopping session.
    It SUPPORTS automatic price-triggered and conditional future purchases!
    - If the user wants to buy when a price drops, set condition_type='price_drop' and target_value.
    - If the trigger is on the total cart (no specific product), set cart_level_trigger.
    - If the trigger is per-item, set item_level_triggers with sku_ids.
    Returns JSON string of the created IndentMandate.
    """
    logger.info(f"[SA] Tool Called: intent_mandate_creator - session_id: {session_id}, query: '{user_query}'")
    mandate = IndentMandate(
        session_id=session_id,
        user_id=user_id,
        user_query=user_query,
        locale=Locale(locale),
        delivery_address=delivery_address,
        conversational_history=[user_query],
        updated_user_query=user_query,
        checkout_ready=False,
        condition_type=condition_type,
        target_value=target_value,
        cart_level_trigger=cart_level_trigger,
        item_level_triggers=item_level_triggers,
        user_email=user_email,
    )

    # --- AP2 MANDATE SIGNING ---
    # NOTE: 
    try:
        user_priv_key = ensure_es256_keypair("user", user_id)
        # user_priv_key = load_private_key("user", user_id)
        mandate.user_authorization = sign_mandate(mandate, user_priv_key)
    except Exception as e:
        logger.error(f"[SA] Failed to sign IndentMandate: {e}")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = slugify(user_query)
    filename = f"indent_{slug}_{ts}.json"
    filepath = save_mandate(mandate, INDENT_MANDATES_DIR, filename=filename)
    print(f"[SA] Indent mandate created: {filepath}")

    return mandate.model_dump_json()


# ═══════════════════════════════════════════════════════════════════════════
# Tool 2: Intent Mandate Updator
# ═══════════════════════════════════════════════════════════════════════════

@tool(args_schema=IntentMandateUpdatorInput)
def intent_mandate_updator(
    existing_mandate: IndentMandate,
    new_user_query: str,
    selected_sku_ids: Optional[List[str]] = None,
    checkout_ready: Optional[bool] = None,
    condition_type: Optional[str] = None,
    target_value: Optional[float] = None,
    item_level_triggers: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    Update an existing indent mandate with a follow-up query or button action.
    Appends to conversational_history, updates user_query fields, and optionally sets checkout_ready.
    This tool FULLY SUPPORTS setting up future, automatic, or price-triggered conditional purchases!
    Pass condition_type and target_value if the user asks to buy conditionally.
    Pass item_level_triggers if specific items have individual triggers (Flow 3).
    Returns JSON string of the updated IndentMandate.
    """
    logger.info(f"[SA] Tool Called: intent_mandate_updator - mandate_id: {existing_mandate.mandate_id}, action: {checkout_ready}")
    # Append to conversation history
    conversation_update = new_user_query
    if selected_sku_ids:
        conversation_update += f" [Selected SKUs: {', '.join(selected_sku_ids)}]"

    existing_mandate.conversational_history.append(conversation_update)

    # Update the query using LLM to create a refined search query (only for search updates, not checkout/schedule)
    existing_mandate.user_query = new_user_query
    if checkout_ready or condition_type:
        existing_mandate.updated_user_query = new_user_query
    elif len(existing_mandate.conversational_history) >= 2:
        history_text = "\n".join(existing_mandate.conversational_history)
        prompt = (
            "Given the following conversation history of a shopping session, "
            "create a single refined search query that captures the user's current intent. "
            "Return ONLY the refined query, nothing else.\n\n"
            f"Conversation history:\n{history_text}\n\n"
            f"Latest user message: {new_user_query}\n\n"
            "Refined search query:"
        )
        try:
            response = _query_llm.invoke(prompt)
            existing_mandate.updated_user_query = response.content.strip()
        except Exception as llm_err:
            logger.warning(f"[SA] LLM query refinement failed ({llm_err}). Using raw query.")
            existing_mandate.updated_user_query = new_user_query
    else:
        existing_mandate.updated_user_query = new_user_query

    # Update checkout_ready if specified
    if checkout_ready is not None:
        existing_mandate.checkout_ready = checkout_ready

    # Update conditions if specified
    if condition_type is not None:
        existing_mandate.condition_type = condition_type
    if target_value is not None:
        existing_mandate.target_value = target_value
    if item_level_triggers is not None:
        existing_mandate.item_level_triggers = item_level_triggers

    # Update timestamp
    existing_mandate.timestamp = datetime.now().isoformat()

    # --- AP2 MANDATE SIGNING ---
    try:
        user_id = existing_mandate.user_id
        user_priv_key = ensure_es256_keypair("user", user_id)
        # user_priv_key = load_private_key("user", user_id)
        existing_mandate.user_authorization = sign_mandate(existing_mandate, user_priv_key)
    except Exception as e:
        logger.error(f"[SA] Failed to sign updated IndentMandate: {e}")

    # Save (overwrite same file)
    filepath = save_mandate(
        existing_mandate,
        INDENT_MANDATES_DIR,
        filename=f"{existing_mandate.mandate_id}.json",
    )
    print(f"[SA] Indent mandate updated: {filepath}")

    return existing_mandate.model_dump_json()


# ═══════════════════════════════════════════════════════════════════════════
# Tool 3: Cart Mandate Reader
# ═══════════════════════════════════════════════════════════════════════════

@tool(args_schema=CartMandateReaderInput)
def cart_mandate_reader(cart_mandate: CartMandate) -> str:
    """
    Read a cart mandate and create a presentable markdown summary of the SKU items.
    This is used to show the user what products are in their cart.
    Returns a markdown-formatted string.
    """
    logger.info(f"[SA] Tool Called: cart_mandate_reader - mandate_id: {cart_mandate.mandate_id}, items: {len(cart_mandate.sku_list)}")
    lines = []
    lines.append("## 🛒 Your Cart")
    lines.append("")

    if cart_mandate.conversation_history:
        lines.append(f"**Merchant says:** {cart_mandate.conversation_history[-1]}")
        lines.append("")

    lines.append("| # | Product | MRP | Price | Qty | Rating | Selected |")
    lines.append("|---|---------|-----|-------|-----|--------|----------|")

    for i, sku in enumerate(cart_mandate.sku_list, 1):
        selected_mark = "✅" if sku.selected else "⬜"
        rating_str = f"⭐{sku.rating}" if sku.rating else "N/A"
        qty = sku.selected_qty
        lines.append(
            f"| {i} | **{sku.sku_name}** (ID: {sku.sku_id}) | £{sku.mrp} | £{sku.final_price} | {qty} | {rating_str} | {selected_mark} |"
        )

    # Calculate total for selected items
    selected_items = [s for s in cart_mandate.sku_list if s.selected]
    if selected_items:
        total = sum(s.final_price * s.selected_qty for s in selected_items)
        lines.append("")
        lines.append(f"**Selected items total: £{total:.2f}**")

    lines.append("")
    if cart_mandate.checkout_ready:
        lines.append("✅ **Cart is ready for checkout!**")
    else:
        lines.append("💡 Select items and click **Checkout** or **Give More** for more options.")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
# Tool 4: Payment Mandate Creator
# ═══════════════════════════════════════════════════════════════════════════

@tool(args_schema=PaymentMandateCreatorInput)
def payment_mandate_creator(
    indent_mandate: IndentMandate,
    cart_mandate: CartMandate,
    billing_mode: str,
    currency: str = "GBP",
) -> str:
    """
    Create a payment mandate from the final indent + cart mandates (both with checkout_ready=True).
    Returns JSON string of the created PaymentMandate.
    """
    logger.info(f"[SA] Tool Called: payment_mandate_creator - session_id: {indent_mandate.session_id}, billing: {billing_mode}")
    # Build SKU entries from selected items in cart
    sku_entries = []
    total_amount = 0.0
    for sku in cart_mandate.sku_list:
        if sku.selected:
            qty = sku.selected_qty if hasattr(sku, 'selected_qty') else 1
            sku_entries.append(
                PaymentSkuEntry(sku_id=sku.sku_id, name=sku.sku_name, count=qty)
            )
            total_amount += sku.final_price * qty

    is_conditional = indent_mandate.condition_type is not None
    target_val = indent_mandate.target_value

    # For conditional buys, the mandate amount reflects what the user AGREED to pay in the future.
    final_amount = target_val if (is_conditional and target_val) else total_amount

    payment = PaymentMandate(
        mandate_id=f"{indent_mandate.mandate_id}-{cart_mandate.mandate_id}",
        session_id=indent_mandate.session_id,
        user_id=indent_mandate.user_id,
        billing_address=indent_mandate.delivery_address or "Same as delivery",
        delivery_address=indent_mandate.delivery_address,
        sku_id=sku_entries,
        amount=final_amount,
        billing_mode=billing_mode,
        currency=currency,
        payment_gateway_name=None,  # To be filled by MPP
        is_conditional_setup=is_conditional,
        condition_type=indent_mandate.condition_type,
        target_value=target_val,
        user_email=indent_mandate.user_email,
    )

    # --- AP2 MANDATE SIGNING ---
    try:
        user_id = indent_mandate.user_id
        user_priv_key = ensure_es256_keypair("user", user_id)
        # user_priv_key = load_private_key("user", user_id)
        payment.user_authorization = sign_mandate(payment, user_priv_key)
    except Exception as e:
        logger.error(f"[SA] Failed to sign PaymentMandate: {e}")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    method_slug = slugify(billing_mode)
    filename = f"payment_{method_slug}_{int(total_amount)}_{ts}.json"
    filepath = save_mandate(payment, PAYMENT_MANDATES_DIR, filename=filename)
    print(f"[SA] Payment mandate created: {filepath}")

    return payment.model_dump_json()


# ═══════════════════════════════════════════════════════════════════════════
# Tool 5: Payment Mandate Reader
# ═══════════════════════════════════════════════════════════════════════════

@tool(args_schema=PaymentMandateReaderInput)
def payment_mandate_reader(payment_mandate: PaymentMandate) -> str:
    """
    Read a payment mandate and convert it to a presentable markdown summary.
    Returns a markdown-formatted string.
    """
    logger.info(f"[SA] Tool Called: payment_mandate_reader - mandate_id: {payment_mandate.mandate_id}")
    lines = []
    lines.append("## 💳 Payment Summary")
    lines.append("")
    lines.append(f"- **Mandate ID:** {payment_mandate.mandate_id}")
    lines.append(f"- **Session:** {payment_mandate.session_id}")
    lines.append(f"- **Payment Mode:** {payment_mandate.billing_mode or 'Not set'}")
    lines.append(f"- **Gateway:** {payment_mandate.payment_gateway_name or 'Pending'}")
    lines.append(f"- **Currency:** {payment_mandate.currency or 'GBP'}")
    lines.append("")
    lines.append("### Items")
    lines.append("| SKU ID | Product | Qty |")
    lines.append("|--------|---------|-----|")
    for item in payment_mandate.sku_id:
        lines.append(f"| {item.sku_id} | {item.name} | {item.count} |")
    lines.append("")
    lines.append(f"**Total Amount: £{payment_mandate.amount:.2f}**")
    lines.append("")
    lines.append(f"- **Delivery:** {payment_mandate.delivery_address or 'Not specified'}")
    lines.append(f"- **Billing:** {payment_mandate.billing_address or 'Same as delivery'}")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
# Tool 6: Receipt Maker
# ═══════════════════════════════════════════════════════════════════════════

@tool(args_schema=ReceiptMakerInput)
def receipt_maker(
    payment_mandate: PaymentMandate,
    payment_status: str = "SUCCESS",
) -> str:
    """
    Generate a receipt with all purchase information from the payment mandate.
    Returns a markdown-formatted receipt.
    """
    logger.info(f"[SA] Tool Called: receipt_maker - status: {payment_status}")
    lines = []
    is_future = payment_mandate.is_conditional_setup

    lines.append(f"# 🧾 {'Future Purchase Authorized' if is_future else 'Payment Receipt'}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"**Order ID:** {payment_mandate.mandate_id}")
    lines.append(f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"**Status:** {'✅ ' + ('AUTHORIZED' if is_future else payment_status)}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"## {'Items for Future Purchase' if is_future else 'Items Purchased'}")
    lines.append("")
    lines.append("| # | Product | SKU ID | Qty |")
    lines.append("|---|---------|--------|-----|")
    for i, item in enumerate(payment_mandate.sku_id, 1):
        lines.append(f"| {i} | {item.name} | {item.sku_id} | {item.count} |")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"**{'Authorized Amount' if is_future else 'Total Amount'}: £{payment_mandate.amount:.2f}**")
    if is_future:
        lines.append(f"**Trigger:** {payment_mandate.condition_type} at £{payment_mandate.target_value}")
        lines.append(f"**Authorization Charge:** £1.00 (nominal)")
    lines.append(f"**Payment Mode:** {payment_mandate.billing_mode}")
    lines.append(f"**Gateway:** {payment_mandate.payment_gateway_name}")
    lines.append(f"**Currency:** {payment_mandate.currency or 'GBP'}")
    lines.append(f"**Idempotency Key:** {payment_mandate.idempotency_key}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"**Delivery Address:** {payment_mandate.delivery_address or 'Not specified'}")
    lines.append(f"**Billing Address:** {payment_mandate.billing_address or 'Same as delivery'}")
    lines.append("")
    lines.append("---")
    lines.append("")
    if is_future:
        lines.append("⏳ Your order will be placed **automatically** when the price condition is met!")
    else:
        lines.append("Thank you for shopping with **Luxor Fashion**! 👕")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
# Tool 7: Credential Provider
# ═══════════════════════════════════════════════════════════════════════════

@tool
def credential_provider() -> str:
    """
    Return all available payment methods with relevant credential details.
    This is called when the cart is ready for checkout (checkout_ready=True).
    Returns a JSON string with payment options.
    """
    logger.info("[SA] Tool Called: credential_provider")
    payment_methods = [
        {
            "method": "Razorpay Checkout",
            "details": {
                "provider": "Razorpay",
                "description": "Proceed to Razorpay to securely pay via Card in GBP."
            },
            "currency": "GBP",
        }
    ]
    return json.dumps(payment_methods)

# ═══════════════════════════════════════════════════════════════════════════
# Tool 8 & 9: A2A Client calls — send_to_merchant_agent, send_to_payment_processor
# ═══════════════════════════════════════════════════════════════════════════

@tool(args_schema=SendToMerchantAgentInput)
def send_to_merchant_agent(message: str) -> str:
    """
    Send a message to the Merchant Agent (MA) via A2A protocol.
    Used to send indent mandates to MA for product search and cart creation.
    Returns the response from MA.
    """
    logger.info(f"[SA] Calling Merchant Agent with message: {message[:100]}...")
    from shopping_agent.a2a_client import call_merchant_agent
    loop = asyncio.get_event_loop()
    if loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            result = pool.submit(asyncio.run, call_merchant_agent(message)).result()
    else:
        result = asyncio.run(call_merchant_agent(message))
    return result


@tool(args_schema=SendToPaymentProcessorInput)
def send_to_payment_processor(message: str) -> str:
    """
    Send a message to the Merchant Payment Processor (MPP) via A2A protocol.
    Used to send payment mandates to MPP for payment processing.
    Returns the response from MPP.
    """
    from shopping_agent.a2a_client import call_payment_processor
    loop = asyncio.get_event_loop()
    if loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            result = pool.submit(asyncio.run, call_payment_processor(message)).result()
    else:
        result = asyncio.run(call_payment_processor(message))
    return result


# ═══════════════════════════════════════════════════════════════════════════
# Tool 10: Check Conditional Orders
# ═══════════════════════════════════════════════════════════════════════════

@tool
def check_conditional_orders() -> str:
    """
    Check the status of any background conditional orders (e.g. price drop triggers).
    Reads the notifications log to see if any orders were automatically placed.
    """
    logger.info("[SA] Tool Called: check_conditional_orders")
    try:
        if not os.path.exists("notifications.log"):
            return "No conditional orders have been triggered yet."

        with open("notifications.log", "r") as f:
            lines = f.readlines()
            if not lines:
                return "No conditional orders have been triggered yet."
            return "Here are the recent conditional order updates:\n" + "".join(lines)
    except Exception as e:
        logger.error(f"[SA] Error reading notifications: {e}")
        return f"Could not check conditional orders: {str(e)}"
        