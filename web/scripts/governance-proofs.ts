/**
 * Exercises the governed treasury end to end on Sepolia:
 *   1. allowed  — routine settlement within the cap, executed immediately
 *   2. held     — review-tier settlement queued, then owner-approved
 *   3. held     — review-tier settlement queued, then owner-cancelled
 *   4. rejected — payment to an un-allowlisted payee, reverted by the guard
 *
 *   npx tsx scripts/governance-proofs.ts [allowed|approve|cancel|rogue|cancel-pending]...
 */
import { log, setEnv } from "./lib/env";
import { keccak256, toHex, type Hex } from "viem";
import { ownerApprove, ownerCancel, requestReview, rogueAttempt, settleRoutine, treasurySnapshot } from "../src/lib/bloxchain/treasury";

const tx = (h: string) => `https://sepolia.etherscan.io/tx/${h}`;
const order = (tag: string) => keccak256(toHex(`luxor:${tag}:${Date.now()}`)) as Hex;

async function main() {
  const which = process.argv.slice(2);
  const run = (k: string) => (which.length === 0 && k !== "cancel-pending") || which.includes(k);

  if (run("allowed")) {
    const r = await settleRoutine(order("routine"), 640);
    log(`1 allowed   ${r.status} txId=${r.txId} ${r.reason ?? ""}  ${tx(r.hash)}`);
    if (r.status === "COMPLETED") setEnv("PROOF_ALLOWED_TX", r.hash);
  }
  if (run("approve")) {
    const q = await requestReview(order("review-approve"), 2480);
    log(`2 held      ${q.status} txId=${q.txId}  ${tx(q.hash)}`);
    const a = await ownerApprove(BigInt(q.txId!));
    log(`  approved  ${a.status} ${a.reason ?? ""}  ${tx(a.hash)}`);
    if (a.status === "COMPLETED") {
      setEnv("PROOF_REVIEW_TX", q.hash);
      setEnv("PROOF_APPROVE_TX", a.hash);
    }
  }
  if (run("cancel")) {
    const q = await requestReview(order("review-cancel"), 3150);
    log(`3 held      ${q.status} txId=${q.txId}  ${tx(q.hash)}`);
    const c = await ownerCancel(BigInt(q.txId!));
    log(`  cancelled ${c.status}  ${tx(c.hash)}`);
    setEnv("PROOF_CANCEL_TX", c.hash);
  }
  if (which.includes("cancel-pending")) {
    for (const id of (await treasurySnapshot()).pending ?? []) {
      const c = await ownerCancel(BigInt(id));
      log(`  cancelled #${id}  ${tx(c.hash)}`);
    }
  }
  if (run("rogue")) {
    const r = await rogueAttempt();
    log(`4 rejected  ${r.status} (${r.reason})  ${tx(r.hash)}`);
    setEnv("PROOF_REJECTED_TX", r.hash);
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
