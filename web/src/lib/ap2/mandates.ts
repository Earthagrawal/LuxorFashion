import { b64url, canonicalize, fromB64url, mandateHash, utf8 } from "./canonical";

/* ------------------------------------------------------------------ */
/* AP2 mandate shapes                                                  */
/* ------------------------------------------------------------------ */

export type PriceTrigger = { sku_id: string; condition: "price_drop"; target: number };

export type IndentMandate = {
  type: "IndentMandate";
  mandate_id: string;
  session_id: string;
  user_id: string;
  timestamp: string;
  user_query: string;
  extracted_entities: Record<string, unknown>;
  budget_usd: number | null;
  item_level_triggers: PriceTrigger[];
  checkout_ready: boolean;
  /** ENS name the shopper expects to transact with. */
  merchant_ens: string;
  user_authorization?: string;
};

export type CartLine = {
  sku_id: string;
  sku_name: string;
  qty: number;
  unit_price: number;
  list_price: number;
};

export type CartMandate = {
  type: "CartMandate";
  mandate_id: string;
  indent_mandate_hash: `0x${string}`;
  session_id: string;
  merchant_ens: string;
  timestamp: string;
  expires_at: string;
  currency: "USD";
  lines: CartLine[];
  total: number;
  merchant_authorization?: string;
};

export type PaymentMandate = {
  type: "PaymentMandate";
  mandate_id: string;
  cart_mandate_hash: `0x${string}`;
  session_id: string;
  timestamp: string;
  amount: number;
  currency: "USD";
  /** ERC-7930 interoperable address chosen from the merchant's ENSIP-31 preference. */
  settlement_target: string;
  settlement_chain: string;
  governed_account: string;
  user_authorization?: string;
};

export type AnyMandate = IndentMandate | CartMandate | PaymentMandate;

/* ------------------------------------------------------------------ */
/* ES256 (ECDSA P-256 / SHA-256) signing                              */
/* ------------------------------------------------------------------ */

const ALG = { name: "ECDSA", namedCurve: "P-256" } as const;
const SIGN = { name: "ECDSA", hash: "SHA-256" } as const;

export type PublicJwk = { kty: "EC"; crv: "P-256"; x: string; y: string; kid?: string };

export async function generateSigningKey(): Promise<{ privateJwk: JsonWebKey; publicJwk: PublicJwk }> {
  const kp = (await crypto.subtle.generateKey(ALG, true, ["sign", "verify"])) as CryptoKeyPair;
  const privateJwk = await crypto.subtle.exportKey("jwk", kp.privateKey);
  const pub = await crypto.subtle.exportKey("jwk", kp.publicKey);
  const publicJwk: PublicJwk = { kty: "EC", crv: "P-256", x: pub.x!, y: pub.y! };
  publicJwk.kid = await jwkThumbprint(publicJwk);
  (privateJwk as JsonWebKey & { kid?: string }).kid = publicJwk.kid;
  return { privateJwk, publicJwk };
}

/** RFC 7638 JWK thumbprint (base64url SHA-256). */
export async function jwkThumbprint(jwk: PublicJwk): Promise<string> {
  const json = `{"crv":"${jwk.crv}","kty":"${jwk.kty}","x":"${jwk.x}","y":"${jwk.y}"}`;
  return b64url(await crypto.subtle.digest("SHA-256", utf8(json)));
}

export function publicFromPrivate(jwk: JsonWebKey): PublicJwk {
  return { kty: "EC", crv: "P-256", x: jwk.x!, y: jwk.y!, kid: (jwk as { kid?: string }).kid };
}

async function importPrivate(jwk: JsonWebKey) {
  return crypto.subtle.importKey("jwk", { ...jwk, key_ops: ["sign"] }, ALG, false, ["sign"]);
}
async function importPublic(jwk: PublicJwk) {
  const { kty, crv, x, y } = jwk;
  return crypto.subtle.importKey("jwk", { kty, crv, x, y }, ALG, false, ["verify"]);
}

/** Authorization string format: `ES256.<kid>.<base64url(r||s)>` */
export async function signPayload(payload: unknown, privateJwk: JsonWebKey): Promise<string> {
  const key = await importPrivate(privateJwk);
  const sig = await crypto.subtle.sign(SIGN, key, utf8(canonicalize(payload)));
  return `ES256.${(privateJwk as { kid?: string }).kid ?? "key"}.${b64url(sig)}`;
}

export async function verifyPayload(payload: unknown, authorization: string, publicJwk: PublicJwk): Promise<boolean> {
  const [alg, , sig] = authorization.split(".");
  if (alg !== "ES256" || !sig) return false;
  const key = await importPublic(publicJwk);
  return crypto.subtle.verify(SIGN, key, fromB64url(sig), utf8(canonicalize(payload)));
}

const SIG_FIELD = {
  IndentMandate: "user_authorization",
  CartMandate: "merchant_authorization",
  PaymentMandate: "user_authorization",
} as const;

export async function signMandate<T extends AnyMandate>(m: T, privateJwk: JsonWebKey): Promise<T> {
  const field = SIG_FIELD[m.type];
  return { ...m, [field]: await signPayload(m, privateJwk) };
}

export async function verifyMandate(m: AnyMandate, publicJwk: PublicJwk): Promise<boolean> {
  const auth = (m as Record<string, unknown>)[SIG_FIELD[m.type]];
  if (typeof auth !== "string") return false;
  return verifyPayload(m, auth, publicJwk);
}

export { mandateHash };

export function newId(prefix: string): string {
  return `${prefix}_${crypto.randomUUID().replace(/-/g, "").slice(0, 20)}`;
}
