import { HTTPFacilitatorClient, x402ResourceServer } from "@x402/core/server";
import { decodePaymentSignatureHeader, encodePaymentRequiredHeader, encodePaymentResponseHeader } from "@x402/core/http";
import { ExactHederaScheme } from "@x402/hedera/exact/server";
import { NextResponse, type NextRequest } from "next/server";

export const X402_NETWORK = "hedera:testnet" as const;
export const FACILITATOR_URL = process.env.X402_FACILITATOR_URL ?? "https://x402.org/facilitator";

const facilitator = new HTTPFacilitatorClient({ url: FACILITATOR_URL, timeoutMs: 60_000 });
export const resourceServer = new x402ResourceServer(facilitator).register(X402_NETWORK, new ExactHederaScheme());

let init: Promise<void> | null = null;
export const ensureX402 = () =>
  (init ??= resourceServer.initialize().catch((e) => {
    init = null;
    throw e;
  }));

/** `0.0.X@secs.nanos` → HashScan / mirror dash form. */
export function hederaTxIdToPath(id: string): string {
  const m = /^(\d+\.\d+\.\d+)@(\d+)\.(\d+)$/.exec(id);
  return m ? `${m[1]}-${m[2]}-${m[3].padStart(9, "0")}` : id;
}

export type PaidContext = { payer: string; transaction: string; amount: string; asset: string; payTo: string };

/**
 * Wrap a route handler in an x402 "exact" paywall settled on Hedera.
 * The handler runs after verification; settlement happens before the
 * response is returned so the body can carry the settlement transaction.
 */
export async function withPaywall(
  req: NextRequest,
  opts: { priceUsd: number; payTo: string; description: string },
  handler: (paid: PaidContext) => Promise<Record<string, unknown>>,
): Promise<NextResponse> {
  try {
    await ensureX402();
  } catch (e) {
    return NextResponse.json({ error: "facilitator_unavailable", detail: (e as Error).message }, { status: 503 });
  }
  const accepts = await resourceServer.buildPaymentRequirements({
    scheme: "exact",
    network: X402_NETWORK,
    payTo: opts.payTo,
    price: `$${opts.priceUsd.toFixed(2)}`,
    maxTimeoutSeconds: 120,
  });
  const resource = { url: req.url, description: opts.description, mimeType: "application/json" };
  const sig = req.headers.get("payment-signature");
  if (!sig) {
    const pr = await resourceServer.createPaymentRequiredResponse(accepts, resource);
    return NextResponse.json(
      { error: "payment_required", price_usd: opts.priceUsd, asset: "USDC (Hedera 0.0.429274)", pay_to: opts.payTo, facilitator: FACILITATOR_URL },
      { status: 402, headers: { "PAYMENT-REQUIRED": encodePaymentRequiredHeader(pr), "Cache-Control": "no-store" } },
    );
  }
  const payload = decodePaymentSignatureHeader(sig);
  const requirements = resourceServer.findMatchingRequirements(accepts, payload);
  if (!requirements) return NextResponse.json({ error: "no_matching_requirements" }, { status: 402 });
  const v = await resourceServer.verifyPayment(payload, requirements);
  if (!v.isValid) {
    const pr = await resourceServer.createPaymentRequiredResponse(accepts, resource, v.invalidReason);
    return NextResponse.json({ error: v.invalidReason }, { status: 402, headers: { "PAYMENT-REQUIRED": encodePaymentRequiredHeader(pr) } });
  }
  const s = await resourceServer.settlePayment(payload, requirements);
  if (!s.success) return NextResponse.json({ error: s.errorReason ?? "settlement_failed" }, { status: 402 });
  const paid: PaidContext = {
    payer: s.payer ?? v.payer ?? "unknown",
    transaction: s.transaction,
    amount: String(requirements.amount),
    asset: String(requirements.asset),
    payTo: opts.payTo,
  };
  const body = await handler(paid);
  return NextResponse.json(
    { ...body, payment: { ...paid, hashscan: `https://hashscan.io/testnet/transaction/${hederaTxIdToPath(s.transaction)}` } },
    { headers: { "PAYMENT-RESPONSE": encodePaymentResponseHeader(s) } },
  );
}
