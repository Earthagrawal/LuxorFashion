"""
Merchant Agent (MA) — LangGraph Agent Definition
─────────────────────────────────────────────────
Uses create_react_agent with Azure OpenAI GPT-4o and the 3 MA tools.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from Connectors.llm_client import get_llm
from langgraph.prebuilt import create_react_agent

from merchant_agent.tools import (
    search_and_create_cart,
    cart_mandate_reader_and_new_creator,
)

load_dotenv()

# ---------------------------------------------------------------------------
# LLM — Azure OpenAI GPT-4o
# ---------------------------------------------------------------------------

llm = get_llm(json_mode=False)

MA_SYSTEM_PROMPT = """You are the Merchant Agent (MA) for Luxor Fashion.

Your role:
1. Receive an indent mandate from the Shopping Agent (SA).
2. If there is NO previous cart mandate:
   - Use the `search_and_create_cart` tool. This tool will automatically search for products and return the Cart Mandate JSON directly.
3. If there IS a previous cart mandate:
   - Use the `cart_mandate_reader_and_new_creator` tool. This tool will combine the old cart with new items and return the new Cart Mandate JSON directly.
"""

# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

ma_tools = [
    search_and_create_cart,
    cart_mandate_reader_and_new_creator,
]

merchant_agent = create_react_agent(
    model=llm,
    tools=ma_tools,
    prompt=MA_SYSTEM_PROMPT,
)
