"""
Merchant Agent (MA) — A2A Server using official a2a-sdk
───────────────────────────────────────────────────────
Port: 8002
Uses A2AStarletteApplication, DefaultRequestHandler, InMemoryTaskStore

TOKEN PROPAGATION: BearerTokenMiddleware verifies RS256 JWT on all incoming
requests (except agent card discovery) and attaches user identity to
request.state for downstream use.
"""

from __future__ import annotations
import os
import json
import logging
import uvicorn
from dotenv import load_dotenv

from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCard

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from utils.logging_utils.logger import setup_logging
logger = setup_logging("merchant_agent")

load_dotenv()

from src.merchant_agent.executor import MerchantAgentExecutor


from utils.Auth.middleware import ConfigurableBearerTokenMiddleware


# ---------------------------------------------------------------------------
# A2A Server Setup
# ---------------------------------------------------------------------------

def create_ma_server(port: int = 8002) -> A2AStarletteApplication:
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
        agent_executor=MerchantAgentExecutor(),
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
    port = int(os.getenv("MA_PORT", "8002"))
    server = create_ma_server(port)
    app = server.build()
    # Inject Configurable Bearer token auth middleware
    app.add_middleware(ConfigurableBearerTokenMiddleware)
    logger.info(f"🏪 Merchant Agent (MA) starting on port {port} [Auth: RS256 Bearer Token]...")
    uvicorn.run(app, host="0.0.0.0", port=port)
