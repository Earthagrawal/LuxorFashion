/**
 * Deterministic JSON canonicalisation used for every AP2 mandate.
 * Object keys are sorted recursively, `undefined` is dropped and any key
 * ending in `_authorization` is stripped so that a mandate's signature is
 * always computed over its content only (mirrors the reference
 * `SignableMandate.signable_payload`).
 */
export function canonicalize(value: unknown): string {
  return JSON.stringify(normalize(value, true));
}

function normalize(value: unknown, top: boolean): unknown {
  if (Array.isArray(value)) return value.map((v) => normalize(v, false));
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const key of Object.keys(value as Record<string, unknown>).sort()) {
      const v = (value as Record<string, unknown>)[key];
      if (v === undefined) continue;
      if (top && key.endsWith("_authorization")) continue;
      out[key] = normalize(v, false);
    }
    return out;
  }
  return value;
}

const enc = new TextEncoder();

export function utf8(s: string): Uint8Array<ArrayBuffer> {
  return enc.encode(s) as Uint8Array<ArrayBuffer>;
}

export function toHex(buf: ArrayBuffer | Uint8Array): string {
  return Array.from(buf instanceof Uint8Array ? buf : new Uint8Array(buf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export function b64url(buf: ArrayBuffer | Uint8Array): string {
  const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function fromB64url(s: string): Uint8Array<ArrayBuffer> {
  const pad = s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4);
  const bin = atob(pad);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

/** SHA-256 of the canonical payload, `0x`-prefixed — the value anchored on-chain. */
export async function mandateHash(value: unknown): Promise<`0x${string}`> {
  const digest = await crypto.subtle.digest("SHA-256", utf8(canonicalize(value)));
  return `0x${toHex(digest)}`;
}
