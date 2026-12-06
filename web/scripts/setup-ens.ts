/**
 * ENSv2 (Sepolia) identity for the Luxor agent fleet.
 *
 *   npx tsx scripts/setup-ens.ts register   # luxorfashion.eth + resolver + subregistry + subnames
 *   npx tsx scripts/setup-ens.ts erc8004    # register both agents in the ERC-8004 AgentIdentity registry
 *   npx tsx scripts/setup-ens.ts records    # write ENSIP-25/26/28/31 + AP2 records for every agent
 *   npx tsx scripts/setup-ens.ts spawn <label>   # add another agent subname to the fleet
 *
 * Records written per agent (one multicall on the owner's PermissionedResolver):
 *   ENSIP-26  agent-context, agent-endpoint[a2a|web|x402]
 *   ENSIP-25  agent-registration[<erc7930 registry>][<agentId>] = "1"  (+ agent-registry pointer)
 *   ENSIP-28  accounts[<chain>] (abi-encoded list) + accounts[<chain>][<acct>] = abi.encode(expiresAt, EIP-712 consent sig)
 *   ENSIP-31  payment-preference = ERC-7930 entries (Hedera USDC, Sepolia ETH)
 *   AP2       ap2-signing-jwk (merchant CartMandate verification key)
 */
import { setEnv, need, log } from "./lib/env";
import {
  createPublicClient,
  createWalletClient,
  decodeEventLog,
  encodeAbiParameters,
  encodeFunctionData,
  http,
  keccak256,
  parseAbi,
  stringToBytes,
  toHex,
  zeroAddress,
  zeroHash,
  type Address,
  type Hex,
} from "viem";
import { privateKeyToAccount } from "viem/accounts";
import { sepolia } from "viem/chains";
import { labelhash, namehash, normalize, packetToBytes } from "viem/ens";
import { encodeEvm } from "../src/lib/ens/erc7930";
import { ensip28TypedData } from "../src/lib/ens/resolve";
import { publicFromPrivate } from "../src/lib/ap2/mandates";

const RPC = process.env.SEPOLIA_RPC_URL ?? "https://ethereum-sepolia-rpc.publicnode.com";
const A = {
  registrar: "0xf633e7fc17e2bbe0d0965d18ec1821dcb754a3d3",
  ethRegistry: "0xd4ebcbbdf463c9c45784603db0ddd499bc44a8b4",
  usdc: "0x240b0316df57887dbbe58b586508b19e633a14aa",
  factory: "0xda70306c98e97ece36f997a21368e53298572991",
  resolverImpl: "0x115eb53F0c60696633855F90b138178Fb40b2b2C",
  userRegistryImpl: "0x9BD8a88719068D09ecee662f36C0E3856708366a",
  erc8004: "0x8004A818BFB912233c491871b3d84c89A494BD9e",
} as const;

const registrarAbi = parseAbi([
  "function isAvailable(string label) view returns (bool)",
  "function getRegisterPrice(string label, uint64 duration, address paymentToken) view returns (uint256 base, uint256 premium)",
  "function makeCommitment(string label, address owner, bytes32 secret, address subregistry, address resolver, uint64 duration, bytes32 referrer) pure returns (bytes32)",
  "function commit(bytes32 commitment)",
  "function register(string label, address owner, bytes32 secret, address subregistry, address resolver, uint64 duration, address paymentToken, bytes32 referrer) returns (uint256 tokenId)",
]);
const erc20Abi = parseAbi(["function mint(address to, uint256 amount)", "function approve(address spender, uint256 value) returns (bool)"]);
const factoryAbi = parseAbi(["function deployProxy(address implementation, uint256 salt, bytes data) returns (address proxy)"]);
const userRegistryAbi = parseAbi([
  "function initialize((address account, uint256 roleBitmap)[] grants)",
  "function register(string label, address owner, address registry, address resolver, uint256 roleBitmap, uint64 expiry) returns (uint256)",
  "function setParent(address parent, string label)",
  "function getExpiry(uint256 anyId) view returns (uint64)",
]);
const resolverAbi = parseAbi([
  "function initialize((address account, uint256 roleBitmap)[] grants, bytes[] calls)",
  "function setText(bytes name, string key, string value)",
  "function setAddress(bytes name, uint256 coinType, bytes addressBytes)",
  "function setData(bytes name, string key, bytes value)",
  "function multicall(bytes[] calls) returns (bytes[] results)",
]);
const erc8004Abi = parseAbi([
  "function register(string agentURI) returns (uint256 agentId)",
  "event Transfer(address indexed from, address indexed to, uint256 indexed tokenId)",
]);

const ALL_ROLES = BigInt("0x" + "1".repeat(64));
const R = (b: bigint) => 1n << b;
const SUBNAME_ROLES =
  R(12n) | R(16n) | R(20n) | R(24n) | (R(12n) << 128n) | (R(16n) << 128n) | (R(20n) << 128n) | (R(24n) << 128n) | (R(28n) << 128n);
const DURATION = 31536000n;

const PARENT = process.env.NEXT_PUBLIC_ENS_PARENT ?? "luxorfashion.eth";
const LABEL = PARENT.replace(/\.eth$/, "");
const dns = (n: string) => toHex(packetToBytes(n));
const salt = (tag: string, x: Hex, t: "address" | "bytes32") =>
  BigInt(keccak256(encodeAbiParameters([{ type: "bytes32" }, { type: t }, { type: "uint256" }], [keccak256(stringToBytes(tag)), x, 0n])));

const ownerPk = need("OWNER_PRIVATE_KEY") as Hex;
const owner = privateKeyToAccount(ownerPk);
const pub = createPublicClient({ chain: sepolia, transport: http(RPC) });
const wal = createWalletClient({ chain: sepolia, transport: http(RPC), account: owner });

async function send(req: { address: Address; abi: readonly unknown[]; functionName: string; args: readonly unknown[] }) {
  const { request } = await pub.simulateContract({ account: owner, ...req } as never);
  const hash = await wal.writeContract(request as never);
  const rc = await pub.waitForTransactionReceipt({ hash });
  log(`  ${req.functionName} ${rc.status} ${hash}`);
  if (rc.status !== "success") throw new Error(`${req.functionName} reverted`);
  return rc;
}

async function deployProxy(impl: Address, s: bigint, init: Hex): Promise<Address> {
  const args = [impl, s, init] as const;
  const { result } = await pub.simulateContract({ account: owner, address: A.factory, abi: factoryAbi, functionName: "deployProxy", args });
  await send({ address: A.factory, abi: factoryAbi, functionName: "deployProxy", args });
  return result;
}

/* ------------------------------------------------------------------ */

async function register() {
  log(`Registering ${PARENT} for ${owner.address}`);
  let resolver = process.env.ENS_RESOLVER as Address | undefined;
  if (!resolver) {
    resolver = await deployProxy(
      A.resolverImpl,
      salt("OwnedResolver", owner.address, "address"),
      encodeFunctionData({ abi: resolverAbi, functionName: "initialize", args: [[{ account: owner.address, roleBitmap: ALL_ROLES }], []] }),
    );
    setEnv("ENS_RESOLVER", resolver, "ENSv2 PermissionedResolver (owned)");
  }
  let sub = process.env.ENS_SUBREGISTRY as Address | undefined;
  if (!sub) {
    sub = await deployProxy(
      A.userRegistryImpl,
      salt("UserRegistry", namehash(PARENT), "bytes32"),
      encodeFunctionData({ abi: userRegistryAbi, functionName: "initialize", args: [[{ account: owner.address, roleBitmap: ALL_ROLES }]] }),
    );
    setEnv("ENS_SUBREGISTRY", sub, "ENSv2 UserRegistry for subnames");
  }
  log(`  resolver ${resolver}\n  subregistry ${sub}`);

  const available = await pub.readContract({ address: A.registrar, abi: registrarAbi, functionName: "isAvailable", args: [LABEL] });
  if (available) {
    const [base, premium] = await pub.readContract({ address: A.registrar, abi: registrarAbi, functionName: "getRegisterPrice", args: [LABEL, DURATION, A.usdc] });
    await send({ address: A.usdc, abi: erc20Abi, functionName: "mint", args: [owner.address, base + premium + 1_000000n] });
    const secret = keccak256(toHex(`${LABEL}-${Date.now()}-${Math.random()}`));
    const commitment = await pub.readContract({
      address: A.registrar,
      abi: registrarAbi,
      functionName: "makeCommitment",
      args: [LABEL, owner.address, secret, sub, resolver, DURATION, zeroHash],
    });
    await send({ address: A.registrar, abi: registrarAbi, functionName: "commit", args: [commitment] });
    log("  waiting 75s for commitment to mature…");
    await new Promise((r) => setTimeout(r, 75_000));
    await send({ address: A.usdc, abi: erc20Abi, functionName: "approve", args: [A.registrar, base + premium] });
    await send({
      address: A.registrar,
      abi: registrarAbi,
      functionName: "register",
      args: [LABEL, owner.address, secret, sub, resolver, DURATION, A.usdc, zeroHash],
    });
    await send({ address: sub, abi: userRegistryAbi, functionName: "setParent", args: [A.ethRegistry, LABEL] });
    log(`✓ ${PARENT} registered`);
  } else log(`• ${PARENT} already registered`);

  for (const s of ["merchant", "concierge"]) await spawn(s, true);
}

async function spawn(label: string, quiet = false) {
  const sub = need("ENS_SUBREGISTRY") as Address;
  const resolver = need("ENS_RESOLVER") as Address;
  const name = `${label}.${PARENT}`;
  // Ask the subregistry directly — a resolver lookup would fall back to the parent's (wildcard) resolver.
  const subExpiry = await pub.readContract({ address: sub, abi: userRegistryAbi, functionName: "getExpiry", args: [BigInt(labelhash(label))] }).catch(() => 0n);
  if (subExpiry > BigInt(Math.floor(Date.now() / 1000))) {
    if (!quiet) log(`• ${name} already exists`);
    else log(`• ${name}`);
    return;
  }
  const expiry = await pub.readContract({ address: A.ethRegistry, abi: userRegistryAbi, functionName: "getExpiry", args: [BigInt(labelhash(LABEL))] });
  await send({ address: sub, abi: userRegistryAbi, functionName: "register", args: [label, owner.address, zeroAddress, resolver, SUBNAME_ROLES, expiry] });
  log(`✓ spawned ${name}`);
}

/* ------------------------------------------------------------------ */

async function erc8004() {
  const app = need("NEXT_PUBLIC_APP_URL").replace(/\/$/, "");
  for (const [agent, envKey] of [
    ["merchant", "ERC8004_MERCHANT_ID"],
    ["concierge", "ERC8004_CONCIERGE_ID"],
  ] as const) {
    if (process.env[envKey]) {
      log(`• ${agent} agentId ${process.env[envKey]}`);
      continue;
    }
    const rc = await send({ address: A.erc8004, abi: erc8004Abi, functionName: "register", args: [`${app}/api/erc8004/${agent}`] });
    const t = rc.logs
      .map((l) => {
        try {
          return decodeEventLog({ abi: erc8004Abi, data: l.data, topics: l.topics });
        } catch {
          return null;
        }
      })
      .find((e) => e?.eventName === "Transfer");
    const id = (t?.args as { tokenId: bigint }).tokenId.toString();
    setEnv(envKey, id, `ERC-8004 agentId (${agent})`);
    log(`✓ ${agent} registered in ERC-8004 AgentIdentity as #${id}`);
  }
}

/* ------------------------------------------------------------------ */

const HEDERA_TESTNET = 296;
const HEDERA_USDC_EVM = "0x000000000000000000000000000000000006895a"; // 0.0.429274 long-zero address

async function consent(name: string, chainId: number, pk: Hex) {
  const acct = privateKeyToAccount(pk);
  const expiresAt = BigInt(Math.floor(Date.now() / 1000) + 365 * 24 * 3600);
  const td = ensip28TypedData(namehash(name), chainId, acct.address, expiresAt);
  const sig = await acct.signTypedData(td);
  return { account: acct.address, proof: encodeAbiParameters([{ type: "uint256" }, { type: "bytes" }], [expiresAt, sig]) };
}

async function records() {
  const resolver = need("ENS_RESOLVER") as Address;
  const app = need("NEXT_PUBLIC_APP_URL").replace(/\/$/, "");
  const registry = encodeEvm(sepolia.id, A.erc8004);
  const merchantJwk = publicFromPrivate(JSON.parse(need("MERCHANT_AP2_JWK")) as JsonWebKey);

  const agents = [
    {
      name: `merchant.${PARENT}`,
      addr: need("LUXOR_SETTLEMENT_ADDRESS"),
      agentId: process.env.ERC8004_MERCHANT_ID,
      description: "Luxor merchant agent — live luxury inventory, AP2 CartMandates, paid price signals.",
      context: [
        "# Luxor Merchant Agent",
        "Sells curated luxury apparel. Accepts AP2 IndentMandates over A2A JSON-RPC and returns ES256-signed CartMandates.",
        "Verify cart signatures with the `ap2-signing-jwk` text record. Live price signals are sold over x402 (Hedera USDC).",
        "Settlement on Sepolia goes to this name's ETH address (LuxorSettlement), keyed by CartMandate hash.",
      ].join("\n"),
      endpoints: { a2a: `${app}/api/a2a/merchant`, web: app, x402: `${app}/api/x402/merchant-signal` },
      extraText: { "ap2-signing-jwk": JSON.stringify(merchantJwk) },
      accounts: [
        { chainId: sepolia.id, pk: need("MERCHANT_PRIVATE_KEY") as Hex },
        { chainId: HEDERA_TESTNET, pk: need("HEDERA_MERCHANT_KEY") as Hex },
      ],
      preference: [encodeEvm(HEDERA_TESTNET, HEDERA_USDC_EVM), encodeEvm(sepolia.id, null)],
    },
    {
      name: `concierge.${PARENT}`,
      addr: privateKeyToAccount(need("AGENT_PRIVATE_KEY") as Hex).address,
      agentId: process.env.ERC8004_CONCIERGE_ID,
      description: "Luxor concierge — autonomous luxury shopping agent. Hire it over x402.",
      context: [
        "# Luxor Concierge",
        "Autonomous shopping agent. Discovers merchants on ENS, buys price signals over x402, and settles through a Bloxchain-governed treasury.",
        "Paid curation: POST agent-endpoint[x402] with {query, target_price?}; price adapts to treasury health (Hedera testnet USDC).",
        "Every mandate hash, decision and P&L entry is anchored to its HCS topic.",
      ].join("\n"),
      endpoints: { web: app, x402: `${app}/api/x402/concierge` },
      extraText: { "hcs-topic": process.env.HCS_TOPIC_ID ?? "", "governed-account": process.env.BLOX_ACCOUNT_ADDRESS ?? "" },
      accounts: [
        { chainId: sepolia.id, pk: need("AGENT_PRIVATE_KEY") as Hex },
        { chainId: HEDERA_TESTNET, pk: need("HEDERA_AGENT_KEY") as Hex },
      ],
      preference: [encodeEvm(HEDERA_TESTNET, HEDERA_USDC_EVM)],
    },
  ];

  const calls: Hex[] = [];
  const text = (n: string, k: string, v: string) => calls.push(encodeFunctionData({ abi: resolverAbi, functionName: "setText", args: [dns(n), k, v] }));
  const data = (n: string, k: string, v: Hex) => calls.push(encodeFunctionData({ abi: resolverAbi, functionName: "setData", args: [dns(n), k, v] }));

  for (const a of agents) {
    text(a.name, "description", a.description);
    text(a.name, "url", a.endpoints.web);
    text(a.name, "avatar", `${app}/icon.svg`);
    text(a.name, "agent-context", a.context);
    for (const [k, v] of Object.entries(a.endpoints)) text(a.name, `agent-endpoint[${k}]`, v);
    for (const [k, v] of Object.entries(a.extraText)) if (v) text(a.name, k, v);
    calls.push(encodeFunctionData({ abi: resolverAbi, functionName: "setAddress", args: [dns(a.name), 60n, a.addr as Hex] }));
    if (a.agentId) {
      text(a.name, `agent-registration[${registry}][${a.agentId}]`, "1");
      text(a.name, "agent-registry", `${registry}:${a.agentId}`);
    }
    const byChain = new Map<number, { account: Address; proof: Hex }[]>();
    for (const acc of a.accounts) {
      const c = await consent(a.name, acc.chainId, acc.pk);
      byChain.set(acc.chainId, [...(byChain.get(acc.chainId) ?? []), c]);
    }
    for (const [chainId, list] of byChain) {
      data(a.name, `accounts[${chainId}]`, encodeAbiParameters(list.map(() => ({ type: "address" as const })), list.map((l) => l.account)));
      for (const l of list) data(a.name, `accounts[${chainId}][${l.account.toLowerCase()}]`, l.proof);
    }
    data(a.name, "payment-preference", `0x${a.preference.map((p) => p.slice(2)).join("")}`);
  }
  text(PARENT, "description", "Luxor — agentic luxury commerce. Agent fleet: merchant, concierge.");
  text(PARENT, "url", app);
  text(PARENT, "avatar", `${app}/icon.svg`);

  log(`Writing ${calls.length} records in one multicall…`);
  await send({ address: resolver, abi: resolverAbi, functionName: "multicall", args: [calls] });
  log("✓ ENS records live. Verify at /agents or https://sepolia.app.ens.domains/" + PARENT);
}

const cmd = process.argv[2];
const run = { register, erc8004, records, spawn: () => spawn(process.argv[3] ?? "") }[cmd as "register"];
if (!run) {
  console.log("usage: setup-ens.ts register | erc8004 | records | spawn <label>");
  process.exit(1);
}
run().catch((e) => {
  console.error(e);
  process.exit(1);
});
