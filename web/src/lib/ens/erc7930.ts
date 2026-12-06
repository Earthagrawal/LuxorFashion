/**
 * ERC-7930 Interoperable Addresses (v1), strict binary codec.
 *
 *   Version(2) | ChainType(2) | ChainRefLen(1) | ChainRef(n) | AddrLen(1) | Addr(m)
 *
 * ChainType 0x0000 = eip155 (chain reference is the big-endian chain id).
 */

export type InteropAddress = {
  chainType: number;
  /** Decimal chain id for eip155; hex reference otherwise. */
  chainReference: string;
  /** 0x-prefixed lowercase address, or null for a bare chain identifier (native asset). */
  address: `0x${string}` | null;
  /** Raw encoding, lowercase hex. */
  hex: `0x${string}`;
};

export const CHAIN_TYPE_EIP155 = 0x0000;

const isHex = (s: string) => /^0x([0-9a-fA-F]{2})*$/.test(s);

function hexToBytes(hex: string): Uint8Array {
  if (!isHex(hex)) throw new Error("invalid hex");
  const h = hex.slice(2);
  const out = new Uint8Array(h.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(h.slice(i * 2, i * 2 + 2), 16);
  return out;
}

function bytesToHex(b: Uint8Array): `0x${string}` {
  return `0x${Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("")}`;
}

function chainIdBytes(chainId: bigint): Uint8Array {
  if (chainId <= 0n) throw new Error("chain id must be positive");
  let h = chainId.toString(16);
  if (h.length % 2) h = "0" + h;
  return hexToBytes("0x" + h);
}

/** Encode an EVM address (or native-asset chain identifier when `address` is null). */
export function encodeEvm(chainId: number | bigint, address: string | null): `0x${string}` {
  const ref = chainIdBytes(BigInt(chainId));
  const addr = address ? hexToBytes(address.toLowerCase()) : new Uint8Array();
  if (address && addr.length !== 20) throw new Error("EVM address must be 20 bytes");
  const out = new Uint8Array(2 + 2 + 1 + ref.length + 1 + addr.length);
  let o = 0;
  out[o++] = 0x00;
  out[o++] = 0x01; // version 1
  out[o++] = 0x00;
  out[o++] = 0x00; // eip155
  out[o++] = ref.length;
  out.set(ref, o);
  o += ref.length;
  out[o++] = addr.length;
  out.set(addr, o);
  return bytesToHex(out);
}

/** Decode one address starting at `offset`; returns the parsed value and the next offset. */
function decodeAt(bytes: Uint8Array, offset: number): { value: InteropAddress; next: number } {
  const need = (n: number) => {
    if (offset + n > bytes.length) throw new Error("truncated ERC-7930 address");
  };
  const start = offset;
  need(5);
  const version = (bytes[offset] << 8) | bytes[offset + 1];
  if (version !== 1) throw new Error(`unsupported ERC-7930 version ${version}`);
  const chainType = (bytes[offset + 2] << 8) | bytes[offset + 3];
  const refLen = bytes[offset + 4];
  offset += 5;
  need(refLen + 1);
  const ref = bytes.slice(offset, offset + refLen);
  offset += refLen;
  const addrLen = bytes[offset];
  offset += 1;
  need(addrLen);
  if (addrLen === 0 && refLen === 0) throw new Error("empty chain reference and address");
  const addr = bytes.slice(offset, offset + addrLen);
  offset += addrLen;
  if (chainType === CHAIN_TYPE_EIP155) {
    if (refLen === 0 || ref[0] === 0) throw new Error("invalid eip155 chain reference");
    if (addrLen !== 0 && addrLen !== 20) throw new Error("invalid EVM address length");
  }
  const chainReference =
    chainType === CHAIN_TYPE_EIP155 ? BigInt(bytesToHex(ref)).toString(10) : bytesToHex(ref);
  return {
    value: {
      chainType,
      chainReference,
      address: addrLen ? bytesToHex(addr) : null,
      hex: bytesToHex(bytes.slice(start, offset)),
    },
    next: offset,
  };
}

export function decodeOne(hex: string): InteropAddress {
  const bytes = hexToBytes(hex);
  const { value, next } = decodeAt(bytes, 0);
  if (next !== bytes.length) throw new Error("trailing bytes after ERC-7930 address");
  return value;
}

/**
 * Decode a concatenated list `E1 || E2 || …` (ENSIP-31). Strict: any malformed
 * entry rejects the entire record.
 */
export function decodeList(hex: string): InteropAddress[] {
  const bytes = hexToBytes(hex);
  const out: InteropAddress[] = [];
  let o = 0;
  while (o < bytes.length) {
    const { value, next } = decodeAt(bytes, o);
    out.push(value);
    o = next;
  }
  return out;
}

export function describeChain(a: InteropAddress): string {
  if (a.chainType !== CHAIN_TYPE_EIP155) return `chainType ${a.chainType}`;
  const names: Record<string, string> = {
    "1": "Ethereum",
    "11155111": "Sepolia",
    "296": "Hedera Testnet",
    "295": "Hedera",
    "8453": "Base",
    "84532": "Base Sepolia",
  };
  return names[a.chainReference] ?? `eip155:${a.chainReference}`;
}
