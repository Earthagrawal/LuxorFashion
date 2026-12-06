/**
 * Deploys the Luxor governed buyer treasury on Sepolia.
 *
 *  1. Mints a BasicAccount clone through the official BasicFactory
 *     (addresses read from @bloxchain/contracts official-deployed-addresses.json).
 *  2. Deploys LuxorSettlement (approved merchant) and a second, non-allowlisted
 *     settlement contract used to prove on-chain rejection.
 *  3. GuardController batch: registers settleRoutine/settleReviewed and
 *     allowlists only the Luxor settlement contract.
 *  4. RuntimeRBAC batch: SHOPPING_AGENT role may sign routine settlements and
 *     *request* reviewed ones; only the OWNER may approve/cancel reviewed ones;
 *     the BROADCASTER relays meta-transactions.
 *  5. Funds the account and gives the agent/broadcaster gas.
 *
 * Idempotent: each completed step is persisted to .env.local.
 *   npx tsx scripts/deploy-bloxchain-account.ts
 */
import { setEnv, need, log } from "./lib/env";
import official from "@bloxchain/contracts/official-deployed-addresses.json";
import {
  BasicFactory,
  GUARD_CONTROLLER_FUNCTION_SELECTORS as GC,
  GUARD_CONTROLLER_OPERATION_TYPES,
  GuardConfigActionType,
  GuardController,
  MetaTransactionSigner,
  RUNTIME_RBAC_FUNCTION_SELECTORS as RB,
  RUNTIME_RBAC_OPERATION_TYPES,
  RoleConfigActionType,
  RuntimeRBAC,
  TxAction as A,
  basicFactorySendGasLimit,
  encodeAddFunctionToRole,
  encodeAddTargetToWhitelist,
  encodeAddWallet,
  encodeCreateRole,
  encodeRegisterFunction,
  flowReadiness,
  formatFlowReadiness,
  getOfficialAddress,
  getOfficialBasicMint,
  guardConfigBatchExecutionParams,
  metaTxDeadlineFor,
  resolveOfficialNetwork,
  roleConfigBatchExecutionParams,
} from "@bloxchain/sdk";
import { createPublicClient, createWalletClient, formatEther, http, keccak256, parseEther, toHex, type Address, type Hex } from "viem";
import { generatePrivateKey, privateKeyToAccount } from "viem/accounts";
import { sepolia } from "viem/chains";
import Settlement from "../src/lib/bloxchain/LuxorSettlement.json";

const RPC = process.env.SEPOLIA_RPC_URL ?? "https://ethereum-sepolia-rpc.publicnode.com";
const WEI_PER_USD = 100_000_000_000n;
const ROUTINE_CAP_USD = 1_000n;

async function main() {
  if (!process.env.BROADCASTER_PRIVATE_KEY) setEnv("BROADCASTER_PRIVATE_KEY", generatePrivateKey(), "Meta-tx broadcaster / relayer (Sepolia)");
  if (!process.env.ROGUE_PAYEE_PRIVATE_KEY) setEnv("ROGUE_PAYEE_PRIVATE_KEY", generatePrivateKey(), "Unapproved merchant payee (rejection demo)");

  const ownerPk = need("OWNER_PRIVATE_KEY") as Hex;
  const agentPk = need("AGENT_PRIVATE_KEY") as Hex;
  const bcastPk = need("BROADCASTER_PRIVATE_KEY") as Hex;
  const owner = privateKeyToAccount(ownerPk);
  const agent = privateKeyToAccount(agentPk);
  const bcast = privateKeyToAccount(bcastPk);
  const merchantPayee = privateKeyToAccount(need("MERCHANT_PRIVATE_KEY") as Hex).address;
  const roguePayee = privateKeyToAccount(need("ROGUE_PAYEE_PRIVATE_KEY") as Hex).address;
  setEnv("MERCHANT_PAYEE_ADDRESS", merchantPayee);

  const transport = http(RPC);
  const pc = createPublicClient({ chain: sepolia, transport });
  const wc = (a: typeof owner) => createWalletClient({ account: a, chain: sepolia, transport });
  const ownerW = wc(owner);

  const bal = await pc.getBalance({ address: owner.address });
  log(`Owner ${owner.address}  balance ${formatEther(bal)} ETH`);
  if (bal < parseEther("0.02")) {
    console.error("✗ Fund the owner with at least 0.02 Sepolia ETH, then re-run.");
    process.exit(1);
  }

  const network = resolveOfficialNetwork(official as never, sepolia.id);
  const { factory: factoryAddress } = getOfficialBasicMint(network);
  const RBAC_DEFS = getOfficialAddress(network, "RuntimeRBACDefinitions");
  const GC_DEFS = getOfficialAddress(network, "GuardControllerDefinitions");
  log(`Official BasicFactory ${factoryAddress}`);

  /* 1 — mint */
  let account = process.env.BLOX_ACCOUNT_ADDRESS as Address | undefined;
  if (!account) {
    const factory = new BasicFactory(pc, ownerW, factoryAddress, sepolia, basicFactorySendGasLimit(network));
    const mint = await factory.cloneBlox(
      { initialOwner: owner.address, broadcaster: bcast.address, recovery: owner.address, timeLockPeriodSec: 86_400n },
      { from: owner.address },
    );
    const rc = await mint.wait();
    account = factory.cloneAddressFromReceipt(rc)! as Address;
    setEnv("BLOX_ACCOUNT_ADDRESS", account, "Governed BasicAccount (Bloxchain)");
    setEnv("BLOX_DEPLOY_BLOCK", rc.blockNumber.toString());
    setEnv("BLOX_MINT_TX", mint.hash);
    log(`✓ BasicAccount minted ${account}  tx ${mint.hash}`);
  } else log(`• BasicAccount ${account}`);

  /* 2 — settlement contracts */
  const deploy = async (payee: Address, envKey: string, label: string) => {
    if (process.env[envKey]) return process.env[envKey] as Address;
    const h = await ownerW.deployContract({
      abi: Settlement.abi,
      bytecode: Settlement.bytecode as Hex,
      args: [payee, ROUTINE_CAP_USD * WEI_PER_USD],
    });
    const addr = (await pc.waitForTransactionReceipt({ hash: h })).contractAddress!;
    setEnv(envKey, addr, label);
    log(`✓ ${label} ${addr}`);
    return addr;
  };
  const settlement = await deploy(merchantPayee, "LUXOR_SETTLEMENT_ADDRESS", "LuxorSettlement (allowlisted)");
  const rogue = await deploy(roguePayee, "ROGUE_MERCHANT_ADDRESS", "Unapproved settlement target");

  const gcOwner = new GuardController(pc, ownerW, account, sepolia);
  const gcB = new GuardController(pc, wc(bcast), account, sepolia);
  const rbacB = new RuntimeRBAC(pc, wc(bcast), account, sepolia);
  const signer = new MetaTransactionSigner(pc, undefined, account, sepolia);

  const ownerSigned = async (handlerSelector: Hex, execSelector: Hex, execParams: Hex, opType: Hex) => {
    const mp = await gcOwner.createMetaTxParams(account!, handlerSelector, A.SIGN_META_REQUEST_AND_APPROVE, await metaTxDeadlineFor(pc, 600n), 0n, owner.address);
    const u = await signer.createUnsignedMetaTransactionForNew(
      { requester: owner.address, target: account!, value: 0n, gasLimit: 0n, operationType: opType, executionSelector: execSelector, executionParams: execParams },
      mp,
    );
    return signer.signMetaTransaction(u, owner.address, ownerPk);
  };

  const SIG_R = "settleRoutine(bytes32)";
  const SIG_V = "settleReviewed(bytes32)";
  const SEL_R = "0x" + keccak256(toHex(SIG_R)).slice(2, 10);
  const SEL_V = "0x" + keccak256(toHex(SIG_V)).slice(2, 10);

  /* funding — gas for the agent + relayer, float for the treasury */
  const topUp = async (to: Address, min: bigint, amt: bigint, label: string) => {
    const b = await pc.getBalance({ address: to });
    if (b >= min) return;
    const h = await ownerW.sendTransaction({ to, value: amt });
    await pc.waitForTransactionReceipt({ hash: h });
    log(`✓ Funded ${label} with ${formatEther(amt)} ETH`);
  };
  await topUp(agent.address, parseEther("0.002"), parseEther("0.004"), "agent (gas)");
  await topUp(bcast.address, parseEther("0.002"), parseEther("0.004"), "broadcaster (gas)");
  await topUp(account, parseEther("0.0005"), parseEther("0.002"), "treasury");

  /* 3 — guard config */
  if (!process.env.BLOX_GUARD_TX) {
    const actions = [
      { actionType: GuardConfigActionType.REGISTER_FUNCTION, data: encodeRegisterFunction(pc, GC_DEFS, SIG_R, "MERCHANT_SETTLE_ROUTINE", [A.SIGN_META_REQUEST_AND_APPROVE, A.EXECUTE_META_REQUEST_AND_APPROVE]) },
      {
        actionType: GuardConfigActionType.REGISTER_FUNCTION,
        data: encodeRegisterFunction(pc, GC_DEFS, SIG_V, "MERCHANT_SETTLE_REVIEWED", [
          A.EXECUTE_TIME_DELAY_REQUEST,
          A.EXECUTE_TIME_DELAY_APPROVE,
          A.EXECUTE_TIME_DELAY_CANCEL,
          A.SIGN_META_APPROVE,
          A.SIGN_META_CANCEL,
          A.EXECUTE_META_APPROVE,
          A.EXECUTE_META_CANCEL,
        ]),
      },
      { actionType: GuardConfigActionType.ADD_TARGET_TO_WHITELIST, data: encodeAddTargetToWhitelist(pc, GC_DEFS, SEL_R as Hex, settlement) },
      { actionType: GuardConfigActionType.ADD_TARGET_TO_WHITELIST, data: encodeAddTargetToWhitelist(pc, GC_DEFS, SEL_V as Hex, settlement) },
    ];
    const meta = await ownerSigned(GC.GUARD_CONFIG_BATCH_META_SELECTOR, GC.GUARD_CONFIG_BATCH_EXECUTE_SELECTOR, guardConfigBatchExecutionParams(pc, GC_DEFS, actions), GUARD_CONTROLLER_OPERATION_TYPES.CONTROLLER_CONFIG_BATCH);
    const res = await gcB.guardConfigBatchRequestAndApprove(meta, { from: bcast.address, gas: 12_000_000n });
    await gcB.waitForTransactionAndAssertInner(res);
    setEnv("BLOX_GUARD_TX", res.hash);
    log(`✓ GuardController allowlist configured  tx ${res.hash}`);
  }

  /* 4 — roles */
  if (!process.env.BLOX_ROLES_TX) {
    const AGENT = keccak256(toHex("SHOPPING_AGENT"));
    const BC = keccak256(toHex("BROADCASTER_ROLE"));
    const OWN = keccak256(toHex("OWNER_ROLE"));
    const bm = (a: number[]) => a.reduce((b, x) => b | (1 << x), 0);
    const grant = (role: Hex, sel: Hex, acts: number[]) => ({
      actionType: RoleConfigActionType.ADD_FUNCTION_TO_ROLE,
      data: encodeAddFunctionToRole(pc, RBAC_DEFS, role, { functionSelector: sel, grantedActionsBitmap: bm(acts), handlerForSelectors: [sel] }),
    });
    const actions = [
      { actionType: RoleConfigActionType.CREATE_ROLE, data: encodeCreateRole(pc, RBAC_DEFS, "SHOPPING_AGENT", 1n) },
      { actionType: RoleConfigActionType.ADD_WALLET, data: encodeAddWallet(pc, RBAC_DEFS, AGENT, agent.address) },
      grant(AGENT, SEL_R as Hex, [A.SIGN_META_REQUEST_AND_APPROVE]),
      grant(AGENT, GC.REQUEST_AND_APPROVE_EXECUTION_SELECTOR, [A.SIGN_META_REQUEST_AND_APPROVE]),
      grant(BC, SEL_R as Hex, [A.EXECUTE_META_REQUEST_AND_APPROVE]),
      grant(AGENT, SEL_V as Hex, [A.EXECUTE_TIME_DELAY_REQUEST]),
      grant(AGENT, GC.EXECUTE_WITH_TIMELOCK_SELECTOR, [A.EXECUTE_TIME_DELAY_REQUEST]),
      grant(OWN, SEL_V as Hex, [A.SIGN_META_APPROVE, A.SIGN_META_CANCEL, A.EXECUTE_TIME_DELAY_APPROVE, A.EXECUTE_TIME_DELAY_CANCEL]),
      grant(BC, SEL_V as Hex, [A.EXECUTE_META_APPROVE, A.EXECUTE_META_CANCEL]),
    ];
    const meta = await ownerSigned(RB.ROLE_CONFIG_BATCH_META_SELECTOR, RB.ROLE_CONFIG_BATCH_EXECUTE_SELECTOR, roleConfigBatchExecutionParams(pc, RBAC_DEFS, actions), RUNTIME_RBAC_OPERATION_TYPES.ROLE_CONFIG_BATCH);
    const res = await rbacB.roleConfigBatchRequestAndApprove(meta, { from: bcast.address, gas: 30_000_000n });
    await rbacB.waitForTransactionAndAssertInner(res);
    setEnv("BLOX_ROLES_TX", res.hash);
    log(`✓ RuntimeRBAC roles configured  tx ${res.hash}`);

    const ready = await flowReadiness(gcOwner, {
      selector: SEL_R as Hex,
      targets: [settlement],
      roles: [
        { role: AGENT, actions: [A.SIGN_META_REQUEST_AND_APPROVE] },
        { role: BC, actions: [A.EXECUTE_META_REQUEST_AND_APPROVE] },
      ],
    });
    log(formatFlowReadiness(ready));
  }

  log("\nDone. Treasury is live:");
  log(`  https://sepolia.etherscan.io/address/${account}`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
