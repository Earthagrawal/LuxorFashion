import {
  createPublicClient,
  decodeAbiParameters,
  decodeFunctionResult,
  encodeFunctionData,
  toHex,
  hashTypedData,
  http,
  isAddressEqual,
  namehash,
  recoverAddress,
  type Address,
  type Hex,
} from "viem";
import { sepolia } from "viem/chains";
import { normalize } from "viem/ens";
import { SEPOLIA_RPC } from "@/lib/config";
import { decodeList, describeChain, type InteropAddress } from "./erc7930";

export const sepoliaClient = createPublicClient({ chain: sepolia, transport: http(SEPOLIA_RPC) });

const DATA_ABI = [
  {
    type: "function",
    name: "data",
    stateMutability: "view",
    inputs: [
      { name: "node", type: "bytes32" },
      { name: "key", type: "string" },
    ],
    outputs: [{ type: "bytes" }],
  },
] as const;

const ERC1271_ABI = [
  {
    type: "function",
    name: "isValidSignature",
    stateMutability: "view",
    inputs: [
      { name: "hash", type: "bytes32" },
      { name: "signature", type: "bytes" },
    ],
    outputs: [{ type: "bytes4" }],
  },
] as const;

/* ------------------------------------------------------------------ */

export type AgentEndpoints = Partial<Record<"a2a" | "mcp" | "web" | "x402", string>>;

export type OwnedAccount = {
  chainId: number;
  account: Address;
  expiresAt: number | null;
  verified: boolean;
  reason?: string;
};

export type AgentProfile = {
  name: string;
  node: Hex;
  resolver: Address | null;
  address: Address | null;
  context: string | null;
  endpoints: AgentEndpoints;
  ap2Jwk: string | null;
  description: string | null;
  avatar: string | null;
  registration: { key: string; registry: string; agentId: string; verified: boolean } | null;
  ownedAccounts: OwnedAccount[];
  paymentPreference: { raw: Hex | null; entries: (InteropAddress & { label: string })[]; error?: string };
  resolvedAt: string;
};

export function ensip25Key(registryInterop: string, agentId: string): string {
  if (/[[\]]/.test(agentId)) throw new Error("agentId must not contain brackets");
  return `agent-registration[${registryInterop.toLowerCase()}][${agentId}]`;
}

export async function readText(name: string, key: string): Promise<string | null> {
  try {
    return await sepoliaClient.getEnsText({ name: normalize(name), key });
  } catch {
    return null;
  }
}

const UNIVERSAL_RESOLVER = "0xeEeEEEeE14D718C2B47D9923Deab1335E144EeEe" as const;
const UR_ABI = [
  {
    type: "function",
    name: "resolve",
    stateMutability: "view",
    inputs: [
      { name: "name", type: "bytes" },
      { name: "data", type: "bytes" },
    ],
    outputs: [{ type: "bytes" }, { type: "address" }],
  },
] as const;

/** DNS wire-format encoding of an ENS name. */
export function dnsEncode(name: string): Hex {
  const parts = name.split(".").filter(Boolean);
  const bytes: number[] = [];
  for (const p of parts) {
    const b = new TextEncoder().encode(p);
    bytes.push(b.length, ...b);
  }
  bytes.push(0);
  return toHex(new Uint8Array(bytes));
}

/**
 * ENSIP-24 `data(node,key)` read. ENSv2 permissioned resolvers answer only
 * through `resolve(name, calldata)`, so the read goes via the Universal Resolver.
 */
export async function readData(name: string, node: Hex, key: string): Promise<Hex | null> {
  try {
    const [res] = await sepoliaClient.readContract({
      address: UNIVERSAL_RESOLVER,
      abi: UR_ABI,
      functionName: "resolve",
      args: [dnsEncode(name), encodeFunctionData({ abi: DATA_ABI, functionName: "data", args: [node, key] })],
    });
    const v = decodeFunctionResult({ abi: DATA_ABI, functionName: "data", data: res });
    return v && v !== "0x" ? v : null;
  } catch {
    return null;
  }
}

/* ---------------------- ENSIP-28 consent ---------------------- */

export function ensip28TypedData(node: Hex, accountChainId: number, account: Address, expiresAt: bigint, nameChainId = sepolia.id) {
  return {
    domain: { name: "ENS Name Owned Accounts", version: "1", chainId: nameChainId },
    types: {
      Consent: [
        { name: "node", type: "bytes32" },
        { name: "accountChainId", type: "uint256" },
        { name: "account", type: "address" },
        { name: "expiresAt", type: "uint256" },
      ],
    },
    primaryType: "Consent" as const,
    message: { node, accountChainId: BigInt(accountChainId), account, expiresAt },
  };
}

async function verifyOwnedAccount(name: string, node: Hex, chainId: number, account: Address): Promise<OwnedAccount> {
  const proof = await readData(name, node, `accounts[${chainId}][${account.toLowerCase()}]`);
  if (!proof) return { chainId, account, expiresAt: null, verified: false, reason: "no consent proof" };
  try {
    const [expiresAt, signature] = decodeAbiParameters([{ type: "uint256" }, { type: "bytes" }], proof);
    const now = BigInt(Math.floor(Date.now() / 1000));
    const exp = Number(expiresAt);
    if (expiresAt === 0n || signature === "0x") return { chainId, account, expiresAt: exp, verified: false, reason: "empty proof" };
    if (now >= expiresAt) return { chainId, account, expiresAt: exp, verified: false, reason: "consent expired" };
    if (expiresAt > now + 2n * 365n * 24n * 3600n) return { chainId, account, expiresAt: exp, verified: false, reason: "expiry too far" };
    const hash = hashTypedData(ensip28TypedData(node, chainId, account, expiresAt));
    const code = chainId === sepolia.id ? await sepoliaClient.getCode({ address: account }) : undefined;
    let ok = false;
    if (code && code !== "0x") {
      const magic = await sepoliaClient
        .readContract({ address: account, abi: ERC1271_ABI, functionName: "isValidSignature", args: [hash, signature] })
        .catch(() => "0x");
      ok = magic === "0x1626ba7e";
    } else {
      const signer = await recoverAddress({ hash, signature });
      ok = isAddressEqual(signer, account);
    }
    return { chainId, account, expiresAt: exp, verified: ok, reason: ok ? undefined : "signature mismatch" };
  } catch {
    return { chainId, account, expiresAt: null, verified: false, reason: "malformed proof" };
  }
}

async function readOwnedAccounts(name: string, node: Hex, chainIds: number[]): Promise<OwnedAccount[]> {
  const out: OwnedAccount[] = [];
  for (const chainId of chainIds) {
    const listed = await readData(name, node, `accounts[${chainId}]`);
    if (!listed || (listed.length - 2) % 64 !== 0) continue;
    const n = (listed.length - 2) / 64;
    const accounts = decodeAbiParameters(
      Array.from({ length: n }, () => ({ type: "address" as const })),
      listed,
    ) as readonly Address[];
    out.push(...(await Promise.all(accounts.map((a) => verifyOwnedAccount(name, node, chainId, a)))));
  }
  return out;
}

/* ---------------------- ENSIP-31 payments ---------------------- */

const KNOWN_ASSETS: Record<string, string> = {
  "296:0x000000000000000000000000000000000006895a": "USDC · Hedera Testnet",
  "296:native": "HBAR · Hedera Testnet",
  "11155111:native": "ETH · Sepolia",
  "11155111:0x1c7d4b196cb0c7b01d743fbc6116a902379c7238": "USDC · Sepolia",
};

function labelAsset(e: InteropAddress): string {
  const k = `${e.chainReference}:${e.address ?? "native"}`;
  return KNOWN_ASSETS[k] ?? `${e.address ? "Token " + e.address.slice(0, 10) + "…" : "Native"} · ${describeChain(e)}`;
}

/* ---------------------- Full profile ---------------------- */

export async function resolveAgent(
  name: string,
  opts: { registry?: { interop: string; agentId: string }; accountChains?: number[] } = {},
): Promise<AgentProfile> {
  const n = normalize(name);
  const node = namehash(n);
  const resolver = await sepoliaClient.getEnsResolver({ name: n }).catch(() => null);

  const [address, context, a2a, mcp, web, x402, ap2Jwk, description, avatar, regRef] = await Promise.all([
    sepoliaClient.getEnsAddress({ name: n }).catch(() => null),
    readText(n, "agent-context"),
    readText(n, "agent-endpoint[a2a]"),
    readText(n, "agent-endpoint[mcp]"),
    readText(n, "agent-endpoint[web]"),
    readText(n, "agent-endpoint[x402]"),
    readText(n, "ap2-signing-jwk"),
    readText(n, "description"),
    readText(n, "avatar"),
    readText(n, "agent-registry"),
  ]);

  const endpoints: AgentEndpoints = {};
  if (a2a) endpoints.a2a = a2a;
  if (mcp) endpoints.mcp = mcp;
  if (web) endpoints.web = web;
  if (x402) endpoints.x402 = x402;

  // ENSIP-25: registry + agentId come from the caller (the registry entry), or
  // from the agent's published `agent-registry` pointer "<erc7930>:<agentId>".
  let registration: AgentProfile["registration"] = null;
  const reg = opts.registry ?? (regRef ? { interop: regRef.split(":")[0], agentId: regRef.split(":")[1] ?? "" } : null);
  if (reg?.interop && reg.agentId) {
    const key = ensip25Key(reg.interop, reg.agentId);
    const v = await readText(n, key);
    registration = { key, registry: reg.interop, agentId: reg.agentId, verified: !!v && v.length > 0 };
  }

  let ownedAccounts: OwnedAccount[] = [];
  let paymentPreference: AgentProfile["paymentPreference"] = { raw: null, entries: [] };
  if (resolver) {
    ownedAccounts = await readOwnedAccounts(n, node, opts.accountChains ?? [sepolia.id, 296]);
    const raw = await readData(n, node, "payment-preference");
    if (raw) {
      try {
        paymentPreference = { raw, entries: decodeList(raw).map((e) => ({ ...e, label: labelAsset(e) })) };
      } catch (err) {
        paymentPreference = { raw, entries: [], error: `record rejected: ${(err as Error).message}` };
      }
    }
  }

  return {
    name: n,
    node,
    resolver,
    address,
    context,
    endpoints,
    ap2Jwk,
    description,
    avatar,
    registration,
    ownedAccounts,
    paymentPreference,
    resolvedAt: new Date().toISOString(),
  };
}
