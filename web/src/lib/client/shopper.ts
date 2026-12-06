"use client";

import { b64url, canonicalize, utf8 } from "@/lib/ap2/canonical";
import type { AnyMandate, PublicJwk } from "@/lib/ap2/mandates";

/**
 * The shopper's AP2 key lives only in this browser: a non-extractable
 * ECDSA P-256 CryptoKey persisted in IndexedDB. Mandates are signed locally,
 * the server only ever sees the public JWK.
 */
const DB = "luxor-shopper";
const STORE = "keys";

function idb(): Promise<IDBDatabase> {
  return new Promise((res, rej) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE);
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

async function get<T>(k: string): Promise<T | undefined> {
  const db = await idb();
  return new Promise((res, rej) => {
    const t = db.transaction(STORE).objectStore(STORE).get(k);
    t.onsuccess = () => res(t.result as T | undefined);
    t.onerror = () => rej(t.error);
  });
}

async function put(k: string, v: unknown) {
  const db = await idb();
  return new Promise<void>((res, rej) => {
    const t = db.transaction(STORE, "readwrite").objectStore(STORE).put(v, k);
    t.onsuccess = () => res();
    t.onerror = () => rej(t.error);
  });
}

type Stored = { privateKey: CryptoKey; publicJwk: PublicJwk; userId: string; createdAt: string };
let cached: Promise<Stored> | null = null;

export function shopperIdentity(): Promise<Stored> {
  return (cached ??= (async () => {
    const existing = await get<Stored>("shopper");
    if (existing) return existing;
    const kp = (await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, false, ["sign", "verify"])) as CryptoKeyPair;
    const pub = await crypto.subtle.exportKey("jwk", kp.publicKey);
    const thumb = b64url(
      await crypto.subtle.digest("SHA-256", utf8(`{"crv":"P-256","kty":"EC","x":"${pub.x}","y":"${pub.y}"}`)),
    );
    const publicJwk: PublicJwk = { kty: "EC", crv: "P-256", x: pub.x!, y: pub.y!, kid: thumb };
    const s: Stored = { privateKey: kp.privateKey, publicJwk, userId: `shopper_${thumb.slice(0, 10)}`, createdAt: new Date().toISOString() };
    await put("shopper", s);
    return s;
  })());
}

const SIG_FIELD = { IndentMandate: "user_authorization", CartMandate: "merchant_authorization", PaymentMandate: "user_authorization" } as const;

export async function signAsShopper<T extends AnyMandate>(m: T): Promise<T> {
  const id = await shopperIdentity();
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, id.privateKey, utf8(canonicalize(m)));
  return { ...m, [SIG_FIELD[m.type]]: `ES256.${id.publicJwk.kid}.${b64url(sig)}` };
}

export async function verifyInBrowser(m: AnyMandate, jwk: PublicJwk): Promise<boolean> {
  const auth = (m as Record<string, unknown>)[SIG_FIELD[m.type]];
  if (typeof auth !== "string") return false;
  const [, , sig] = auth.split(".");
  const { fromB64url } = await import("@/lib/ap2/canonical");
  const key = await crypto.subtle.importKey("jwk", { kty: jwk.kty, crv: jwk.crv, x: jwk.x, y: jwk.y }, { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
  return crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key, fromB64url(sig), utf8(canonicalize(m)));
}
