/**
 * Hire the Luxor concierge from any Hedera testnet account — the way an
 * external agent would. Discovers the paid endpoint on ENS, pays over x402.
 *
 *   BUYER_HEDERA_ID=0.0.x BUYER_HEDERA_KEY=0x… npx tsx scripts/external-counterparty-buy.ts "black evening clutch" 1100
 */
import { x402Client } from "@x402/core/client";
import { decodePaymentResponseHeader, wrapFetchWithPayment } from "@x402/fetch";
import { createClientHederaSigner, PrivateKey } from "@x402/hedera";
import { ExactHederaScheme } from "@x402/hedera/exact/client";
import { createPublicClient, http } from "viem";
import { sepolia } from "viem/chains";
import { normalize } from "viem/ens";

const NAME = process.env.CONCIERGE_ENS ?? "concierge.luxorfashion.eth";

async function main() {
  const id = process.env.BUYER_HEDERA_ID;
  const key = process.env.BUYER_HEDERA_KEY;
  if (!id || !key) throw new Error("Set BUYER_HEDERA_ID and BUYER_HEDERA_KEY (ECDSA, USDC-associated testnet account)");
  const query = process.argv[2] ?? "a black leather jacket for evening";
  const target = process.argv[3] ? Number(process.argv[3]) : undefined;

  const ens = createPublicClient({ chain: sepolia, transport: http(process.env.SEPOLIA_RPC_URL ?? "https://ethereum-sepolia-rpc.publicnode.com") });
  const endpoint = await ens.getEnsText({ name: normalize(NAME), key: "agent-endpoint[x402]" });
  if (!endpoint) throw new Error(`${NAME} publishes no agent-endpoint[x402]`);
  console.log(`Discovered ${NAME} → ${endpoint}`);

  const signer = createClientHederaSigner(id, PrivateKey.fromStringECDSA(key.replace(/^0x/, "")), { network: "hedera:testnet" });
  const pay = wrapFetchWithPayment(fetch, new x402Client().register("hedera:testnet", new ExactHederaScheme(signer)));
  const res = await pay(endpoint, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ query, target_price: target }),
  });
  const body = (await res.json()) as { picks?: { name: string; price: number; recommendation: { decision: string } }[]; payment?: { hashscan: string } };
  if (!res.ok) throw new Error(JSON.stringify(body));
  const settle = res.headers.get("PAYMENT-RESPONSE");
  console.log("Paid:", settle ? decodePaymentResponseHeader(settle).transaction : "?", body.payment?.hashscan ?? "");
  for (const p of body.picks ?? []) console.log(` • ${p.name.padEnd(32)} $${p.price}  → ${p.recommendation.decision}`);
}

main().catch((e) => {
  console.error(e.message ?? e);
  process.exit(1);
});
