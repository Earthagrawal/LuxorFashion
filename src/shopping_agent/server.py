"""
Shopping Agent (SA) — A2A Server using official a2a-sdk
───────────────────────────────────────────────────────
Port: 8001
Entry point for the entire system — MCP connects to this agent.
"""

from __future__ import annotations

import logging
import uvicorn
from dotenv import load_dotenv
import os
import json
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCard

from utils.logging_utils.logger import setup_logging
logger = setup_logging("shopping_agent")

load_dotenv()

from src.shopping_agent.executor import ShoppingAgentExecutor


# ---------------------------------------------------------------------------
# A2A Server Setup
# ---------------------------------------------------------------------------

def create_sa_server(port: int = 8001) -> A2AStarletteApplication:
    manifest_path = os.path.join(os.path.dirname(__file__), "agent.json")
    with open(manifest_path, "r") as f:
        manifest = json.load(f)

    # Inject dynamic environment variables
    manifest["url"] = f"http://localhost:{port}"
    manifest["icon_url"] = f"http://localhost:{port}/"
    if "supported_interfaces" not in manifest:
        manifest["supported_interfaces"] = [
            {
                "transport": "JSONRPC",
                "url": f"http://localhost:{port}",
            }
        ]

    agent_card = AgentCard(**manifest)

    request_handler = DefaultRequestHandler(
        agent_executor=ShoppingAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=request_handler,
    )

    return server


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    port = int(os.getenv("SA_PORT", "8001"))
    server = create_sa_server(port)
    logger.info(f"🛍️ Shopping Agent (SA) starting on port {port}...")
    uvicorn.run(server.build(), host="0.0.0.0", port=port)
