import official from "@bloxchain/contracts/official-deployed-addresses.json";
import {
  ENGINE_BLOX_EVENTS_ABI,
  GUARD_CONTROLLER_FUNCTION_SELECTORS as GC,
  GuardController,
  MetaTransactionSigner,
  TxAction,
  explainError,
  getOfficialBasicMint,
  metaTxDeadlineFor,
  readInnerOutcomes,
  resolveOfficialNetwork,
  txIdFromReceipt,
  txStatusName,
} from "@bloxchain/sdk";
import { ALL_ERROR_ABI } from "@bloxchain/sdk/abi";
import {
  createPublicClient,
  createWalletClient,
  encodeAbiParameters,
  formatEther,
  http,
  keccak256,
  toFunctionSelector,
  toHex,
  type Address,
  type Hex,
} from "viem";
import { privateKeyToAccount } from "viem/accounts";
import { sepolia } from "viem/chains";
import { SEPOLIA_RPC } from "@/lib/config";
import Settlement from "./LuxorSettlement.json";

/* ------------------------------------------------------------------ */
/* Policy constants                                                    */
/* ------------------------------------------------------------------ */

/** Treasury settlement rate on Sepolia: 1 USD = 1e11 wei (0.0000001 ETH). */
export const WEI_PER_USD = 100_000_000_000n;
/** Routine (agent-autonomous) ceiling, enforced by LuxorSettlement.routineCap. */
export const ROUTINE_CAP_USD = 1_000;

export const SIG_ROUTINE = "settleRoutine(bytes32)";
export const SIG_REVIEWED = "settleReviewed(bytes32)";
export const SEL_ROUTINE = toFunctionSelector(SIG_ROUTINE);
export const SEL_REVIEWED = toFunctionSelector(SIG_REVIEWED);
export const OP_ROUTINE = keccak256(toHex("MERCHANT_SETTLE_ROUTINE"));
export const OP_REVIEWED = keccak256(toHex("MERCHANT_SETTLE_REVIEWED"));
export const ROLE_AGENT = keccak256(toHex("SHOPPING_AGENT"));

export const SETTLEMENT_ABI = Settlement.abi;
export const SETTLEMENT_BYTECODE = Settlement.bytecode as Hex;

export function usdToWei(usd: number): bigint {
  return BigInt(Math.round(usd * 100)) * (WEI_PER_USD / 100n);
}

export const network = resolveOfficialNetwork(official as never, sepolia.id);
export const officialMint = getOfficialBasicMint(network);

/* ------------------------------------------------------------------ */
/* Clients                                                             */
/* ------------------------------------------------------------------ */

export const publicClient = createPublicClient({ chain: sepolia, transport: http(SEPOLIA_RPC) });

function key(name: string): Hex {
  const v = process.env[name];
  if (!v) throw new Error(`${name} is not configured`);
  return v as Hex;
}

export function treasuryConfig() {
  const account = process.env.BLOX_ACCOUNT_ADDRESS as Address | undefined;
  const settlement = process.env.LUXOR_SETTLEMENT_ADDRESS as Address | undefined;
  const rogue = process.env.ROGUE_MERCHANT_ADDRESS as Address | undefined;
  return { account, settlement, rogue, ready: !!(account && settlement && rogue) };
}

function ctx() {
  const cfg = treasuryConfig();
  if (!cfg.ready) throw new Error("Governed treasury is not deployed (run scripts/deploy-bloxchain-account.ts)");
  const account = cfg.account!;
  const transport = http(SEPOLIA_RPC);
  const agent = privateKeyToAccount(key("AGENT_PRIVATE_KEY"));
  const owner = privateKeyToAccount(key("OWNER_PRIVATE_KEY"));
  const broadcaster = privateKeyToAccount(key("BROADCASTER_PRIVATE_KEY"));
  const wc = (a: typeof agent) => createWalletClient({ account: a, chain: sepolia, transport });
  return {
    cfg,
    account,
    agent,
    owner,
    broadcaster,
    gcAgent: new GuardController(publicClient, wc(agent), account, sepolia),
    gcOwner: new GuardController(publicClient, wc(owner), account, sepolia),
    gcBroadcaster: new GuardController(publicClient, wc(broadcaster), account, sepolia),
    signer: new MetaTransactionSigner(publicClient, undefined, account, sepolia),
  };
}

const orderParams = (cartHash: Hex) => encodeAbiParameters([{ type: "bytes32" }], [cartHash]);

export type GovernedResult = {
  hash: Hex;
  txId: string | null;
  status: "COMPLETED" | "PENDING" | "CANCELLED" | "FAILED" | "REVERTED";
  reason?: string;
  amountWei: string;
  blockNumber?: string;
};

/* ------------------------------------------------------------------ */
/* 1. Allowed — agent signs, broadcaster relays, executes immediately  */
/* ------------------------------------------------------------------ */

export async function settleRoutine(cartHash: Hex, usd: number): Promise<GovernedResult> {
  const c = ctx();
  const value = usdToWei(usd);
  const mp = await c.gcAgent.createMetaTxParams(
    c.account,
    GC.REQUEST_AND_APPROVE_EXECUTION_SELECTOR,
    TxAction.SIGN_META_REQUEST_AND_APPROVE,
    await metaTxDeadlineFor(publicClient, 300n),
    0n,
    c.agent.address,
  );
  const unsigned = await c.signer.createUnsignedMetaTransactionForNew(
    {
      requester: c.agent.address,
      target: c.cfg.settlement!,
      value,
      gasLimit: 500_000n,
      operationType: OP_ROUTINE,
      executionSelector: SEL_ROUTINE,
      executionParams: orderParams(cartHash),
    },
    mp,
  );
  const signed = await c.signer.signMetaTransaction(unsigned, c.agent.address, process.env.AGENT_PRIVATE_KEY as Hex);
  const res = await c.gcBroadcaster.requestAndApproveExecution(signed, { from: c.broadcaster.address, gas: 3_000_000n });
  const rc = await res.wait();
  const outcome = readInnerOutcomes(rc, { address: c.account, abi: SETTLEMENT_ABI as never })[0];
  return {
    hash: res.hash,
    txId: outcome ? outcome.txId.toString() : null,
    status: outcome?.statusName === "COMPLETED" ? "COMPLETED" : "FAILED",
    reason: outcome?.failure?.errorName,
    amountWei: value.toString(),
    blockNumber: rc.blockNumber.toString(),
  };
}

/* ------------------------------------------------------------------ */
/* 2. Review-before-settle — agent can only *request*; owner decides   */
/* ------------------------------------------------------------------ */

export async function requestReview(cartHash: Hex, usd: number): Promise<GovernedResult> {
  const c = ctx();
  const value = usdToWei(usd);
  const res = await c.gcAgent.executeWithTimeLock(c.cfg.settlement!, value, SEL_REVIEWED, orderParams(cartHash), 500_000n, OP_REVIEWED, {
    from: c.agent.address,
    gas: 3_000_000n,
  });
  const rc = await res.wait();
  const txId = txIdFromReceipt(rc, { address: c.account });
  return { hash: res.hash, txId: txId?.toString() ?? null, status: "PENDING", amountWei: value.toString(), blockNumber: rc.blockNumber.toString() };
}

export async function ownerApprove(txId: bigint): Promise<GovernedResult> {
  const c = ctx();
  const mp = await c.gcOwner.createMetaTxParams(
    c.account,
    GC.APPROVE_TIMELOCK_EXECUTION_META_SELECTOR,
    TxAction.SIGN_META_APPROVE,
    await metaTxDeadlineFor(publicClient, 600n),
    0n,
    c.owner.address,
  );
  const unsigned = await c.gcOwner.generateUnsignedMetaTransactionForExisting(txId, mp);
  const signed = await c.signer.signMetaTransaction(unsigned, c.owner.address, process.env.OWNER_PRIVATE_KEY as Hex);
  const res = await c.gcBroadcaster.approveTimeLockExecutionWithMetaTx(signed, { from: c.broadcaster.address, gas: 3_000_000n });
  const rc = await res.wait();
  const outcome = readInnerOutcomes(rc, { address: c.account, abi: SETTLEMENT_ABI as never }).find((o) => o.txId === txId);
  return {
    hash: res.hash,
    txId: txId.toString(),
    status: outcome?.statusName === "COMPLETED" ? "COMPLETED" : "FAILED",
    reason: outcome?.failure?.errorName,
    amountWei: "0",
    blockNumber: rc.blockNumber.toString(),
  };
}

export async function ownerCancel(txId: bigint): Promise<GovernedResult> {
  const c = ctx();
  const res = await c.gcOwner.cancelTimeLockExecution(txId, { from: c.owner.address, gas: 2_000_000n });
  const rc = await res.wait();
  return { hash: res.hash, txId: txId.toString(), status: "CANCELLED", amountWei: "0", blockNumber: rc.blockNumber.toString() };
}

/* ------------------------------------------------------------------ */
/* 3. Rejected — rogue settlement target, reverted on-chain            */
/* ------------------------------------------------------------------ */

export async function rogueAttempt(usd = 480): Promise<GovernedResult> {
  const c = ctx();
  const value = usdToWei(usd);
  const fakeOrder = keccak256(toHex(`rogue:${Date.now()}`));
  // Skip pre-simulation so the guard decision is made — and recorded — on-chain.
  const res = await c.gcAgent.executeWithTimeLock(c.cfg.rogue!, value, SEL_REVIEWED, orderParams(fakeOrder), 500_000n, OP_REVIEWED, {
    from: c.agent.address,
    gas: 3_000_000n,
    simulationMode: "skip",
  });
  const rc = await publicClient.waitForTransactionReceipt({ hash: res.hash });
  let reason = "reverted";
  try {
    const tx = await publicClient.getTransaction({ hash: res.hash });
    await publicClient.call({ account: c.agent.address, to: c.account, data: tx.input, blockNumber: rc.blockNumber - 1n });
  } catch (e) {
    const ex = explainError(e, { abi: ALL_ERROR_ABI as never }) as { errorName?: string };
    if (ex?.errorName) reason = ex.errorName;
  }
  return {
    hash: res.hash,
    txId: null,
    status: rc.status === "reverted" ? "REVERTED" : "FAILED",
    reason,
    amountWei: value.toString(),
    blockNumber: rc.blockNumber.toString(),
  };
}

/* ------------------------------------------------------------------ */
/* Reads for the Treasury console                                      */
/* ------------------------------------------------------------------ */

export type ActivityRow = {
  txId: string;
  status: string;
  functionHash: string;
  kind: "routine" | "reviewed" | "config" | "other";
  requester: string;
  target: string;
  txHash: string;
  blockNumber: string;
};

export async function treasurySnapshot() {
  const cfg = treasuryConfig();
  if (!cfg.ready) return { ready: false as const, factory: officialMint.factory };
  const account = cfg.account!;
  const fromBlock = process.env.BLOX_DEPLOY_BLOCK ? BigInt(process.env.BLOX_DEPLOY_BLOCK) : "earliest";
  const [balance, logs, settlementBalance] = await Promise.all([
    publicClient.getBalance({ address: account }),
    publicClient.getLogs({ address: account, events: ENGINE_BLOX_EVENTS_ABI as never, fromBlock: fromBlock as bigint }),
    publicClient.getBalance({ address: (process.env.MERCHANT_PAYEE_ADDRESS as Address) ?? cfg.settlement! }),
  ]);
  const rows: ActivityRow[] = [];
  for (const l of logs as unknown as { eventName: string; args: Record<string, unknown>; transactionHash: Hex; blockNumber: bigint }[]) {
    if (l.eventName !== "TransactionEvent") continue;
    const fn = String(l.args.functionHash);
    rows.push({
      txId: String(l.args.txId),
      status: txStatusName(Number(l.args.status)),
      functionHash: fn,
      kind: fn === SEL_ROUTINE ? "routine" : fn === SEL_REVIEWED ? "reviewed" : String(l.args.target).toLowerCase() === account.toLowerCase() ? "config" : "other",
      requester: String(l.args.requester),
      target: String(l.args.target),
      txHash: l.transactionHash,
      blockNumber: l.blockNumber.toString(),
    });
  }
  // Latest status per txId wins.
  const latest = new Map<string, ActivityRow & { history: { status: string; txHash: string }[] }>();
  for (const r of rows) {
    const prev = latest.get(r.txId);
    const history = [...(prev?.history ?? []), { status: r.status, txHash: r.txHash }];
    latest.set(r.txId, { ...(prev ?? r), status: r.status, history, txHash: prev?.txHash ?? r.txHash });
  }
  let pending: string[] = [];
  try {
    const gc = new GuardController(publicClient, undefined, account, sepolia, privateKeyToAccount(key("OWNER_PRIVATE_KEY")).address);
    pending = (await gc.getPendingTransactions()).map(String);
  } catch {
    pending = [...latest.values()].filter((r) => r.status === "PENDING").map((r) => r.txId);
  }
  return {
    ready: true as const,
    account,
    settlement: cfg.settlement!,
    rogue: cfg.rogue!,
    factory: officialMint.factory,
    balanceEth: formatEther(balance),
    merchantReceivedEth: formatEther(settlementBalance),
    routineCapUsd: ROUTINE_CAP_USD,
    weiPerUsd: WEI_PER_USD.toString(),
    pending,
    activity: [...latest.values()].sort((a, b) => Number(b.txId) - Number(a.txId)),
    roles: {
      owner: process.env.OWNER_PRIVATE_KEY ? privateKeyToAccount(key("OWNER_PRIVATE_KEY")).address : null,
      agent: process.env.AGENT_PRIVATE_KEY ? privateKeyToAccount(key("AGENT_PRIVATE_KEY")).address : null,
      broadcaster: process.env.BROADCASTER_PRIVATE_KEY ? privateKeyToAccount(key("BROADCASTER_PRIVATE_KEY")).address : null,
    },
  };
}
