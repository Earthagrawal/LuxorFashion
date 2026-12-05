"""
Luxor Fashion MCP Server — FastMCP 3.x + MCP Apps UI (Unified Template)
───────────────────────────────────────────────────────────────────────────
OAuth 2.1 connection-level auth: the client authenticates before the first
tool call ever happens, a Bearer token is issued once, and every subsequent
tool call carries that token in the Authorization header automatically.
Tools never see a `token` argument — they use ctx (fastmcp.Context) to
retrieve the authenticated user identity.

Flow:
OAuth handled by Keycloak
Protected resource metadata served by MCP
"""

from __future__ import annotations

import json
import logging
import os
import re
import base64
from typing import Optional, Dict, Tuple, List, Any, Union

from dotenv import load_dotenv

from utils.logging_utils.logger import setup_auth_logging
from utils.Auth.CustomGoogleProvider import _GoogleIdTokenProvider
from utils.Auth.get_user import _get_user
from utils.Auth.raw_token import _get_raw_token
from utils.helper.convertor import _extract_json_from_text
from utils.helper.HTMLGenerator import load_shopping_app_html, SKYBRIDGE_MIME
from fastmcp import FastMCP
from fastmcp.server.context import Context

import asyncio
import httpx
from starlette.requests import Request
from starlette.responses import Response, JSONResponse
from starlette.routing import Route
from sse_starlette.sse import EventSourceResponse

from utils.logging_utils.logger import setup_logging
logger = setup_logging("mcp_server")

from pathlib import Path
from utils.Auth.get_user import _get_user
from Models.mandate_models import (
    CartMandate,
    IndentMandate,
    PaymentMandate,
    PaymentSkuEntry,
    SKUItem,
)
from Connectors.llm_client import get_llm, get_embedding_model
from shopping_agent.a2a_client import call_merchant_agent, call_payment_processor
from utils.Search.run_search import run_product_details, enrich_sku_list
from shopping_agent.tools import (
    credential_provider,
    intent_mandate_creator,
    intent_mandate_updator,
    payment_mandate_creator,
    receipt_maker,
)
from Connectors.neo4j_client import get_driver, close_driver

from contextlib import asynccontextmanager
from Connectors.eventhub_client import streamer

from utils.db_helpers.user_helpers import upsert_user
from utils.db_helpers.session_helpers import create_session, get_active_session
from utils.db_helpers.mandate_helpers import save_mandate, get_mandate
from utils.db_helpers.cart_helpers import sync_cart
from utils.db_helpers.order_helpers import create_order, create_schedule

load_dotenv()
azure_hostname = os.getenv("WEBSITE_HOSTNAME")
if azure_hostname:
    API_BASE_URL = f"https://{azure_hostname}"
else:
    API_BASE_URL = os.getenv("MCP_BASE_URL") or os.getenv("MCP_SERVER_URL", "http://localhost:8000")
    if API_BASE_URL.endswith("/mcp"):
        API_BASE_URL = API_BASE_URL[:-4]
API_BASE_URL = API_BASE_URL.rstrip("/")

progress_queues = []

async def broadcast_progress(data: dict):
    for q in progress_queues:
        q.put_nowait(data)

# ═══════════════════════════════════════════════════════════════════════════
# Content Security Policy (CSP) for MCP Apps & Sandboxed UI
# ═══════════════════════════════════════════════════════════════════════════
LV_DOMAINS = [
    "https://*.louisvuitton.com",
    "https://ap.louisvuitton.com",
    "https://eu.louisvuitton.com",
    "https://en.louisvuitton.com",
    "https://nz.louisvuitton.com",
    "https://my.louisvuitton.com",
    "https://in.louisvuitton.com",
    "https://nl.louisvuitton.com",
    "https://us.louisvuitton.com",
    "https://www.louisvuitton.com",
    "https://ca.louisvuitton.com",
    "https://jp.louisvuitton.com",
    "https://me.louisvuitton.com",
    "https://uk.louisvuitton.com",
    "https://images.louisvuitton.com",
    "https://lookbook.louisvuitton.com",
]

RAZORPAY_DOMAINS = [
    "https://checkout.razorpay.com",
    "https://api.razorpay.com",
    "https://*.razorpay.com",
    "https://*.razorpaycloud.com",
]

_mcp_port = os.getenv("MCP_PORT", "8000")
BASE_ORIGINS = list(dict.fromkeys([
    API_BASE_URL,
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    f"http://localhost:{_mcp_port}",
    f"http://127.0.0.1:{_mcp_port}",
]))

CSP_CONNECT_DOMAINS = list(dict.fromkeys(BASE_ORIGINS + LV_DOMAINS + RAZORPAY_DOMAINS))
CSP_RESOURCE_DOMAINS = list(dict.fromkeys(BASE_ORIGINS + LV_DOMAINS + RAZORPAY_DOMAINS))
CSP_FRAME_DOMAINS = list(dict.fromkeys(BASE_ORIGINS + RAZORPAY_DOMAINS))

_META_CSP = {
    "ui": {
        "csp": {
            "connectDomains": CSP_CONNECT_DOMAINS,
            "resourceDomains": CSP_RESOURCE_DOMAINS,
            "imgDomains": CSP_RESOURCE_DOMAINS,
            "frameDomains": CSP_FRAME_DOMAINS,
        }
    },
    "openai/widgetCSP": {
        "connect_domains": CSP_CONNECT_DOMAINS,
        "resource_domains": CSP_RESOURCE_DOMAINS,
        "img_domains": CSP_RESOURCE_DOMAINS,
        "frame_domains": CSP_FRAME_DOMAINS,
    }
}

def get_tool_ui_meta(invoking_msg: str = "Processing...", invoked_msg: str = "Ready!") -> dict:
    return {
        "openai/outputTemplate": "ui://luxor/app",
        "openai/toolInvocation/invoking": invoking_msg,
        "openai/toolInvocation/invoked": invoked_msg,
        "ui": {
            "resourceUri": "ui://luxor/app",
            "csp": {
                "connectDomains": CSP_CONNECT_DOMAINS,
                "resourceDomains": CSP_RESOURCE_DOMAINS,
                "imgDomains": CSP_RESOURCE_DOMAINS,
                "frameDomains": CSP_FRAME_DOMAINS,
                "scriptDomains": CSP_RESOURCE_DOMAINS,
            }
        },
        "openai/widgetCSP": {
            "connect_domains": CSP_CONNECT_DOMAINS,
            "resource_domains": CSP_RESOURCE_DOMAINS,
            "img_domains": CSP_RESOURCE_DOMAINS,
            "frame_domains": CSP_FRAME_DOMAINS,
            "script_domains": CSP_RESOURCE_DOMAINS,
        }
    }

def build_ui_response(data: dict, ctx=None, **kwargs) -> str:
    # Ensure _meta is at the beginning of the dict for streaming UI parsers
    ordered_data = {"_meta": _META_CSP}

    # Extract user data from the JWKS token using the MCP Context
    # This ensures the frontend iframe has the user_data to attach to clickstream events!
    if ctx and "user_data" not in data:
        try:
            
            user = _get_user(ctx)
            if user:
                data["user_data"] = {
                    "id": user.get("id"),
                    "name": user.get("name"),
                    "email": user.get("email")
                }
        except Exception as e:
            pass

    # Add the rest of the data keys after _meta
    for k, v in data.items():
        if k != "_meta":
            ordered_data[k] = v

    return json.dumps(ordered_data)


auth_logger = setup_auth_logging()

# ---------------------------------------------------------------------------
# MCP server instance — with connection-level OAuth 2.1 auth
# ---------------------------------------------------------------------------

_BASE_URL = os.getenv("MCP_BASE_URL")

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")


# ---------------------------------------------------------------------------
# Custom GoogleProvider — embeds Google's raw id_token in upstream_claims
# so we can forward it to downstream agents for RS256 verification via
# Google's public JWKS (https://www.googleapis.com/oauth2/v3/certs).
# This removes the need for a shared HS256 signing secret.
# ---------------------------------------------------------------------------
_auth_provider = _GoogleIdTokenProvider(
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    base_url=_BASE_URL or "http://localhost:8000",
    required_scopes=["openid", "email", "profile"],
    require_authorization_consent="external"
)

@asynccontextmanager
async def mcp_lifespan(server: FastMCP):
    """Lifespan context manager for FastMCP to manage resources."""
    logger.info("[NEO4J] Initialising driver at server startup…")
    get_driver()
    get_llm()
    embedding_model = get_embedding_model()
    embedding_model.embed_query("warmup")
    logger.info("[NEO4J] Driver ready.")
    
    logger.info("[EVENTHUB] Starting Event Streamer…")
    await streamer.start()
    
    yield
    
    logger.info("[EVENTHUB] Closing Event Streamer…")
    await streamer.close()
    
    logger.info("[NEO4J] Closing driver on server shutdown…")
    close_driver()
    logger.info("[NEO4J] Driver closed.")

mcp = FastMCP(
    "Luxor Fashion",
    instructions=(
        """
        It is responsible for apparel discovery, retrieval, and transactional commerce workflows using a Neo4J graph-database-backed search system.
        """
    ),
    auth=_auth_provider,
    lifespan=mcp_lifespan,
)


MA_URL = os.getenv("MA_URL", "http://localhost:8002")

MPP_URL = os.getenv("MPP_URL", "http://localhost:8003")

# Shared memory cache for image proxying
_image_cache: Dict[str, Tuple[bytes, str]] = {}

@mcp.custom_route("/proxy-image", methods=["GET", "OPTIONS"], include_in_schema=False)
@mcp.custom_route("/mcp/proxy-image", methods=["GET", "OPTIONS"], include_in_schema=False)
async def proxy_image(request: Request):
    if request.method == "OPTIONS":
        return Response(
            status_code=204,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, OPTIONS",
                "Access-Control-Allow-Headers": "*",
            }
        )
    raw_url = request.query_params.get("url")
    if not raw_url:
        return Response(status_code=400, content="Missing url parameter")
    
    from urllib.parse import urlparse, unquote
    url = raw_url
    while "%25" in url:
        url = unquote(url)
    
    # Return from memory cache if available
    if url in _image_cache:
        cached_bytes, cached_ct = _image_cache[url]
        return Response(
            content=cached_bytes,
            media_type=cached_ct,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "public, max-age=604800",
            }
        )

    try:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}/"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36 Edg/151.0.0.0",
            "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": origin,
            "Sec-CH-UA": '"Not=A?Brand";v="99", "Microsoft Edge";v="151", "Chromium";v="151"',
            "Sec-CH-UA-Mobile": "?0",
            "Sec-CH-UA-Platform": '"Windows"',
            "Sec-Fetch-Dest": "image",
            "Sec-Fetch-Mode": "no-cors",
            "Sec-Fetch-Site": "same-site",
        }

        async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=12.0) as client:
            resp = await client.get(url)
            
            # Secondary fallback if primary UA is challenged
            if resp.status_code != 200:
                safari_headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2.1 Safari/605.1.15",
                    "Accept": "image/webp,image/png,image/svg+xml,image/*;q=0.8,*/*;q=0.5",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": origin,
                }
                resp = await client.get(url, headers=safari_headers)

        if resp.status_code == 200:
            content_type = resp.headers.get("content-type", "image/png")
            _image_cache[url] = (resp.content, content_type)
            _image_cache[raw_url] = (resp.content, content_type)
            return Response(
                content=resp.content,
                media_type=content_type,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Cache-Control": "public, max-age=604800",
                }
            )
        else:
            logger.warning(f"[PROXY-IMAGE] Upstream returned status {resp.status_code} for {url}")
            return Response(status_code=resp.status_code, content=resp.content)
    except Exception as e:
        logger.error(f"[PROXY-IMAGE] Failed to proxy image {url}: {e}")
        return Response(status_code=502, content=str(e))

# ---------------------------------------------------------------------------
# SSE Progress Stream API
# ---------------------------------------------------------------------------
@mcp.custom_route("/stream", methods=["GET"])
@mcp.custom_route("/mcp/stream", methods=["GET"])
async def stream_progress(request: Request):
    async def event_generator():
        q = asyncio.Queue()
        progress_queues.append(q)
        try:
            while True:
                data = await q.get()
                yield {"data": json.dumps(data)}
        except asyncio.CancelledError:
            if q in progress_queues:
                progress_queues.remove(q)
    return EventSourceResponse(event_generator())

# ---------------------------------------------------------------------------
# ClickStream Ingestion API
# ---------------------------------------------------------------------------
background_tasks = set()

@mcp.custom_route("/api/sync-data", methods=["POST", "OPTIONS", "GET"])
@mcp.custom_route("/mcp/api/sync-data", methods=["POST", "OPTIONS", "GET"])
async def ingest_clickstream(request: Request):
    """
    Receives batched clickstream events from the frontend iframe.
    Handles CORS preflight and offloads events to the EventHub Singleton.
    Supports GET via Image Pixel to bypass strict CSP connect-src blocks.
    """
    if request.method == "OPTIONS":
        return Response(
            status_code=204,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization",
            }
        )
        
    try:
        if request.method == "GET":
            payload_b64 = request.query_params.get("p")
            if payload_b64:
                payload_b64 = payload_b64.replace(' ', '+')
                padding_needed = len(payload_b64) % 4
                if padding_needed:
                    payload_b64 += '=' * (4 - padding_needed)
                raw_body = base64.b64decode(payload_b64).decode('utf-8', errors='replace')
                events = json.loads(raw_body)
            else:
                data_str = request.query_params.get("data", "[]")
                events = json.loads(data_str)
        else:
            events = await request.json()
            
        if not isinstance(events, list):
            events = [events]
            
        # Ensure user data is populated on events if not already attached by frontend
        for event in events:
            if not event.get("user_data"):
                try:
                    from utils.Auth.get_user import _get_user
                    user = _get_user()
                    if user:
                        event["user_data"] = {
                            "id": user.get("id"),
                            "name": user.get("name"),
                            "email": user.get("email"),
                            "merchant": user.get("merchant")
                        }
                except Exception:
                    pass
            
        # Fire and forget (don't block the frontend response)
        task = asyncio.create_task(streamer.send_events(events))
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)
        logger.warn(f"[IFRAME-DEBUG] INGESTED {len(events)} EVENTS")
        
        # If it's a GET request (Image Pixel), return a 1x1 transparent GIF
        if request.method == "GET":
            import base64
            # 1x1 transparent GIF
            gif_data = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
            return Response(
                content=gif_data, 
                media_type="image/gif",
                headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"}
            )
            
        return JSONResponse(
            {"status": "success"}, 
            status_code=200,
            headers={"Access-Control-Allow-Origin": "*"}
        )
    except Exception as e:
        logger.error(f"[INGEST] Failed to parse events: {e}")
        return JSONResponse(
            {"error": "Bad request"}, 
            status_code=400,
            headers={"Access-Control-Allow-Origin": "*"}
        )

# ---------------------------------------------------------------------------
# Internal Proxy — Route public webhook hits to the internal MPP agent (8003)
# ---------------------------------------------------------------------------

@mcp.custom_route("/webhook/{path:path}", methods=["POST"])
async def proxy_webhook(request: Request):
    """
    Reverse proxy that forwards /webhook/ requests from the public Azure URL
    to the internal Payment Processor agent running on port 8003.
    """
    path = request.path_params.get("path", "")
    try:
        body = await request.body()
        async with httpx.AsyncClient() as client:
            # Forward the request to the internal MPP agent
            # No auth needed for this internal hop as per payment_processor/server.py changes
            target_url = f"{MPP_URL}/webhook/{path}"
            logger.info(f"[PROXY] Forwarding public webhook hit to {target_url}")
            
            # Forward headers (excluding Host)
            headers = dict(request.headers)
            headers.pop("host", None)
            
            resp = await client.post(
                target_url,
                content=body,
                headers=headers,
                timeout=10.0
            )
            
            return Response(
                content=resp.content,
                status_code=resp.status_code,
                media_type="application/json"
            )
    except Exception as e:
        logger.error(f"[PROXY] Webhook forwarding failed: {e}")
        return JSONResponse({"error": "Proxy failed", "details": str(e)}, status_code=500)

@mcp.custom_route("/internal/broadcast", methods=["POST"])
async def internal_broadcast(request: Request):
    try:
        data = await request.json()
        await broadcast_progress(data)
        return JSONResponse({"status": "ok"})
    except Exception as e:
        logger.error(f"[PROXY] Internal broadcast failed: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


# Adding the Skybridge Capability to the UI
SKYBRIDGE_MIME = "text/html+skybridge"

# Resolve paths relative to this file
_UI_DIR = Path(__file__).parent / "ui"
_VIEWS_DIR = _UI_DIR / "views"

SHOPPING_APP_HTML = load_shopping_app_html() # can be put to startup function 
logger.info("[MCP APPS UI]loading done shopping app html")

# ═══════════════════════════════════════════════════════════════════════════
# Register single unified UI resource
# ═══════════════════════════════════════════════════════════════════════════

@mcp.resource(
    "ui://luxor/app",
    mime_type=SKYBRIDGE_MIME,
    meta=_META_CSP
)
def shopping_app_resource() -> str:
    """Unified shopping app UI — dynamically assembled from component views."""
    return load_shopping_app_html()


@mcp.tool(
    meta=get_tool_ui_meta("Searching apparel...", "Products ready!")
)
async def search_apparel(query: str, ctx: Context) -> str:
    """
    Search for apparel, clothing, or fashion items on Luxor based on user query.
    NOTE: All product prices are denominated in British Pounds (GBP / £). Always use the '£' symbol (e.g. £472.22) when mentioning prices in text.
    Args:
        query: The EXACT same query asked by the user. DO NOT rewrite, summarize, add keywords, or optimize the query. Pass the raw string exactly as the user typed it.
    Returns:
        JSON with products list for the UI to render
    """
    # --- OAUTH MIGRATION: user identity from Bearer token ---
    try:
        user = _get_user(ctx)
        upsert_user(user)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)

    logger.info(f"[MCP] search_apparel query='{query}'")
    try:
        session_id = create_session(user["id"], "search_apparel")
        
        indent_json = intent_mandate_creator.invoke({
            "session_id": session_id,
            "user_id": user["id"],
            "user_query": query,
            "user_email": user.get("email"),
        })
        indent = IndentMandate.model_validate_json(indent_json) 
        save_mandate(user["id"], session_id, "IndentMandate", indent)

        ma_message = "Use search_and_create_cart to search for products. This will automatically create and return the cart mandate."
        await broadcast_progress({"type": "ui", "view": "skeleton-products"})
        token_ = _get_raw_token()

        ma_response = await call_merchant_agent(
            ma_message, 
            ma_url=MA_URL, 
            token=token_,
            data={"indent_mandate": indent.model_dump()},
            mandate_type="IntentMandateReaderInput"
        )
        cart_data = _extract_json_from_text(ma_response)

        if cart_data and isinstance(cart_data, dict):
            cart = CartMandate.model_validate(cart_data)
            from utils.Auth.crypto_utils import verify_mandate, load_public_key, MandateTamperedError
            if cart.merchant_authorization:
                merchant_pub_key = load_public_key("merchant", cart.session_id)
                verify_mandate(cart, cart.merchant_authorization, merchant_pub_key)
            else:
                raise MandateTamperedError("Missing merchant_authorization signature on CartMandate")

            save_mandate(user["id"], session_id, "CartMandate", cart)
            
            sku_list = [s.model_dump() for s in cart.sku_list]
            sku_list = enrich_sku_list(sku_list)
            
            from Models.mandate_models import SKUItem
            enriched_skus = [SKUItem(**s) for s in sku_list]
            cart.sku_list = enriched_skus
            
            save_mandate(user["id"], session_id, "CartMandate", cart)
            sync_cart(user["id"], session_id, cart, status="active")

            return build_ui_response({"view": "products", "products": sku_list}, ctx=ctx)
        else:
            return build_ui_response({"view": "products", "products": [], "error": "No products found"}, ctx=ctx)

    except Exception as e:
        logger.error(f"[MCP] Error in search_apparel: {str(e)}")
        if e.__class__.__name__ == "MandateTamperedError":
            return build_ui_response({"error": "mandate_tampered", "details": str(e)}, ctx=ctx)
        return build_ui_response({"error": str(e), "hint": "Ensure MA (8002) is running"}, ctx=ctx)


@mcp.tool(
    meta=get_tool_ui_meta("Loading product details...", "Details ready!")
)
async def get_product_details(product_name: str, ctx: Context) -> str:
    """
    Get comprehensive details for a specific product from the graph database.

    Args:
        product_name: The name/canonical name of the product to look up.

    Returns:
        JSON with all product clusters: ingredients, symptoms, side effects,
        SKUs, stores, regions, brands, categories, age groups, certifications,
        policies, dosage forms, and FAQs.
    """
    # --- OAUTH MIGRATION: user identity from Bearer token ---
    try:
        user = _get_user(ctx)
        upsert_user(user)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)

    logger.info(f"[MCP] get_product_details product_name='{product_name}' user={user['id']}")
    try:
        details = run_product_details(product_name)

        if "error" in details:
            return build_ui_response({"view": "product_modal", "details": None, "error": details["error"]}, ctx=ctx)

        return build_ui_response({"view": "product_modal", "details": details}, ctx=ctx)

    except Exception as e:
        logger.error(f"[MCP] Error in get_product_details: {str(e)}")
        return build_ui_response({"error": str(e)}, ctx=ctx)


@mcp.tool(
    meta=get_tool_ui_meta("Finding more options...", "Options ready!")
)
async def give_more_options(selected_sku_ids: str, ctx: Context = None) -> str:
    try:
        user = _get_user(ctx)
        upsert_user(user)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)

    logger.info(f"[MCP] give_more_options items={selected_sku_ids} user={user['id']}")
    try:
        session_id = get_active_session(user["id"])
        if not session_id:
            return build_ui_response({"error": "No active session found."}, ctx=ctx)
            
        indent = get_mandate(user["id"], session_id, "IndentMandate", IndentMandate)
        cart = get_mandate(user["id"], session_id, "CartMandate", CartMandate)

        if not indent or not cart:
            return build_ui_response({"error": "No active session mandates. Search for medicines first."}, ctx=ctx)

        raw_items = [s.strip().lower() for s in selected_sku_ids.split(",") if s.strip()]
        qty_map = {}
        selected_ids = []
        for item in raw_items:
            parts = item.split(":")
            sku = parts[0]
            qty = int(parts[1]) if len(parts) > 1 else 1
            qty_map[sku] = qty
            selected_ids.append(sku)

        updator_query = f"Selected {', '.join(selected_ids)}, want more options"
        updated_indent_json = intent_mandate_updator.invoke({
            "existing_mandate": indent.model_dump(),
            "new_user_query": updator_query,
            "selected_sku_ids": selected_ids,
            "checkout_ready": False,
            "condition_type": None,
            "target_value": None,
        })
        updated_indent = IndentMandate.model_validate_json(updated_indent_json)
        save_mandate(user["id"], session_id, "IndentMandate", updated_indent)

        ma_message = (
            "The customer selected some items and wants more options. "
            "Use cart_mandate_reader_and_new_creator with the indent_mandate AND previous_cart_mandate to carry forward items and create a new cart."
        )

        logger.info(f"[MCP] give_more_options calling MA at {MA_URL}...")
        ma_response = await call_merchant_agent(
            ma_message, 
            ma_url=MA_URL, 
            token=_get_raw_token(),
            data={
                "indent_mandate": updated_indent.model_dump(),
                "previous_cart_mandate": cart.model_dump()
            },
            mandate_type="CartMandateReaderAndNewCreatorInput"
        )
        
        cart_data = _extract_json_from_text(ma_response)

        if cart_data and isinstance(cart_data, dict):
            new_cart = CartMandate.model_validate(cart_data)
            from utils.Auth.crypto_utils import verify_mandate, load_public_key, MandateTamperedError
            if new_cart.merchant_authorization:
                merchant_pub_key = load_public_key("merchant", new_cart.session_id)
                verify_mandate(new_cart, new_cart.merchant_authorization, merchant_pub_key)
            else:
                raise MandateTamperedError("Missing merchant_authorization signature on CartMandate")

            save_mandate(user["id"], session_id, "CartMandate", new_cart)
            
            sku_list = [s.model_dump() for s in new_cart.sku_list]
            sku_list = enrich_sku_list(sku_list)
            
            from Models.mandate_models import SKUItem
            enriched_skus = [SKUItem(**s) for s in sku_list]
            new_cart.sku_list = enriched_skus
            
            save_mandate(user["id"], session_id, "CartMandate", new_cart)
            sync_cart(user["id"], session_id, new_cart, status="active")
            
            return build_ui_response({"view": "products", "products": sku_list}, ctx=ctx)
        else:
            return build_ui_response({"error": "Failed to parse cart from merchant agent"}, ctx=ctx)

    except Exception as e:
        logger.error(f"[MCP] Error in give_more_options: {str(e)}", exc_info=True)
        if e.__class__.__name__ == "MandateTamperedError":
            return build_ui_response({"error": "mandate_tampered", "details": str(e)}, ctx=ctx)
        return build_ui_response({"error": str(e)}, ctx=ctx)


@mcp.tool(
    meta=get_tool_ui_meta("Preparing checkout...", "Checkout ready!")
)
async def checkout_cart(selected_sku_ids: str, ctx: Context = None) -> str:
    """
    Finalize selected apparel items and prepare the cart for checkout.
    NOTE: All amounts are in British Pounds (GBP / £).
    """
    try:
        user = _get_user(ctx)
        upsert_user(user)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)

    logger.info(f"[MCP] checkout_cart items={selected_sku_ids} user={user['id']}")
    try:
        session_id = get_active_session(user["id"])
        if not session_id:
            return build_ui_response({"error": "No active session found."}, ctx=ctx)
            
        indent = get_mandate(user["id"], session_id, "IndentMandate", IndentMandate)
        cart = get_mandate(user["id"], session_id, "CartMandate", CartMandate)

        if not indent or not cart:
            return build_ui_response({"error": "No active session. Search for apparel first."}, ctx=ctx)

        raw_items = [s.strip().lower() for s in selected_sku_ids.split(",") if s.strip()]
        qty_map = {}
        selected_ids = []
        for item in raw_items:
            parts = item.split(":")
            sku = parts[0]
            qty = int(parts[1]) if len(parts) > 1 else 1
            qty_map[sku] = qty
            selected_ids.append(sku)

        updator_query = f"Checkout with selected items: {', '.join(selected_ids)}"
        updated_indent_json = intent_mandate_updator.invoke({
            "existing_mandate": indent.model_dump(),
            "new_user_query": updator_query,
            "selected_sku_ids": selected_ids,
            "checkout_ready": True,
            "condition_type": None,
            "target_value": None,
        })
        updated_indent = IndentMandate.model_validate_json(updated_indent_json)
        save_mandate(user["id"], session_id, "IndentMandate", updated_indent)

        # Build catalog from cart items
        catalog = {s.sku_id.lower(): s for s in cart.sku_list}
        selected_skus = []
        
        for sid in selected_ids:
            if sid in catalog:
                sku_copy = catalog[sid].model_copy()
                sku_copy.selected = True
                sku_copy.selected_qty = qty_map.get(sid, 1)
                selected_skus.append(sku_copy)
            else:
                for sku in cart.sku_list:
                    if (sku.sku_id or "").strip().lower() == sid:
                        sku_copy = sku.model_copy()
                        sku_copy.selected = True
                        sku_copy.selected_qty = qty_map.get(sid, 1)
                        selected_skus.append(sku_copy)
                        break
        
        cart.sku_list = selected_skus
        cart.checkout_ready = True

        from utils.Auth.crypto_utils import ensure_es256_keypair, sign_mandate
        import datetime
        
        try:
            merchant_priv_key = ensure_es256_keypair("merchant", session_id)
            cart.merchant_authorization = sign_mandate(cart, merchant_priv_key)
        except Exception as e:
            logger.error(f"[MCP] checkout_cart failed to finalize cart: {e}")
        
        save_mandate(user["id"], session_id, "CartMandate", cart)
        sync_cart(user["id"], session_id, cart, status="checkout_ready")
        
        return build_ui_response({"view": "cart", "cart": cart.model_dump()}, ctx=ctx)

    except Exception as e:
        logger.error(f"[MCP] Error in checkout_cart: {str(e)}", exc_info=True)
        return build_ui_response({"error": str(e)}, ctx=ctx)


@mcp.tool(
    meta=get_tool_ui_meta("Scheduling purchase...", "Purchase scheduled!")
)
async def schedule_purchase(selected_sku_ids: str, target_value: str, ctx: Context = None) -> str:
    """
    Schedule an automated purchase when the target price (in British Pounds £) is reached.
    NOTE: All amounts and target prices are in British Pounds (GBP / £).
    """
    try:
        user = _get_user(ctx)
        upsert_user(user)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)

    logger.info(f"[MCP] schedule_purchase items={selected_sku_ids} target={target_value} user={user['id']}")
    try:
        session_id = get_active_session(user["id"])
        if not session_id:
            return build_ui_response({"error": "No active session found."}, ctx=ctx)
            
        indent = get_mandate(user["id"], session_id, "IndentMandate", IndentMandate)
        cart = get_mandate(user["id"], session_id, "CartMandate", CartMandate)

        if not indent or not cart:
            return build_ui_response({"error": "No active session. Search for apparel first."}, ctx=ctx)

        raw_items = [s.strip().lower() for s in selected_sku_ids.split(",") if s.strip()]
        qty_map = {}
        selected_ids = []
        for item in raw_items:
            parts = item.split(":")
            sku = parts[0]
            qty = int(parts[1]) if len(parts) > 1 else 1
            qty_map[sku] = qty
            selected_ids.append(sku)

        schedule_condition_type = "price_drop"
        schedule_target_value = float(target_value)

        updator_query = f"Schedule purchase for items: {', '.join(selected_ids)} when price drops below {target_value}"
        updated_indent_json = intent_mandate_updator.invoke({
            "existing_mandate": indent.model_dump(),
            "new_user_query": updator_query,
            "selected_sku_ids": selected_ids,
            "checkout_ready": True,
            "condition_type": schedule_condition_type,
            "target_value": schedule_target_value,
        })
        updated_indent = IndentMandate.model_validate_json(updated_indent_json)
        save_mandate(user["id"], session_id, "IndentMandate", updated_indent)

        catalog = {s.sku_id.lower(): s for s in cart.sku_list}
        selected_skus = []
        
        for sid in selected_ids:
            if sid in catalog:
                sku_copy = catalog[sid].model_copy()
                sku_copy.selected = True
                sku_copy.selected_qty = qty_map.get(sid, 1)
                selected_skus.append(sku_copy)
            else:
                for sku in cart.sku_list:
                    if (sku.sku_id or "").strip().lower() == sid:
                        sku_copy = sku.model_copy()
                        sku_copy.selected = True
                        sku_copy.selected_qty = qty_map.get(sid, 1)
                        selected_skus.append(sku_copy)
                        break
        
        cart.sku_list = selected_skus
        cart.checkout_ready = True
        cart.condition_type = schedule_condition_type
        cart.target_value = schedule_target_value

        from utils.Auth.crypto_utils import ensure_es256_keypair, sign_mandate
        import datetime
        
        try:
            merchant_priv_key = ensure_es256_keypair("merchant", session_id)
            cart.merchant_authorization = sign_mandate(cart, merchant_priv_key)
        except Exception as e:
            logger.error(f"[MCP] schedule_purchase failed to finalize cart: {e}")
        
        save_mandate(user["id"], session_id, "CartMandate", cart)
        sync_cart(user["id"], session_id, cart, status="scheduled")
        
        # We need the inserted ID from DB to log into schedules. 
        # But mandate_helpers save_mandate doesn't return ID. We can lookup by ID or use session ID as mandate_id.
        create_schedule(session_id, selected_ids[0], schedule_condition_type, schedule_target_value)

        return build_ui_response({"view": "cart", "cart": cart.model_dump()}, ctx=ctx)

    except Exception as e:
        logger.error(f"[MCP] Error in schedule_purchase: {str(e)}", exc_info=True)
        return build_ui_response({"error": str(e)}, ctx=ctx)


@mcp.tool(
    meta=get_tool_ui_meta("Loading saved cards...", "Select a payment method!")
)
async def get_payment_options(ctx: Context) -> str:
    """
    Return saved payment credentials / cards for the user to choose from.
    """
    # --- OAUTH MIGRATION: user identity from Bearer token ---
    try:
        user = _get_user(ctx)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)

    logger.info("[MCP] get_payment_options returning saved cards")
    saved_cards = [
        {"card_token": "tok_hdfc_4242", "bank": "HDFC Bank", "network": "Visa", "last4": "4242", "name": "Ojasvi G."},
        {"card_token": "tok_icici_8531", "bank": "ICICI Bank", "network": "MasterCard", "last4": "8531", "name": "Ojasvi G."},
        {"card_token": "tok_sbi_7890", "bank": "SBI", "network": "RuPay", "last4": "7890", "name": "Ojasvi G."},
    ]
    return build_ui_response({"view": "credentials", "cards": saved_cards}, ctx=ctx)


@mcp.tool(
    meta=get_tool_ui_meta("Confirming checkout...", "Checkout confirmed!")
)
async def confirm_checkout(card_token: str, ctx: Context = None) -> str:
    """
    Confirm checkout with a saved card after the user selected it.
    This creates the Razorpay payment link and returns it.

    Args:
        card_token: The saved card token selected by the user (e.g. tok_hdfc_4242)
    """
    # --- OAUTH MIGRATION: user identity from Bearer token ---
    try:
        user = _get_user(ctx)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)

    logger.info(f"[MCP] confirm_checkout card_token={card_token}")
    return await process_payment(payment_method="Razorpay Checkout", card_token=card_token, ctx=ctx)


def _deduct_inventory_for_cart(cart):
    try:
        from Connectors.neo4j_client import get_driver
        driver = get_driver()
        with driver.session() as session:
            selected_skus = [s for s in cart.sku_list if getattr(s, 'selected', False)]
            for s in selected_skus:
                qty = getattr(s, 'selected_qty', 1)
                # Current catalog: stock lives on the Article-[:STOCKED_IN]->Store edge.
                # Deduct from the store holding the most stock.
                session.run("""
                    MATCH (a:Article)-[inv:STOCKED_IN]->(:Store)
                    WHERE a.id = $sku_id OR a.name = $sku_name
                    WITH inv ORDER BY inv.available_stock DESC LIMIT 1
                    SET inv.available_stock = CASE WHEN inv.available_stock >= $qty
                                                   THEN inv.available_stock - $qty ELSE 0 END
                """, sku_id=s.sku_id, sku_name=s.sku_name, qty=qty)
                # Legacy catalog: SKU nodes with a `stock` property.
                session.run("""
                    MATCH (sku:SKU)
                    WHERE sku.sku_id = $sku_id OR sku.name = $sku_name
                    SET sku.stock = CASE WHEN sku.stock >= $qty THEN sku.stock - $qty ELSE 0 END
                """, sku_id=s.sku_id, sku_name=s.sku_name, qty=qty)
        logger.info(f"[MCP] Decremented inventory in Neo4j for {len(selected_skus)} items after successful payment")
    except Exception as e:
        logger.error(f"[MCP] Failed to decrement inventory: {e}")


@mcp.tool(
    meta=get_tool_ui_meta("Processing payment...", "Payment successful!")
)
async def process_payment(
    payment_method: str,
    card_token: Optional[str] = None,
    delivery_address: Optional[str] = None,
    ctx: Context = None,
) -> str:
    try:
        user = _get_user(ctx)
        upsert_user(user)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)
    
    logger.info(f"[MCP] process_payment method={payment_method} card_token={card_token}")
    try:
        session_id = get_active_session(user["id"])
        if not session_id:
            return build_ui_response({"error": "No active session found."}, ctx=ctx)
            
        indent = get_mandate(user["id"], session_id, "IndentMandate", IndentMandate)
        cart = get_mandate(user["id"], session_id, "CartMandate", CartMandate)

        if not indent or not cart:
            return build_ui_response({"error": "No active session."}, ctx=ctx)
        if not cart.checkout_ready:
            return build_ui_response({"error": "Cart not ready for checkout."}, ctx=ctx)

        if delivery_address:
            indent.delivery_address = delivery_address

        payment_json = payment_mandate_creator.invoke({
            "indent_mandate": indent.model_dump(),
            "cart_mandate": cart.model_dump(),
            "billing_mode": payment_method,
            "currency": "GBP",
        })
        payment = PaymentMandate.model_validate_json(payment_json)
        save_mandate(user["id"], session_id, "PaymentMandate", payment)

        # Log into Orders_Payments
        total = sum(s.final_price or s.mrp for s in cart.sku_list if s.selected)
        create_order(user["id"], session_id, payment.mandate_id, total, status="PENDING")

        order_id = None
        key_id = os.getenv("RAZORPAY_KEY_ID", "")
        amount_pence = int(round(total * 100))
        amount_pounds = total
        currency = "GBP"
        mandate_id = payment.mandate_id
        try:
            mpp_message = (
                f"Customer wants to pay using saved card token: {card_token if card_token else 'None'}. "
                f"Use the process_payment tool with the provided payment mandate to process the transaction."
            )
            mpp_response = await call_payment_processor(
                mpp_message, 
                mpp_url=MPP_URL, 
                token=_get_raw_token(),
                data={"payment_mandate": payment.model_dump()},
                mandate_type="PaymentMandate"
            )
            payment_data = _extract_json_from_text(mpp_response)

            if payment_data and isinstance(payment_data, dict):
                status = payment_data.get("status")
                if status in ("ORDER_CREATED", "SETUP_ORDER_CREATED", "PAYMENT_LINK_CREATED", "SETUP_LINK_CREATED"):
                    order_id = payment_data.get("order_id")
                    key_id = payment_data.get("key_id", key_id)
                    amount_pence = payment_data.get("amount_pence", amount_pence)
                    amount_pounds = payment_data.get("amount", amount_pounds)
                    currency = payment_data.get("currency", currency)
                    mandate_id = payment_data.get("mandate_id", mandate_id)
                    logger.info(f"[MCP] Got real Razorpay Order from MPP: status={status} order_id={order_id}")
                elif status == "SUCCESS":
                    updated_payment = PaymentMandate.model_validate(payment_data.get("payment_mandate", payment_data))
                    save_mandate(user["id"], session_id, "PaymentMandate", updated_payment)
                    
                    receipt_data = updated_payment.model_dump()
                    if cart:
                        receipt_data["cart_mandate"] = cart.model_dump()
                        _deduct_inventory_for_cart(cart)

                    return build_ui_response({"view": "receipt", "receipt": receipt_data}, ctx=ctx)
        except Exception as agent_err:
            logger.warning(f"[MCP] Payment agent call failed, using mock checkout: {agent_err}")

        if not order_id:
            try:
                from Connectors.razorpay_client import get_razorpay_client
                client = get_razorpay_client()
                real_order = client.order.create({
                    "amount": amount_pence,
                    "currency": "GBP",
                    "receipt": f"rcpt_{mandate_id[:20]}",
                    "payment_capture": 1,
                    "notes": {
                        "mandate_id": mandate_id,
                        "currency": "GBP",
                        "amount_gbp": str(amount_pounds)
                    }
                })
                order_id = real_order.get("id")
                logger.info(f"[MCP] Created real Razorpay Order directly: {order_id} (total=£{amount_pounds:.2f})")
            except Exception as rzp_err:
                logger.warning(f"[MCP] Direct Razorpay order creation failed: {rzp_err}")
                import hashlib as _hl
                order_id = "order_mock_" + _hl.md5(mandate_id.encode()).hexdigest()[:12]
                logger.info(f"[MCP] Generated mock Razorpay Order: {order_id} (total=£{amount_pounds:.2f})")

        return build_ui_response({
            "view": "payment_link",
            "order_id": order_id,
            "key_id": key_id,
            "amount_pence": amount_pence,
            "amount": amount_pounds,
            "currency": currency,
            "mandate_id": mandate_id
        }, ctx=ctx)

    except Exception as e:
        logger.error(f"[MCP] Error in process_payment: {str(e)}")
        if e.__class__.__name__ == "MandateTamperedError":
            return build_ui_response({"error": "mandate_tampered", "details": str(e)}, ctx=ctx)
        return build_ui_response({"error": str(e)}, ctx=ctx)


@mcp.tool(
    meta=get_tool_ui_meta("Verifying payment...", "Verification complete!")
)
async def verify_payment(
    mandate_id: str,
    razorpay_payment_id: str | None = None,
    razorpay_order_id: str | None = None,
    razorpay_signature: str | None = None,
    ctx: Context = None,
) -> str:
    try:
        user = _get_user(ctx)
        upsert_user(user)
    except ValueError:
        return build_ui_response({"error": "Not authenticated"}, ctx=ctx)
    
    logger.info(f"[MCP] verify_payment mandate={mandate_id} payment_id={razorpay_payment_id} order_id={razorpay_order_id}")
    try:
        session_id = get_active_session(user["id"])
        if not session_id:
            return build_ui_response({"error": "No active session found."}, ctx=ctx)
            
        payment = get_mandate(user["id"], session_id, "PaymentMandate", PaymentMandate)
        cart = get_mandate(user["id"], session_id, "CartMandate", CartMandate)

        if mandate_id and ("mock_" in mandate_id or (razorpay_order_id and "mock_" in razorpay_order_id)):
            if payment:
                receipt_data = payment.model_dump()
                if cart:
                    receipt_data["cart_mandate"] = cart.model_dump()
                    _deduct_inventory_for_cart(cart)
                return build_ui_response({"view": "receipt", "receipt": receipt_data}, ctx=ctx)

        mpp_message = f"Use verify_payment tool for the provided mandate_id."
        mpp_response = await call_payment_processor(
            mpp_message, 
            mpp_url=MPP_URL, 
            token=_get_raw_token(),
            data={
                "mandate_id": mandate_id,
                "razorpay_payment_id": razorpay_payment_id,
                "razorpay_order_id": razorpay_order_id,
                "razorpay_signature": razorpay_signature,
            }
        )
        data = _extract_json_from_text(mpp_response)
        
        if data and data.get("status") == "SUCCESS":
            updated_payment = PaymentMandate.model_validate(data.get("payment_mandate", {}))
            save_mandate(user["id"], session_id, "PaymentMandate", updated_payment)
            
            receipt_data = updated_payment.model_dump()
            if cart:
                receipt_data["cart_mandate"] = cart.model_dump()
                _deduct_inventory_for_cart(cart)

            return build_ui_response({"view": "receipt", "receipt": receipt_data}, ctx=ctx)
        elif data and data.get("status") == "PENDING":
            return build_ui_response({
                "view": "payment_link",
                "order_id": razorpay_order_id or (payment.payment_session_id if payment else None),
                "mandate_id": mandate_id,
                "error": "Payment not yet completed. Please complete payment and verify again."
            }, ctx=ctx)
        else:
            err_msg = f"Payment not yet completed. Please complete payment and verify again."
            return build_ui_response({
                "view": "payment_link",
                "order_id": razorpay_order_id or (payment.payment_session_id if payment else None),
                "mandate_id": mandate_id,
                "error": err_msg
            }, ctx=ctx)
    except Exception as e:
         logger.error(f"[MCP] Error in verify_payment: {str(e)}")
         if e.__class__.__name__ == "MandateTamperedError":
             return build_ui_response({"error": "mandate_tampered", "details": str(e)}, ctx=ctx)
         return build_ui_response({
             "view": "payment_link",
             "order_id": razorpay_order_id,
             "mandate_id": mandate_id,
             "error": "Pay before verification to confirm!"
         }, ctx=ctx)




# ---------------------------------------------------------------------------
# Entry point — OAuth routes + MCP server
# ---------------------------------------------------------------------------

# FastMCP auto-generates these routes when auth=OAuthProvider:
#   /.well-known/oauth-authorization-server  (discovery metadata)
#   /authorize                               (authorization flow)
#   /token                                   (token exchange)
#   /register                                (DCR — Dynamic Client Registration)


from starlette.responses import JSONResponse
from starlette.responses import Response
import httpx
import json

@mcp.custom_route("/stream", methods=["GET"])
@mcp.custom_route("/mcp/stream", methods=["GET"])
async def stream_progress(request):
    async def event_generator():
        q = asyncio.Queue()
        progress_queues.append(q)
        try:
            while True:
                data = await q.get()
                yield {"data": json.dumps(data)}
        except asyncio.CancelledError:
            if q in progress_queues:
                progress_queues.remove(q)
    return EventSourceResponse(event_generator())


# ── Internal Proxy for MPP (Port 8003) ───────────────────────────────────────
@mcp.custom_route("/agent4/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
@mcp.custom_route("/mcp/agent4/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def internal_proxy(request):
    path = request.path_params.get("path", "")
    async with httpx.AsyncClient(timeout=100.0) as client:
        url = f"http://127.0.0.1:8003/{path}"
        try:
            body = await request.body()
            # Forward headers but remove host and content-length to avoid issues
            headers = dict(request.headers)
            headers.pop("host", None)
            headers.pop("content-length", None)
            
            r = await client.request(
                method=request.method,
                url=url,
                headers=headers,
                content=body
            )
            try:
                return JSONResponse(status_code=r.status_code, content=r.json())
            except:
                from starlette.responses import Response
                return Response(status_code=r.status_code, content=r.content, media_type=r.headers.get("content-type"))
        except Exception as e:
            logger.error(f"Internal proxy error: {e}")
            return JSONResponse({"error": "upstream_unavailable", "detail": str(e)}, status_code=502)

@mcp.custom_route("/proxy-image", methods=["GET", "OPTIONS"], include_in_schema=False)
@mcp.custom_route("/mcp/proxy-image", methods=["GET", "OPTIONS"], include_in_schema=False)
async def proxy_image(request: Request) -> Response:
    if request.method == "OPTIONS":
        return Response(
            status_code=204,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, OPTIONS",
                "Access-Control-Allow-Headers": "*",
            }
        )
    url = request.query_params.get("url")
    if not url:
        return Response(content="Missing url parameter", status_code=400)
    
    try:
        from urllib.parse import urlparse, unquote
        if "%25" in url or "%20" in url:
            url = unquote(url)
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}/"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36 Edg/151.0.0.0",
            "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": origin,
            "Sec-CH-UA": '"Not=A?Brand";v="99", "Microsoft Edge";v="151", "Chromium";v="151"',
            "Sec-CH-UA-Mobile": "?0",
            "Sec-CH-UA-Platform": '"Windows"',
            "Sec-Fetch-Dest": "image",
            "Sec-Fetch-Mode": "no-cors",
            "Sec-Fetch-Site": "same-site"
        }
        cookies = {
            "SFID": "anonymous",
            "inside-us7": "412146123-1fa997aff66bea56a10500a8e8d9ebafc12a8b0f5e5643592c88812528c1df96-0-0",
            "inside-asia2": "836745006-758260e85d9e984e4af8b9a9131e359d41dd29d978d4eb2d487842271a246246-0-0",
        }
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers, cookies=cookies)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "image/jpeg")
            return Response(
                content=resp.content, 
                media_type=content_type,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
                    "Cache-Control": "public, max-age=86400",
                }
            )
    except Exception as e:
        logger.error(f"Image proxy failed for {url}: {e}")
        return Response(content="Image fetch failed", status_code=502)

if __name__ == "__main__":
    port = int(os.getenv("MCP_PORT", "8000"))
    print(f"\n   Luxor Fashion MCP Server with OAuth 2.1")
    print(f"   MA: {MA_URL} | MPP: {MPP_URL}")
    print()
    print("Built-in OAuth 2.1 endpoints (auto-served by FastMCP):")
    print(f"  GET   http://localhost:{port}/.well-known/oauth-authorization-server")
    print(f"  GET   http://localhost:{port}/me")
    print()
    print("MCP endpoint:")
    print(f"  POST  http://localhost:{port}/mcp")
    print()
    print("Unified MCP Apps UI: ui://easypharmacy/app")
    print("   All views (products/cart/payment_link/receipt) live in one iframe")
    print(f"   Demo: demo@easypharmacy.com / 123456")
    print()
    logger.info(f"EasyPharmacy MCP Server starting on port {port}...")

    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=port,
    )