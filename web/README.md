# Luxor — Agentic Luxury Commerce

**Live:** https://luxor-agentic.vercel.app · **Agents:** [`merchant.luxorfashion.eth`](https://sepolia.app.ens.domains/merchant.luxorfashion.eth) · [`concierge.luxorfashion.eth`](https://sepolia.app.ens.domains/concierge.luxorfashion.eth)

Luxor is a luxury maison run by agents you can verify. A shopper tells the concierge what they want in plain language: *"white sneakers, buy if they drop below $650"*. From there the agents work it out between themselves:

1. The **concierge** finds the merchant through **ENS** and checks that merchant's on-chain identity.
2. It negotiates a cryptographically signed cart over **A2A + AP2** and buys live price intelligence over **x402 on Hedera**.
3. It decides whether to buy now, wait or escalate, and writes every decision to **Hedera Consensus Service**.
4. Payment comes from a **Bloxchain-governed treasury**. The agent can only spend within the policy the owner signed. Larger orders wait for a human, and payments to any unapproved payee are reverted on-chain.

| | |
|---|---|
| **Atelier** `/` | Storefront, natural-language concierge, conditional purchase watches, agentic checkout |
| **Agents** `/agents` | Live ENS inspector: endpoints, ENSIP-25 registry proof, ENSIP-28 owned accounts, ENSIP-31 payment preference |
| **Treasury** `/treasury` | Governed account console: policy, review-before-settle queue, owner approve/cancel, rogue-agent simulation, on-chain event log |
| **Ledger** `/ledger` | Concierge P&L from the HCS topic and Hedera mirror node: x402 revenue, signal costs, decisions |
| **Orders** `/orders` | AP2 mandate chain for every order, with settlement links |
| **Developers** `/developers` | Paid concierge API (x402), A2A agent card, ERC-8004 registration documents |

---

## Architecture

```
                     ┌────────────────────────── Sepolia ENS (ENSv2) ──────────────────────────┐
                     │ concierge.luxorfashion.eth          merchant.luxorfashion.eth           │
                     │  agent-endpoint[x402|web]            agent-endpoint[a2a|x402|web]       │
                     │  agent-registration[…][12045]        agent-registration[…][12044]       │
                     │  accounts[…] · payment-preference    ap2-signing-jwk · accounts[…]      │
                     └───────────────▲──────────────────────────────▲──────────────────────────┘
                                     │ resolve (Universal Resolver)  │
 Shopper (browser)                   │                               │
 ES256 key in IndexedDB              │                               │
   │ IndentMandate ─────────► Concierge agent ──── A2A JSON-RPC ───► Merchant agent
   │                              │   ◄── ES256-signed CartMandate ──┘   │
   │                              │── x402 (USDC, Hedera) ─► paid price signal
   │ PaymentMandate ◄─ decision ──┤
   │                              ├── HCS topic 0.0.11761418: mandates, decisions, P&L
   │                              ▼
   │                Bloxchain BasicAccount (Sepolia)
   │                 GuardController: target+selector allowlist
   │                 RuntimeRBAC: SHOPPING_AGENT / OWNER / BROADCASTER
   │                    ├─ settleRoutine(cartHash) ≤ $1,000 → executes immediately
   │                    ├─ settleReviewed(cartHash)         → time-locked, owner approves/cancels
   │                    └─ anything else                    → reverted (TargetNotWhitelisted)
   │                              ▼
   └──────────────────────► LuxorSettlement → merchant payee, emits Settled(cartMandateHash)
```

**Every hop can be checked:**

- **Discovery:** the concierge has no hard-coded merchant URL, key or address. It reads them all from ENS at request time.
- **Identity:**
  - The merchant's ENSIP-25 `agent-registration` record is cross-checked against the ERC-8004 AgentIdentity registry.
  - ENSIP-28 owned-account proofs are EIP-712 signatures, checked with `ecrecover` / ERC-1271.
- **Intent:** AP2 Indent, Cart and Payment mandates are ES256 (P-256) signed.
  - The shopper key is a non-extractable WebCrypto key on the shopper's own device.
  - The merchant's cart signature is checked against the JWK the merchant publishes on ENS.
- **Settlement:** the CartMandate hash is the settlement key in `LuxorSettlement`, so each on-chain payment points back to the exact signed cart. Paying the same cart twice reverts.
- **Audit:** mandate hashes, decisions, x402 costs and x402 revenue go to an HCS topic. The Ledger page rebuilds P&L from the mirror node.

---

## Sponsor tracks

### Hedera: Most Profitable Agent · Smartest DeFi Agent

- **Paid concierge:** `POST /api/x402/concierge` is an x402 v2 endpoint priced in Hedera testnet USDC (`0.0.429274`), with settlement through the x402 facilitator.
  - Price adjusts to the concierge's operating balance: $0.05, $0.07 or $0.10 per call.
  - Any agent can find it at `agent-endpoint[x402]` on `concierge.luxorfashion.eth` and pay with a standard x402 client (see `scripts/external-counterparty-buy.ts`).
- **Costs:** the concierge pays the merchant agent $0.01 per call for live price signals over x402, before it decides.
- **Decisions:** BUY_NOW, WAIT, HOLD_FOR_REVIEW or REJECT. Each one is made against the paid signal, the shopper's signed price trigger and the treasury cap.
- **Audit trail:** revenue (`x402.revenue`), costs (`x402.cost`) and decisions are written to HCS topic [`0.0.11761418`](https://hashscan.io/testnet/topic/0.0.11761418). `/ledger` computes net P&L from the mirror node.

| Hedera testnet | |
|---|---|
| Concierge account | [`0.0.11761124`](https://hashscan.io/testnet/account/0.0.11761124) |
| Merchant signal account | [`0.0.11761417`](https://hashscan.io/testnet/account/0.0.11761417) |
| HCS audit topic | [`0.0.11761418`](https://hashscan.io/testnet/topic/0.0.11761418) |

### ENS: Best Integration of AI Agents with ENSv2

All names are registered on **Sepolia ENSv2**. Every record is written to the owner's own PermissionedResolver in a single `multicall` and read back through the Universal Resolver. The concierge resolves the merchant at runtime on every checkout, and `/agents` renders what it sees.

| Standard | Record | Used for |
|---|---|---|
| ENSIP-26 | `agent-context`, `agent-endpoint[a2a\|x402\|web]` | Service discovery (A2A endpoint, paid API) |
| ENSIP-25 | `agent-registration[<ERC-7930 registry>][<agentId>] = "1"` | Verified link to ERC-8004 AgentIdentity, checked against `ownerOf` |
| ENSIP-28 | `accounts[<chainId>]`, `accounts[<chainId>][<account>]` | EIP-712-signed proofs of the agent's Sepolia and Hedera EVM accounts |
| ENSIP-31 | `payment-preference` | Ordered ERC-7930 list: USDC on Hedera, then ETH on Sepolia |
| ENSIP-24 | `data()` records | Binary records above |
| AP2 | `ap2-signing-jwk` | Merchant's public ES256 key; the concierge verifies every CartMandate against it |
| addr(60) | merchant → `LuxorSettlement` | Where settlement goes |

| Sepolia | |
|---|---|
| `luxorfashion.eth` registration | [`0x6a7e17…40f7`](https://sepolia.etherscan.io/tx/0x6a7e1725c774bc349260c5b0b0a52f95d695f67f9ee0240ab763d2ae752540f7) |
| Subnames (UserRegistry) | [`merchant`](https://sepolia.etherscan.io/tx/0x3872e7a8f4ba13bc6c9732cd8e4c3c0eb917e3cbf19b4aa3b76a4629aa24e7d2) · [`concierge`](https://sepolia.etherscan.io/tx/0x01e48d2c74d24f6501b1e651571f26ae5e2effbf394ebfbfb1c02757877c8cfa) |
| Records multicall | [`0x4733d6…3f33`](https://sepolia.etherscan.io/tx/0x4733d69f9f6a05c97e1460bff43ca859398ace1c6747c570e2ec1100dae73f33) |
| PermissionedResolver | [`0x9f1F30…4B5E`](https://sepolia.etherscan.io/address/0x9f1F308fc80a9Cc84E620d23EB04be3dAECa4B5E) |
| ERC-8004 AgentIdentity | merchant [#12044](https://sepolia.etherscan.io/tx/0x32cadaa8e06a56e828229376134f00e82441f490b6bb5ac7143f0aca15dffb98) · concierge [#12045](https://sepolia.etherscan.io/tx/0x86a59e791d215ba124eabb02a788345a2f62b2e355a178bac2e00ffbb37298d7) |

### Bloxchain: Best Governed Agentic App

The concierge spends from one **BasicAccount**, minted from the official `BasicFactory`. GuardController and RuntimeRBAC enforce the policy:

- **`SHOPPING_AGENT`** may sign `settleRoutine` meta-transactions. These execute immediately. `LuxorSettlement` caps them at $1,000.
- **`SHOPPING_AGENT`** may only *request* `settleReviewed`. The request is time-locked until the **owner** approves (by meta-tx, through the broadcaster) or cancels it.
- **Allowlist:** only `LuxorSettlement` is allowlisted for those selectors. Any other target is reverted on-chain.
- **Owner signatures:** every configuration change was signed by the owner as an EIP-712 meta-transaction and relayed by the broadcaster.

| Sepolia | |
|---|---|
| Governed BasicAccount | [`0xfb49ed5E7Ef6be6506c0864329EEAb9718b8b2A0`](https://sepolia.etherscan.io/address/0xfb49ed5E7Ef6be6506c0864329EEAb9718b8b2A0) |
| Mint (official BasicFactory `0xd0B7…C48Da8`) | [`0xa97fc4…77f3`](https://sepolia.etherscan.io/tx/0xa97fc4380b134fd339d3b7c2354253080783f4cb0cb14ab199ea2c9c91bb77f3) |
| LuxorSettlement (allowlisted target) | [`0xe07ed0…2009`](https://sepolia.etherscan.io/address/0xe07ed03a55f21b4eb0c5edd11919512231e12009) |
| Guard config batch (functions + allowlist) | [`0x093c5d…296e`](https://sepolia.etherscan.io/tx/0x093c5d51b8a68001e64e9674352e081c0e2c00e27731dafdd44ea0954091296e) |
| RBAC config batch (roles + grants) | [`0x3ccb47…2e57`](https://sepolia.etherscan.io/tx/0x3ccb475ff84edfb6b7d79b2ad200e6909b8ab26a61eb03a809af7ae76e652e57) |
| ✅ **Allowed**: routine settlement, executed | [`0x9c1a80…0048`](https://sepolia.etherscan.io/tx/0x9c1a8069940f91b738f9af404bf8aa3dafa9e6614cdccf76c2ff74c787070048) |
| ⏳ **Held**: review requested → owner approved | [request](https://sepolia.etherscan.io/tx/0x295c1a48d3bd0800f359073e9c367e2d74fc1fc97cb9b0502192ed475bb8bac7) → [approve](https://sepolia.etherscan.io/tx/0xf6aadfc57586c87db7e3a0b04a878d81f4bfd4ab4bd30a532309d65e792e9046) |
| ⏳ **Held**: review requested → owner cancelled | [request](https://sepolia.etherscan.io/tx/0x16692ed4a4b82fb91f197b2995de91aa9a1957c805a1df0a16b12945eef96054) → [cancel](https://sepolia.etherscan.io/tx/0x3c65a3b79356b7d897aacd74a2b0bc8af5a72c5b2e8af2704c9291581267501b) |
| ⛔ **Rejected**: payment to un-allowlisted payee, `TargetNotWhitelisted` | [`0x09bcd9…a6a3`](https://sepolia.etherscan.io/tx/0x09bcd9282a29ab96f4513ff24e9efa0bdaada16c471696da9d2c8ef1d3e5b6a3) |

You can trigger the rejected path yourself: **Simulate rogue agent** on `/treasury` sends a fresh payment to the un-allowlisted contract and shows the revert. Integration notes for the Bloxchain team are in [`/FEEDBACK.md`](../FEEDBACK.md).

---

## Run it locally

```bash
cd web
npm install
cp .env.example .env.local
npm run keys            # generate agent, merchant and AP2 signing keys
npm run dev
```

To provision a fresh deployment, fund the owner key with Sepolia ETH and set a Hedera testnet operator in `.env.local`, then run:

| Command | Does |
|---|---|
| `npm run setup:hedera` | Creates the concierge and merchant Hedera accounts, associates USDC, creates the HCS topic |
| `npm run deploy:treasury` | Mints the BasicAccount, deploys `LuxorSettlement`, configures the guard allowlist and RBAC roles, funds gas |
| `npx tsx scripts/governance-proofs.ts` | Runs the allowed, held/approved, held/cancelled and rejected settlements on-chain |
| `npm run ens:register` | Registers `luxorfashion.eth` (commit/reveal), deploys its resolver and subregistry, mints the agent subnames |
| `npm run ens:erc8004` | Registers both agents in the ERC-8004 AgentIdentity registry |
| `npm run ens:records` | Writes every agent record in one resolver `multicall` |
| `npm run buy:external` | Hires the concierge from any Hedera account through ENS discovery and x402 |

All scripts are idempotent. They record what they create in `.env.local` and skip it on the next run.

```bash
npm run typecheck && npm test   # AP2 mandate and ERC-7930 test suites
```

## Code map

```
web/
├── contracts/src/LuxorSettlement.sol    settlement target: routine cap, cart-hash keyed, payout to merchant
├── scripts/                             provisioning: Hedera, Bloxchain treasury, ENS, governance proofs, external buyer
└── src/
    ├── lib/ap2/                         canonical JSON, ES256 mandate signing/verification
    ├── lib/ens/                         ERC-7930, Universal Resolver reads, ENSIP-25/26/28/31 agent profiles
    ├── lib/agents/                      concierge (Gemini intent parsing), merchant, pricing, decision engine, orchestrator
    ├── lib/bloxchain/treasury.ts        governed settlement, review queue, owner actions, event log
    ├── lib/hedera/                      x402 resource server + paying client, HCS anchoring, mirror node
    ├── lib/client/                      shopper key (IndexedDB), checkout flow, local order store
    └── app/                             pages + API routes (a2a, x402, checkout, treasury, ledger, erc8004)
```

**Stack:** Next.js 16 (App Router), Tailwind v4, TypeScript, viem, `@bloxchain/sdk` 2.0.2 / `@bloxchain/contracts` 2.0.0, `@x402/*` 2.33, `@hiero-ledger/sdk`, Google Gemini.
