# Bloxchain Protocol: Builder Feedback

**Project:** Luxor, an agentic luxury commerce app ([live](https://luxor-agentic.vercel.app) · [code](web/))
**Packages:** `@bloxchain/sdk` 2.0.2, `@bloxchain/contracts` 2.0.0 · Sepolia · official `BasicFactory` `0xd0B7fb73518a6F02A06213c909EcB9F410C48Da8`
**Governed account:** [`0xfb49ed5E7Ef6be6506c0864329EEAb9718b8b2A0`](https://sepolia.etherscan.io/address/0xfb49ed5E7Ef6be6506c0864329EEAb9718b8b2A0)

## What we built on Bloxchain

A shopping agent spends from one BasicAccount under a policy the owner signed:

- **`settleRoutine(bytes32)`:** agent-signed meta-transaction, relayed by a broadcaster, executes immediately.
- **`settleReviewed(bytes32)`:** the agent can only *request* it. It stays time-locked until the owner meta-approves or cancels.
- **Allowlist:** only our `LuxorSettlement` contract is allowlisted for those selectors. Payment to any other target reverts (`TargetNotWhitelisted`), and we record that rejection on-chain.

Setup is two owner-signed batches: GuardController `REGISTER_FUNCTION` + `ADD_TARGET_TO_WHITELIST`, then RuntimeRBAC `CREATE_ROLE` / `ADD_WALLET` / `ADD_FUNCTION_TO_ROLE`. The README lists every transaction.

## What worked well

- **`waitForTransactionAndAssertInner` / `readInnerOutcomes`.** This was the most valuable part of the SDK for us. Twice, a transaction mined with `status: success` while the inner work had failed. Without these helpers we would have shipped a broken treasury that looked healthy. The module doc in `tx-inner-status.ts` explains the problem well.
- **`flowReadiness` + `formatFlowReadiness`.** One call told us whether a selector's schema, allowlist and role grants were complete (`flow 0x0e102656: OPEN`). We use it as the last step of our deploy script.
- **`MetaTransactionSigner`.** It cleanly separates *who authorizes* from *who pays gas*. The owner never needs ETH for configuration, and the agent never needs it for routine spend.
- **`simulationMode: "skip"`.** It let us send a policy violation on purpose so the guard's rejection lands on-chain as a reverted transaction. That is exactly what governance demos need.
- **`ENGINE_BLOX_EVENTS_ABI` exported from the SDK.** `TransactionEvent` is declared on the library, so it doesn't appear in the account ABI. Having the SDK export it saved us from transcribing it by hand. We build the Treasury activity log from it.
- **Official deployed addresses shipped in `@bloxchain/contracts`.** We had no hunting for factory addresses, and our mint used the official factory directly.

## Friction, with suggestions

### 1. Gas for configuration batches is hard to guess, and failures are silent
- **Guard config batch** (2 function registrations + 2 allowlist entries): with a 3M limit the *outer* transaction reverted after using 2.9M. It succeeded at 12M.
- **RBAC batch** (1 role, 1 wallet, 7 grants): with a 15M limit the outer transaction succeeded but the inner record was `FAILED` with revert data `0x`. That was an out-of-gas inside the caught call. It succeeded at 30M.

**Suggestion:**
- Provide an `estimateBatchGas(actions)` helper, or document roughly what each action type costs.
- When the caught inner revert data is empty and `gasleft()` is nearly zero, emit or decode it as a distinct `InnerOutOfGas` reason rather than `Unknown`. An empty revert tells the builder nothing.

### 2. The execution `gasLimit` in `TxParams` fails silently when it is too low
We set `gasLimit: 120_000` for `settleRoutine`, which is one SSTORE, one event and one ETH transfer. Every routine settlement mined with an inner status of `FAILED` and result `0x`. A direct `eth_estimateGas` from the account address needed about 334k. Because the failure is caught, the shopper's order *looked* processed until we checked inner outcomes.

**Suggestion:**
- Give `createUnsignedMetaTransactionForNew` / `executeWithTimeLock` an option to estimate the inner call from the account address and set `gasLimit` automatically, with a margin.
- At minimum, warn when the supplied limit is below such an estimate.

### 3. Relayer funding order in setup
Our first deploy failed on the guard batch with "insufficient funds" because we funded the broadcaster *after* configuration. That is obvious in hindsight. Still, a setup checklist that notes the broadcaster must hold ETH before the first `*RequestAndApprove` would save new builders a failed run. (`flowReadiness` could also report the broadcaster's balance.)

### 4. No amount limits in policy
GuardController allowlists by target and selector, but nothing limits `value`. To enforce "the agent may spend up to $1,000 autonomously", we had to put the cap in our own target contract (`LuxorSettlement.routineCap`). For agent spending, a per-selector or per-role value cap, ideally per period, would be the most requested primitive. It would let the policy sit entirely in the governed account instead of being split across the target.

### 5. Plain native transfers can't be governed by payee
The allowlist is keyed by `(selector, target)`, so a bare ETH transfer to a payee address can't be allowlisted the same way. We route all payments through a settlement contract, which also gave us a cart-hash-keyed audit event, so this worked out for us. But a native-transfer allowlist (payee set + cap) would make simple "pay this vendor" agents much easier.

### 6. ESM-only SDK
`@bloxchain/sdk` is ESM-only. Running our scripts with `tsx` in a CommonJS package failed with `ERR_PACKAGE_PATH_NOT_EXPORTED` until we set `"type": "module"`. Either a CJS build or a one-line note in the README install section would help.

### 7. Time-lock minimum
The time-lock minimum is 1 day. That suits production governance, but you can't show a full *request → wait → execute* cycle within a hackathon or a demo video. Meta-approve bypasses the wait, which is what we demo. A testnet-only shorter minimum, or a factory option, would let builders also show the pure time-delay path.

### 8. Docs: txId on request-and-approve
The SDK note that request-and-approve signs `txId = 0` and the ledger id is assigned on creation (read it back with `txIdFromReceipt`) is important, and easy to miss. It deserves a callout in the quick-start, next to the meta-transaction example.

## Summary

The protocol's model fits agent spending well. Role-scoped signing, relayed execution, time-locked escalation and on-chain rejection map one-to-one onto "the agent shops, the contract decides". The inner-outcome helpers are excellent. Most of our time went to gas sizing and silent inner failures. Gas estimation helpers, a distinct out-of-gas reason, and a native value cap in policy would remove nearly all of the friction we hit.
