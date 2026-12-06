# Luxor Fashion — Agentic Commerce Platform

> **ETHGlobal Agentic Markets:** **[luxor-agentic.vercel.app](https://luxor-agentic.vercel.app)**
>
> The agentic web app lives in [`web/`](web/). See **[web/README.md](web/README.md)** for architecture, sponsor-track details and every on-chain artifact:
> - ENSv2 agent identities `merchant.luxorfashion.eth` / `concierge.luxorfashion.eth`
> - Bloxchain-governed treasury
> - x402 + HCS on Hedera
>
> Bloxchain builder feedback: [FEEDBACK.md](FEEDBACK.md).

Luxor Fashion is an agentic commerce system for luxury apparel discovery, cart negotiation, conditional price-drop purchasing, and payment settlement. It combines the **Model Context Protocol (MCP)** with interactive MCP Apps UI, the **Agent-to-Agent (A2A)** protocol, **AP2 cryptographic mandates**, and a **Neo4j** product knowledge graph.

## Architecture

The platform runs as four coordinated services launched together via `scripts/run_all.py`:

| Service | Port | Protocol | Responsibility |
| --- | --- | --- | --- |
| **MCP Server** (`src/mcp_server/`) | `8000` | FastMCP + MCP Apps UI | Exposes shopping tools, serves the unified interactive HTML storefront UI, handles Google OAuth 2.1 auth, and streams progress via SSE. |
| **Shopping Agent (SA)** (`src/shopping_agent/`) | `8001` | A2A + LangGraph | Primary shopping assistant that creates intent/payment mandates, delegates to downstream agents, and generates receipts. |
| **Merchant Agent (MA)** (`src/merchant_agent/`) | `8002` | A2A | Searches the Neo4j apparel catalog using LLM entity extraction and builds/signs cart mandates. |
| **Merchant Payment Processor (MPP)** (`src/payment_processor/`) | `8003` | A2A | Creates and verifies Razorpay checkout orders, handles £1 authorization setups for conditional orders, and processes catalog price-drop webhooks. |

## Key Features

- **Natural-Language Knowledge Graph Search** (`utils/Search/`): Extracts fashion entities and attributes with Google Gemini, resolves semantic terms using embeddings, and builds Cypher queries against Neo4j.
- **AP2 Mandate Signing & Verification** (`Models/mandate_models.py`, `utils/Auth/crypto_utils.py`): Signs and verifies Intent, Cart, and Payment mandates using ES256 (ECDSA P-256) keys persisted in SQLite.
- **Interactive Storefront UI** (`src/mcp_server/ui/`): Modular HTML views for product discovery, cart management, Razorpay checkout, and order receipts rendered inside MCP Apps clients.
- **Conditional / Price-Drop Orders** (`scripts/simulate_price_drop.py`): Supports scheduled future purchases that authorize via Razorpay and trigger automatically when a SKU price drops below a target threshold.
- **Authentication, Telemetry & Notifications**:
  - Google OAuth 2.1 / ID token verification (`utils/Auth/`)
  - Azure Event Hub clickstream streaming (`Connectors/eventhub_client.py`)
  - Asynchronous SMTP email receipts (`utils/helper/mail_notification.py`)
  - SQLite persistence for users, sessions, carts, mandates, orders, and schedules (`Connectors/database_client.py`)

## Project Structure

```text
├── Connectors/         # Clients for Google Gemini, Neo4j, SQLite, Event Hub, and Razorpay
├── Models/             # Pydantic schemas for AP2 mandates and agent tool payloads
├── scripts/            # Orchestration (run_all.py), inventory restock, price-drop simulator
├── src/
│   ├── mcp_server/     # FastMCP server, OAuth setup, and MCP Apps UI templates
│   ├── shopping_agent/ # Shopping Agent (A2A + LangGraph)
│   ├── merchant_agent/ # Merchant Agent (A2A + Neo4j catalog discovery)
│   └── payment_processor/ # Payment Processor Agent (A2A + Razorpay + webhooks)
├── utils/
│   ├── Auth/           # ES256 mandate crypto, Google OAuth provider, JWT middleware
│   ├── Search/         # Entity extraction, semantic resolution, Cypher builders
│   ├── db_helpers/     # SQLite CRUD helpers for users, carts, mandates, orders
│   ├── fallbacks/      # Content filter and Neo4j catalog fallbacks
│   ├── helper/         # UI assembly, JSON parsing, email notifications
│   └── logging_utils/  # Per-service logging configuration
├── requirements.txt
└── startup.sh
```

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Create a `.env` file in the project root with your credentials and service configuration:

```env
# Google Gemini
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_EMBEDDING_DIMENSIONS=1536  # must match the Neo4j vector index dimension

# Neo4j Knowledge Graph
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_neo4j_password

# Razorpay
RAZORPAY_KEY_ID=your_razorpay_key_id
RAZORPAY_KEY_SECRET=your_razorpay_key_secret
RAZORPAY_WEBHOOK_SECRET=your_webhook_secret

# Google OAuth 2.1 (MCP Server)
GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret

# Optional: Azure Event Hub Clickstream
EVENTHUB_CONNECTION_STRING=
EVENTHUB_NAME=

# Optional: SMTP Email Notifications
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=

# Optional: Ports & Service URLs
MCP_PORT=8000
SA_PORT=8001
MA_PORT=8002
MPP_PORT=8003
MCP_BASE_URL=http://localhost:8000
MA_URL=http://localhost:8002
MPP_URL=http://localhost:8003
```

### 3. Initialize the Local Database

```bash
python -m Connectors.database_client
```

### 4. Load the Demo Catalog into Neo4j

Neo4j can be a Neo4j Aura instance (`NEO4J_URI=neo4j+s://<id>.databases.neo4j.io`) or a local container:

```bash
docker run -d --name luxor-neo4j -p 7474:7474 -p 7687:7687 \
  -v luxor-neo4j-data:/data -e NEO4J_AUTH=neo4j/<password> neo4j:5.26
```

Then seed the sample catalog (47 articles, 7 stores, Gemini vector indexes). Re-running replaces only the demo data:

```bash
python scripts/seed_demo_catalog.py            # ~2 min on the Gemini free tier
python scripts/seed_demo_catalog.py --no-embed # skip embeddings
```

### 5. Run All Services

```bash
python scripts/run_all.py
```

Or using the startup script:

```bash
bash startup.sh
```

Once running, the MCP endpoint is available at `http://localhost:8000/mcp`. Connect an MCP client (e.g. MCP Inspector) and sign in with Google; the OAuth client must allow the redirect URI `http://localhost:8000/auth/callback`.

### 6. Demo a Conditional Price-Drop Order

After scheduling a future purchase for an article with a target price, drop its price and fire the Payment Processor webhook:

```bash
python scripts/simulate_price_drop.py                               # interactive
python scripts/simulate_price_drop.py --sku LXR-SH-002 --price 499  # one-liner
```

The webhook defaults to `http://localhost:$MPP_PORT/webhook/catalog_update`; set `MPP_WEBHOOK_URL` to target a deployed or ngrok URL.
