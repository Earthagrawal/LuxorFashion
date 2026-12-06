import { describe, expect, it } from "vitest";
import { canonicalize } from "@/lib/ap2/canonical";
import {
  generateSigningKey,
  mandateHash,
  signMandate,
  verifyMandate,
  type CartMandate,
} from "@/lib/ap2/mandates";

const cart: CartMandate = {
  type: "CartMandate",
  mandate_id: "cart_1",
  indent_mandate_hash: "0xabc",
  session_id: "s1",
  merchant_ens: "merchant.luxorfashion.eth",
  timestamp: "2026-12-06T00:00:00.000Z",
  expires_at: "2026-12-06T00:15:00.000Z",
  currency: "USD",
  lines: [{ sku_id: "LXR-SH-002", sku_name: "Volt Runner", qty: 1, unit_price: 599, list_price: 720 }],
  total: 599,
};

describe("AP2 canonical JSON", () => {
  it("sorts keys recursively and strips top-level *_authorization", () => {
    expect(canonicalize({ b: 1, a: { d: 2, c: 3 }, user_authorization: "x" })).toBe('{"a":{"c":3,"d":2},"b":1}');
  });
});

describe("AP2 ES256 mandates", () => {
  it("signs and verifies a CartMandate", async () => {
    const { privateJwk, publicJwk } = await generateSigningKey();
    const signed = await signMandate(cart, privateJwk);
    expect(signed.merchant_authorization).toMatch(/^ES256\./);
    expect(await verifyMandate(signed, publicJwk)).toBe(true);
  });

  it("rejects tampered content and foreign keys", async () => {
    const a = await generateSigningKey();
    const b = await generateSigningKey();
    const signed = await signMandate(cart, a.privateJwk);
    expect(await verifyMandate({ ...signed, total: 1 }, a.publicJwk)).toBe(false);
    expect(await verifyMandate(signed, b.publicJwk)).toBe(false);
  });

  it("hash is independent of signature and key order", async () => {
    const { privateJwk } = await generateSigningKey();
    const signed = await signMandate(cart, privateJwk);
    expect(await mandateHash(signed)).toBe(await mandateHash({ ...cart }));
  });
});
