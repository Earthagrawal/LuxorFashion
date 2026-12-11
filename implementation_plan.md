# ETHGlobal Agentic Markets — Winning Strategy & Web3 Plan for Luxor Fashion

## Goal Description

Transform **Luxor Fashion** (`d:\Coding\Projects\app`) from a local multi-agent commerce prototype (FastMCP + LangGraph A2A + Neo4j + ES256 AP2 mandates + Razorpay) into a **winning ETHGlobal Agentic Markets submission** with real on-chain identity, settlement, guardrails, and verifiable provenance.

![ETHGlobal Agentic Markets Prizes](C:/Users/vaish/.gemini/antigravity/brain/26dd2bc5-5a7b-4baa-b616-e2c81d5dc207/.user_uploaded/media_1796496672172_3fa8c6e6.png)

---

## Critical ETHGlobal Rules & Eligibility Analysis

> [!IMPORTANT]
> **Continuity Track vs. Classic ("From Scratch"):**
> - **Classic / Overall Finalist** prohibits pre-existing code. Submitting an existing repo without disclosure risks disqualification.
> - **Continuity Track** explicitly allows extending an existing repo like Luxor Fashion, provided:
>   1. `README.md` clearly separates **pre-existing code** from **new hackathon work** (with file paths, line numbers, and commit history).
>   2. Git history shows incremental commits during the event.
>   3. Substantive new on-chain/agentic architecture is added (not just polish).
> - **Submission Cap:** ETHGlobal allows **1 primary project submission per team** and **up to 3 Partner Prizes**. Splitting one codebase into 2–3 separate submissions is against fair-play rules and fragments demo/judging EV.

### Sponsor Track Matrix (All 5 Sponsors Evaluated)

| Sponsor | Prize Pool | Continuity Eligible? | SDK Fit with Python Stack | Key Qualification Requirements |
| :--- | :--- | :--- | :--- | :--- |
| **Hedera** | **$15,000** ($14k Main + $1k Continuity) | **Main: Yes** (net-new Hedera work disclosed). *$1k Continuity slice requires prior Hedera build.* | **Native Python** (`hedera-agent-kit` / `hashgraph/hedera-agent-kit-py`, EVM Testnet `296`) | Substantial new Hedera services (HCS, HTS, HSS/EVM), `<5m` demo, clear Before/After README. |
| **ENS** | **$5,000** (4 slots) | **Yes** | **Native Python reads** (`web3.py`) + small TS/Foundry script for writes | ENSIP-25/26 agent discovery, subname hierarchy, text-record permissions/keys. |
| **Uniswap Foundation** | **$3,000 Classic + $2,000 Continuity** | **$2,000 Continuity (2 × $1,000) = Exact Fit** | **Native Python** (`httpx` Trading API) + Foundry/Solidity v4 Hook | Public repo, `README.md` pointing to hook lines, root `FEEDBACK.md`, Developer Feedback Form. |
| **Tachi (Bitcoin)** | **$1,750** ($1k / $500 / $250) | **Yes** | EVM (`SatVM` via `web3.py`) + `@tachibtc/tachi-sdk-ts` sidecar for x402 | Contract on Bitcoin Signet, `signet.tachibtcscan.com` tx links, **allowed + rejected** tx demo, Security note. |
| **Bloxchain (ParticleCS)** | **$1,750** ($1k / $500 / $250) | **Yes** | TS-only (`@bloxchain/contracts`, `@bloxchain/sdk`, `viem`) -> requires Node sidecar | Deploy `BasicAccount` via `BasicFactory`, **allowed + rejected** on-chain demo, `FEEDBACK.md` + Google Form. |

---

## What Past ETHGlobal Winners Do (Judges' Signal)

Across ETHGlobal agentic-market and sponsor tracks, winning projects share 4 traits:
1. **End-to-End Live Flow (No Slides/Mocked Settlement):** Judges reward **MCP + A2A + real on-chain settlement** where an agent autonomously discovers a service, verifies identity/mandate, and settles on-chain.
2. **Proof of Guardrails ("Allowed + Rejected"):** Especially for **Tachi** and **Bloxchain**, winners explicitly demo an **allowed** transaction AND a **rejected/reverted** transaction enforced by smart contract state—proving the AI cannot bypass limits via prompt injection.
3. **Protocol-Native Features Over Generic EVM:**
   - **Hedera:** Combining **HCS** (immutable audit log) + **HSS** (Scheduled Transactions) + **HTS** (Token/NFT receipts) + `hedera-agent-kit` rather than just deploying a generic ERC-20.
   - **ENS:** Using **subname fleets + ENSIP-25/26 text records** (`agent-endpoint`, public keys, preferences) rather than just displaying a `.eth` name in the UI.
   - **Uniswap:** Custom **v4 Hook (`beforeSwap`/`afterSwap`) on Unichain** + **Trading API with `hookData`**, not a basic swap widget.
4. **Sharp 3–4 Minute Demo + Explorer Links:** Every claim in the UI backed by clickable explorer links (HashScan, Unichainscan, `signet.tachibtcscan.com`).

---

## Recommended Strategy: Unified Continuity Build + Modular Adapters

### Primary Top-3 Partner Selection (~$21,000 Addressable Pool)
1. **Hedera ($14k Main)** — Highest EV and 100% Python-native (`hedera-agent-kit`). Owns **immutable AP2 mandate audit trails (HCS)**, **conditional price-drop escrow (HSS / Hedera EVM `296`)**, and **luxury provenance receipt NFTs (HTS)**.
2. **ENS ($5k)** — Zero overlap with Hedera settlement. Owns **decentralized agent discovery (ENSIP-26)** and **ES256 AP2 public key verification** (`luxor.ap2.pubkey.es256` text records) replacing `localhost` URLs and local SQLite key trust.
3. **Uniswap Foundation ($2k Continuity)** — Dedicated Continuity pool (lower competition, built for existing repos). Owns **cross-token luxury checkout (Trading API)** + **`LuxorCheckoutHook.sol` on Unichain** (validating `hookData` for VIP ENS fee discounts and emitting on-chain order receipts).

### Architectural Flow

```mermaid
flowchart LR
    U["Shopper (MCP Apps UI)"] -->|"1. Resolve ENS + Verify ES256 Key"| ENS["ENS (ENSIP-25/26)"]
    U -->|"2. Search & Negotiate"| SA["Shopping Agent (8001)"]
    SA <-->|"3. A2A + AP2 Mandates"| MA["Merchant Agent (8002)"]
    SA -->|"4. Anchor Mandate Hash"| HCS["Hedera HCS Topic"]
    SA -->|"5. Checkout / Price-Drop"| MPP["Payment Processor (8003)"]
    MPP -->|"6a. Cross-Token Swap + VIP Hook"| UNI["Uniswap v4 (Unichain)"]
    MPP -->|"6b. Conditional Escrow + HTS NFT"| HED["Hedera EVM / HSS / HTS"]
    MPP -.->|"Optional Fallback Adapter"| ALT["Bloxchain / Tachi Sidecar"]
```

### Optional 2nd Version / Fallback Paths
If you want to target **Tachi** or **Bloxchain** instead of (or in a separate clean-room repo if chasing Classic Finalist):
- **Option B (Modular Adapter Swap in Same Repo):** Keep `SettlementAdapter` in `src/payment_processor/adapters/` so **Bloxchain** (Base Sepolia `BasicAccount` + `GuardController` allow/reject) or **Tachi** (Bitcoin Signet `LuxorPriceGuardVault.sol` + x402 A2A) can be swapped in as Partner #3.
- **Option C (Separate Greenfield Repo — Only if Abandoning Continuity):** Only needed if you want to compete for **Classic Overall Finalist** or **Uniswap $3k Classic** from scratch (would require building a fresh minimal codebase during the event).

---

## User Review Required

> [!WARNING]
> **Decisions Needed Before Implementation:**
> 1. **Confirm Top-3 Partner Selection:** Approve **Hedera + ENS + Uniswap (Continuity)** as the 3 Partner Prizes for the unified repo, OR tell me if you want to swap one for **Tachi** or **Bloxchain** (or build a separate greenfield version).
> 2. **Target Testnets & Wallets:** Confirm you have/will fund testnet wallets for **Hedera Testnet (296)**, **Sepolia / Base Sepolia (ENS)**, and **Unichain Sepolia (Uniswap v4)** (and Bitcoin Signet if Tachi is chosen).
> 3. **Public Tunnel / Deployment:** For remote ETHGlobal judges testing ENSIP-26 agent discovery, confirm whether we should configure `MCP_BASE_URL` / agent endpoints with ngrok/Cloudflare Tunnel or Azure App Service.

---

## Proposed Changes

### 1. Discovery & Identity Layer (ENS)
Replace hardcoded `localhost:8002/8003` and local `databases/ap2_keystore.db` trust with ENS resolution.
#### [NEW] `Connectors/ens_client.py`
- Resolve ENSIP-26 text records (`agent-endpoint[a2a]`, `agent-endpoint[mcp]`, `luxor.ap2.pubkey.es256`, `luxor.payment.prefs`) via `web3.py` with graceful fallback to `localhost` when offline.
#### [MODIFY] `utils/Auth/crypto_utils.py`
- Extend `verify_mandate()` to look up the signer's ES256 public key from ENS (`luxor.ap2.pubkey.es256`) before falling back to local SQLite.
#### [MODIFY] `src/shopping_agent/a2a_client.py` & `src/*/agent.json`
- Resolve MA (`merchant.luxorfashion.eth`) and MPP (`pay.luxorfashion.eth`) endpoints dynamically via `Connectors/ens_client.py`.
#### [NEW] `scripts/setup_ens_records.ts`
- One-time setup script to register/update subnames (`shopper.luxorfashion.eth`, `merchant.luxorfashion.eth`, `pay.luxorfashion.eth`) and text records on testnet.

---

### 2. Hedera Audit, Escrow & Provenance Layer (Hedera)
Anchor AP2 mandates on HCS, execute conditional price-drop escrow via HSS/Hedera EVM, and mint HTS luxury receipt NFTs.
#### [NEW] `Connectors/hedera_client.py`
- Initialize `hedera-agent-kit` / Hedera Testnet (`296`) client for HCS topic submission, HSS scheduled transactions, and HTS NFT minting.
#### [NEW] `contracts/hedera/LuxorHederaEscrow.sol`
- Hedera EVM (`296`) contract storing conditional price-drop orders (`ap2MandateHash`, `targetPrice`, `maxSpend`, `merchant`) and calling the **HTS Precompile (`0x167`)** to mint an order receipt NFT upon settlement.
#### [MODIFY] `src/payment_processor/tools.py` & `scripts/simulate_price_drop.py`
- Add `hedera_escrow` / `hedera_settle` paths alongside Razorpay, anchoring every `IndentMandate`, `CartMandate`, and `PaymentMandate` hash to HCS and returning HashScan explorer links.

---

### 3. Cross-Token VIP Checkout Layer (Uniswap v4 + Trading API)
Enable paying with any token (ETH/WBTC/UNI) settled to USDC on Unichain with ENS-verified VIP fee discounts.
#### [NEW] `contracts/uniswap/LuxorCheckoutHook.sol`
- Uniswap v4 Hook (`beforeSwap` + `afterSwap`) on Unichain Sepolia:
  - Validates encoded `hookData` (`ap2MandateHash` + buyer ENS node).
  - Applies `OVERRIDE_FEE_FLAG` for VIP discount if buyer holds `<user>.luxorfashion.eth`.
  - Emits `LuxorOrderSettled(orderId, buyerEns, amountOut)`.
#### [NEW] `src/payment_processor/adapters/uniswap_adapter.py`
- Calls Uniswap Trading API (`V4_HOOKS_INCLUSIVE`) to quote and build swap calldata with `hookData`.
#### [MODIFY] `src/payment_processor/tools.py` & `src/mcp_server/ui/views/payment.html` & `receipt.html`
- Add **"Pay with Crypto (Uniswap v4)"** and **"Hedera Escrow"** options in the checkout UI, and render clickable HashScan / Unichainscan / ENS links in `receipt.html`.

---

### 4. Documentation & Hackathon Submission Files
#### [MODIFY] `README.md`
- Add explicit **"Pre-Existing Code vs. Built at ETHGlobal Agentic Markets"** section with exact file paths, line numbers, contract addresses, explorer links, and architecture diagram.
#### [NEW] `FEEDBACK.md`
- Document developer experience, bugs/friction, and suggestions for **Uniswap** (and **Bloxchain** if included), ready to link in the partner feedback forms.

---

## Verification Plan

### Automated Tests
- `pytest tests/` (add unit tests for `ens_client.py`, `hedera_client.py`, `uniswap_adapter.py`, and `verify_mandate()` with ENS public key resolution).
- Foundry tests (`forge test`) for `LuxorCheckoutHook.sol` (`beforeSwap` fee override + `afterSwap` event) and `LuxorHederaEscrow.sol` (allowed settlement vs. rejected over-budget settlement).

### Manual Verification (Demo Script — `< 4 min`)
1. Start all 4 services (`python scripts/run_all.py`) with testnet `.env` configured.
2. In MCP Apps UI, search luxury apparel (`search_apparel`) -> verify ENSIP-26 resolution + HCS mandate hash logged on HashScan.
3. Execute **Cross-Token Checkout** via Uniswap v4 Hook on Unichain -> verify VIP fee discount + `LuxorOrderSettled` tx on Unichainscan.
4. Trigger **Conditional Price-Drop** via `scripts/simulate_price_drop.py` -> verify Hedera conditional settlement + HTS Receipt NFT minted on HashScan (plus rejected over-limit tx proof).
