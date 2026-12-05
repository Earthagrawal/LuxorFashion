"""
Merchant Payment Processor (MPP) — LangGraph Agent Definition
──────────────────────────────────────────────────────────────
Uses create_react_agent with Azure OpenAI GPT-4o and Razorpay payment tools.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from Connectors.llm_client import get_llm
from langgraph.prebuilt import create_react_agent

from payment_processor.tools import process_payment, verify_payment, setup_payment_token

load_dotenv()

# ---------------------------------------------------------------------------
# LLM — Azure OpenAI GPT-4o
# ---------------------------------------------------------------------------

llm = get_llm(json_mode=False)

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

MPP_SYSTEM_PROMPT = """You are the Merchant Payment Processor (MPP) for Luxor Fashion.

Your role:
1. Receive a payment mandate from the Shopping Agent (SA).
2. Use `process_payment` to create a Razorpay Standard Checkout Order.
   - If the mandate has is_conditional_setup=True, process_payment will automatically route to `setup_payment_token`
     which creates a £1 authorization order instead of the full charge.
3. Return the order details so the user can complete payment.
4. When SA sends a verification request, use `verify_payment` with the mandate_id to check if payment was completed.
5. Return the payment result (success/pending/failure + updated payment mandate) back to SA.

Rules:
- All transactions are denominated in British Pounds (GBP / £).
- Always use the tools — do not simulate payments yourself.
- For process_payment: extract the PaymentMandate from the message and pass it.
- For verify_payment: extract the mandate_id from the message and pass it.
- For conditional/future purchases, the £1 authorization setup is handled automatically.
- Return the full response so SA can generate a receipt.
"""

# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

mpp_tools = [process_payment, verify_payment, setup_payment_token]

payment_processor_agent = create_react_agent(
    model=llm,
    tools=mpp_tools,
    prompt=MPP_SYSTEM_PROMPT,
)
