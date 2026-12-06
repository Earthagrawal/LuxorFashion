import { x402Client } from "@x402/core/client";
import { decodePaymentResponseHeader, wrapFetchWithPayment } from "@x402/fetch";
import { createClientHederaSigner, PrivateKey } from "@x402/hedera";
import { ExactHederaScheme } from "@x402/hedera/exact/client";
import { hederaTxIdToPath, X402_NETWORK } from "./x402-server";

/** The concierge agent's own Hedera wallet, used to pay other agents over x402. */
let payFetch: typeof fetch | null = null;

export function agentHederaConfigured() {
  return !!(process.env.HEDERA_AGENT_ID && process.env.HEDERA_AGENT_KEY);
}

function getPayFetch(): typeof fetch {
  if (payFetch) return payFetch;
  const key = PrivateKey.fromStringECDSA(process.env.HEDERA_AGENT_KEY!);
  const signer = createClientHederaSigner(process.env.HEDERA_AGENT_ID!, key, { network: X402_NETWORK });
  const client = new x402Client().register(X402_NETWORK, new ExactHederaScheme(signer));
  payFetch = wrapFetchWithPayment(fetch, client) as typeof fetch;
  return payFetch;
}

export type X402Receipt = { transaction: string; hashscan: string; payer?: string };

/** Fetch a paid resource; returns the JSON body and the settlement receipt. */
export async function paidFetch<T>(url: string, init?: RequestInit): Promise<{ data: T; receipt: X402Receipt | null }> {
  const res = await getPayFetch()(url, init);
  if (!res.ok) throw new Error(`x402 call failed: ${res.status} ${await res.text()}`);
  const header = res.headers.get("PAYMENT-RESPONSE");
  const s = header ? decodePaymentResponseHeader(header) : null;
  return {
    data: (await res.json()) as T,
    receipt: s
      ? { transaction: s.transaction, payer: s.payer, hashscan: `https://hashscan.io/testnet/transaction/${hederaTxIdToPath(s.transaction)}` }
      : null,
  };
}
