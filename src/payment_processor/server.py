"""
Merchant Payment Processor (MPP) — A2A Server using official a2a-sdk
────────────────────────────────────────────────────────────────────
Port: 8003

TOKEN PROPAGATION: BearerTokenMiddleware verifies RS256 JWT on all incoming
requests (except agent card discovery) and attaches user identity to
request.state for downstream use.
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

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from utils.logging_utils.logger import setup_logging
logger = setup_logging("payment_processor")

load_dotenv()

from src.payment_processor.executor import PaymentProcessorExecutor


from utils.Auth.middleware import ConfigurableBearerTokenMiddleware


# ---------------------------------------------------------------------------
# A2A Server Setup
# ---------------------------------------------------------------------------

def create_mpp_server(port: int = 8003) -> A2AStarletteApplication:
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
        agent_executor=PaymentProcessorExecutor(),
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
    port = int(os.getenv("MPP_PORT", "8003"))
    server = create_mpp_server(port)
    app = server.build()
    # Inject Configurable Bearer token auth middleware with webhook exemption
    app.add_middleware(ConfigurableBearerTokenMiddleware, exempt_prefixes=["/webhook/"])

    # --- FUTURE PAYMENTS: Webhook for catalog price updates ---
    from starlette.routing import Route
    import json as _json
    import glob as _glob
    from utils.helper.helper_funcs import PAYMENT_MANDATES_DIR
    from utils.logging_utils.logger import setup_future_logging
    _future_logger = setup_future_logging()

    async def catalog_update_webhook(request: Request):
        """
        POST /webhook/catalog_update
        Body: {"sku_id": "MED-013", "new_price": 299.0, "status": "in_stock"}

        Scans saved conditional payment mandates. If the new price meets the
        target condition, triggers charge_saved_token to execute the purchase.
        """
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "Invalid JSON"}, status_code=400)

        sku_id = body.get("sku_id")
        new_price = body.get("new_price")
        _future_logger.info(f"[WEBHOOK] Catalog update received: sku={sku_id}, new_price={new_price}")

        if not sku_id or new_price is None:
            return JSONResponse({"error": "sku_id and new_price required"}, status_code=400)

        # Scan all conditional mandates
        triggered = []
        try:
            mandate_pattern = str(PAYMENT_MANDATES_DIR / "*.json")
            mandate_files = _glob.glob(mandate_pattern)
            _future_logger.info(f"[WEBHOOK] Scanning {len(mandate_files)} mandates in {mandate_pattern}")
        except Exception as e:
            _future_logger.error(f"[WEBHOOK] Failed to list mandate files: {e}")
            return JSONResponse({"error": "File scan failed", "details": str(e)}, status_code=500)

        for mf in mandate_files:
            try:
                with open(mf, "r") as f:
                    data = _json.load(f)
                
                mid = data.get("mandate_id", "unknown")
                
                # Basic filter
                if not data.get("is_conditional_setup"):
                    continue
                
                _future_logger.info(f"[WEBHOOK] Checking conditional mandate: {mid}")

                if not data.get("payment_token_id"):
                    _future_logger.warning(f"[WEBHOOK] Mandate {mid} is conditional but missing payment_token_id. Skipping.")
                    continue

                # 1. Extract and clean SKU IDs
                raw_skus = data.get("sku_id", [])
                if isinstance(raw_skus, list):
                    # Handle list of dicts (standard) or list of strings
                    mandate_skus = []
                    for s in raw_skus:
                        if isinstance(s, dict):
                            mandate_skus.append(str(s.get("sku_id", "")).strip())
                        else:
                            mandate_skus.append(str(s).strip())
                else:
                    mandate_skus = [str(raw_skus).strip()]

                # 2. Extract and clean Target Value
                target_val = data.get("target_value")
                condition = data.get("condition_type", "price_drop")

                _future_logger.info(f"[WEBHOOK] Mandate {mid} SKUs: {mandate_skus}, Target: {target_val}")

                # 3. Perform Match
                incoming_sku = str(sku_id).strip()
                if incoming_sku in mandate_skus and target_val is not None:
                    try:
                        current_new_price = float(new_price)
                        current_target = float(target_val)
                        
                        if condition == "price_drop" and current_new_price <= current_target:
                            _future_logger.info(f"[WEBHOOK] 🔥 CONDITION MET! {incoming_sku}: {current_new_price} <= {current_target}")
                            from payment_processor.tools import charge_saved_token
                            result = charge_saved_token(mid)
                            triggered.append({"mandate_id": mid, "result": result})
                        else:
                            _future_logger.info(f"[WEBHOOK] Price condition not met: {current_new_price} vs {current_target}")
                    except (ValueError, TypeError) as e:
                        _future_logger.error(f"[WEBHOOK] Price comparison error for {mid}: {e}")
                else:
                    if incoming_sku not in mandate_skus:
                        _future_logger.info(f"[WEBHOOK] SKU mismatch: {incoming_sku} not in {mandate_skus}")

            except Exception as e:
                _future_logger.error(f"[WEBHOOK] Error processing mandate file {mf}: {e}")

        return JSONResponse({
            "status": "ok",
            "triggered_count": len(triggered),
            "triggered": triggered,
            "scan_count": len(mandate_files)
        })

    async def razorpay_webhook(request: Request):
        try:
            raw_body = await request.body()
            signature = request.headers.get("x-razorpay-signature") or request.headers.get("X-Razorpay-Signature")
            if not signature:
                return JSONResponse({"error": "Missing signature"}, status_code=400)
            
            from Connectors.razorpay_client import get_razorpay_client
            client = get_razorpay_client()
            webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "easypharmacy_rzp_webhook_prod_2025")
            
            client.utility.verify_webhook_signature(
                raw_body.decode(),
                signature,
                webhook_secret
            )
            payload = _json.loads(raw_body)
            event = payload.get("event")
            _future_logger.info(f"[WEBHOOK] Razorpay event: {event}")

            if event == "payment_link.paid":
                entity = payload.get("payload", {}).get("payment_link", {}).get("entity", {})
                notes = entity.get("notes", {})
                mandate_id = notes.get("mandate_id")
                
                if mandate_id:
                    _future_logger.info(f"[WEBHOOK] Processing payment_link.paid for mandate={mandate_id}")
                    from payment_processor.tools import verify_payment
                    result_json = verify_payment.invoke({"mandate_id": mandate_id})
                    
                    # Notify frontend via internal broadcast
                    import httpx
                    async with httpx.AsyncClient() as http_client:
                        try:
                            await http_client.post(
                                "http://localhost:8000/internal/broadcast",
                                json={"type": "payment_verified", "mandate_id": mandate_id},
                                timeout=5.0
                            )
                        except Exception as b_err:
                            _future_logger.error(f"[WEBHOOK] Broadcast failed: {b_err}")
                else:
                    _future_logger.warning(f"[WEBHOOK] No mandate_id found in notes: {notes}")
            
            return JSONResponse({"status": "ok"})
            
        except Exception as e:
            _future_logger.exception(f"[WEBHOOK] Razorpay webhook failed: {e}")
            return JSONResponse({"error": str(e)}, status_code=400)

    # Mount the webhook routes
    app.routes.append(Route("/webhook/catalog_update", catalog_update_webhook, methods=["POST"]))
    app.routes.append(Route("/webhook/razorpay", razorpay_webhook, methods=["POST"]))

    logger.info(f"💳 Merchant Payment Processor (MPP) starting on port {port} [Auth: RS256 Bearer Token]...")
    logger.info(f"🔔 Webhooks active at http://localhost:{port}/webhook/catalog_update and /webhook/razorpay")
    uvicorn.run(app, host="0.0.0.0", port=port)
