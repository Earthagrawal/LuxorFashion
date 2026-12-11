# Luxor Fashion — Current Project Architecture & End-to-End Workflows

This document describes everything **Luxor Fashion** (`d:\Coding\Projects\app`) currently does as a pure Web2 / Agentic Commerce system (before any Web3 integration).

---

## 1. High-Level Overview

Luxor Fashion is a **4-service Agentic Commerce platform** for luxury fashion discovery, cart negotiation, conditional price-drop purchasing, and payment settlement.

It combines:
- **FastMCP + MCP Apps UI** (`src/mcp_server/`) — user-facing MCP server, OAuth 2.1 login, SSE progress stream, and interactive HTML views (`products`, `cart`, `payment`, `receipt`, `modals`).
- **LangGraph + A2A (Agent-to-Agent) Protocol** (`a2a-sdk`) — three autonomous agents communicating over HTTP/JSON-RPC:
  - **Shopping Agent (SA)** on port `8001`
  - **Merchant Agent (MA)** on port `8002`
  - **Merchant Payment Processor (MPP)** on port `8003`
- **AP2 Cryptographic Mandates (ES256 / ECDSA P-256)** — `IndentMandate`, `CartMandate`, and `PaymentMandate` signed and verified using keys stored in SQLite (`databases/ap2_keystore.db`).
- **Neo4j Knowledge Graph + Azure OpenAI** — natural-language product search with LLM entity extraction, embedding-based semantic resolution, and Cypher query generation.
- **Razorpay + SQLite + Azure Event Hub + SMTP** — payment links/checkout, local persistence (`databases/app.db`), clickstream telemetry, and async HTML email receipts.

---

## 2. Services & Ports (`scripts/run_all.py`)

| Service | Entrypoint | Port | Role |
| :--- | :--- | :--- | :--- |
| **MCP Server** | `src/mcp_server/server.py` | `8000` | Exposes MCP tools (`POST /mcp`), serves unified MCP Apps UI, Google OAuth 2.1, image proxy (`/proxy-image`), SSE progress (`/stream`), clickstream ingestion (`/api/sync-data`), webhook proxy (`/webhook/{path}`). |
| **Shopping Agent (SA)** | `src/shopping_agent/server.py` | `8001` | Orchestrates the user's shopping journey via LangGraph (`create_react_agent`), creates/signs intent & payment mandates, calls MA and MPP over A2A, builds receipts. |
| **Merchant Agent (MA)** | `src/merchant_agent/server.py` | `8002` | Searches the Neo4j apparel catalog, reads `IndentMandate`, builds and signs `CartMandate` (protected by `ConfigurableBearerTokenMiddleware`). |
| **Merchant Payment Processor (MPP)** | `src/payment_processor/server.py` | `8003` | Processes `PaymentMandate`, creates Razorpay orders (full charge or £1 conditional authorization), verifies payments, exposes `/webhook/catalog_update` and `/webhook/razorpay`. |

---

## 3. Core Data Models & Persistence

### AP2 Mandates (`Models/mandate_models.py` & `utils/Auth/crypto_utils.py`)
All mandates inherit from `SignableMandate`, which computes a canonical payload excluding `*_authorization` fields and signs/verifies using **ES256 (ECDSA P-256)**:
1. **`IndentMandate`** (signed by `user_authorization`): Captures user query, updated query, conversational history, locale, and optional conditional triggers (`condition_type="price_drop"`, `target_value`, `cart_level_trigger`, `item_level_triggers`).
2. **`CartMandate`** (signed by `merchant_authorization`): Contains selected `SKUItem`s, pricing (GBP `£`), delivery address, and merchant-verified totals.
3. **`PaymentMandate`** (signed by `user_authorization`): Binds `CartMandate` / `PaymentSkuEntry` list, amount, `is_conditional_setup` flag, and payment method for MPP settlement.

Keypairs are generated once per `(entity_id, role)` and persisted as PEM strings in `databases/ap2_keystore.db` (`ap2_keys` table).

### SQLite Application Database (`Connectors/database_client.py` -> `databases/app.db`)
Tables initialized by `init_db()`:
- `Users` (`Entry_ID`, `Client`, `User_ID`, `Username`, `Email`, `created_at`)
- `User_Session` (`ID`, `User_ID`, `Session_init`, `Session_ID`, `Session_Name`)
- `Cart_Inventory` (`ID`, `User_ID`, `Session_ID`, `Status`, `created_at`)
- `Cart_Items` (`ID`, `Cart_ID`, `SKU_ID`, `Qty`, `added_at`)
- `Mandates` (`ID`, `User_ID`, `Session_ID`, `Mandate_Type`, `Raw_Mandate_Payload`, `User_Signature`, `Condition`, `Status`, `Created_at`)
- `Orders_Payments` (`ID`, `User_ID`, `Cart_ID`, `Mandate_ID`, `Razorpay_Payment_ID`, `Razorpay_Order_ID`, `Billing_Mode`, `Total_Amount`, `Status`, `Delivery_Address`, `Created_at`)
- `Schedules` (`ID`, `Mandate_ID`, `SKU_ID`, `Trigger_Condition`, `Target_Price`, `Status`, `Created_at`, `Expires_IN`)

---

## 4. MCP Tools & Interactive UI (`src/mcp_server/`)

### Exposed MCP Tools (`src/mcp_server/server.py`)
- `search_apparel(query, ctx)` — Creates signed `IndentMandate`, calls MA (`8002`), verifies `CartMandate` signature, returns products to UI.
- `get_product_details(product_name, ctx)` — Fetches enriched SKU details from Neo4j.
- `give_more_options(selected_sku_ids, ctx)` — Updates `IndentMandate` with selection context and requests additional matching apparel from MA.
- `checkout_cart(selected_sku_ids, ctx)` — Finalizes `CartMandate` for selected SKUs and prepares checkout.
- `schedule_purchase(selected_sku_ids, target_value, ctx)` — Sets up a price-drop conditional purchase mandate and saves a `Schedules` record.
- `get_payment_options(ctx)` — Returns available payment methods / saved test cards.
- `confirm_checkout(card_token, ctx)` — Confirms checkout selection.
- `process_payment(payment_method, ...)` — Creates `PaymentMandate`, calls MPP (`8003`) to generate Razorpay order (or £1 conditional auth).
- `verify_payment(mandate_id, ...)` — Verifies Razorpay payment completion via MPP, deducts inventory, generates receipt, and triggers async email notification.

### Unified MCP Apps UI (`src/mcp_server/ui/`)
`utils/helper/HTMLGenerator.py` assembles `base.html` + component views into a single iframe app:
- `views/products.html` — Product discovery grid, filters, variant/SKU selection
- `views/cart.html` — Cart review, quantity & checkout actions
- `views/payment.html` — Razorpay Standard Checkout integration
- `views/receipt.html` — Order confirmation & receipt view
- `views/modals.html` & `views/fallback.html` — Price-drop scheduling modal and fallback states

---

## 5. End-to-End Workflows

### Workflow A: Authentication & Token Propagation
1. Client connects to MCP Server (`8000`) and authenticates via **Google OAuth 2.1** (`utils/Auth/CustomGoogleProvider.py`), which captures Google's raw RS256 `id_token` + profile claims (`sub`, `email`, `name`).
2. `src/mcp_server/server.py` extracts the user from `ctx` (`utils/Auth/get_user.py`) and forwards the Bearer token in A2A requests (`src/shopping_agent/a2a_client.py`).
3. Downstream A2A servers (`MA` and `MPP`) verify the RS256 JWT via `ConfigurableBearerTokenMiddleware` (`utils/Auth/middleware.py`) before executing tools.

### Workflow B: Natural-Language Apparel Search & Cart Mandate
1. User sends a query (e.g., *"Find me black silk shirts"*) -> MCP `search_apparel` creates and signs an `IndentMandate` (`user_authorization`).
2. MCP / SA sends the `IndentMandate` to **Merchant Agent (MA)** over A2A.
3. MA runs the Knowledge Graph search pipeline (`utils/Search/run_search.py`):
   - **Step 1:** Azure OpenAI (`Connectors/llm_client.py`) extracts fashion entities (`entity_extraction.py`) + resolves synonyms/terms via embeddings (`semantic_resolution.py`).
   - **Step 2:** Builds an optimized Cypher query (`cypher_builders.py`).
   - **Step 3:** Executes against **Neo4j** (`Connectors/neo4j_client.py`), returning `Article` + `SKU` pricing/stock.
4. MA builds a `CartMandate`, signs it with `merchant_authorization`, and returns it to SA/MCP.
5. MCP verifies `CartMandate` signature (`verify_mandate`) and renders `products.html` / `cart.html`.

### Workflow C: Standard Checkout & Payment Settlement
1. User selects SKUs and clicks Checkout -> `checkout_cart` updates the `CartMandate` and syncs `Cart_Inventory` / `Cart_Items` in SQLite.
2. `process_payment` creates a signed `PaymentMandate` and sends it to **MPP (`8003`)**.
3. MPP (`src/payment_processor/tools.py`) creates a Razorpay order (`Connectors/razorpay_client.py`) and returns order details to `payment.html`.
4. User completes Razorpay checkout -> `verify_payment` confirms payment with MPP, updates `Orders_Payments` in SQLite, deducts inventory, renders `receipt.html`, and sends an HTML receipt email asynchronously (`utils/helper/mail_notification.py`).

### Workflow D: Conditional Price-Drop Automated Purchase
1. User requests a conditional order (e.g., *"Buy this jacket when price drops below £X"*) -> `schedule_purchase` creates an `IndentMandate` with `condition_type="price_drop"` and `target_value`, plus a `Schedules` row in SQLite.
2. MPP runs `setup_payment_token` (`is_conditional_setup=True`), creating a **£1 Razorpay authorization** order instead of charging the full amount.
3. Later, `scripts/simulate_price_drop.py` updates a SKU price in Neo4j and `POST`s the update to MPP's `/webhook/catalog_update` endpoint.
4. MPP evaluates active conditional mandates against the new price; when the condition is met, it triggers settlement and updates order status.

### Workflow E: Clickstream & Observability
- `POST /api/sync-data` on MCP Server receives UI clickstream events and streams them to **Azure Event Hub** (`Connectors/eventhub_client.py`), falling back to `logs/clickstream_audit.jsonl` if Event Hub is not configured.
- `utils/logging_utils/logger.py` writes per-service logs.
