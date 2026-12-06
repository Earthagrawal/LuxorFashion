/**
 * Creates fresh operator keys for a new Luxor deployment and appends them to
 * `.env.local` (never committed). Existing variables are left untouched.
 *
 *   npx tsx scripts/gen-keys.ts
 */
import { existsSync, readFileSync, appendFileSync } from "node:fs";
import { generatePrivateKey, privateKeyToAccount } from "viem/accounts";
import { generateSigningKey } from "../src/lib/ap2/mandates";

const FILE = ".env.local";
const current = existsSync(FILE) ? readFileSync(FILE, "utf8") : "";
const has = (k: string) => new RegExp(`^${k}=`, "m").test(current);

async function main() {
  const lines: string[] = [];
  const evm = (k: string, label: string) => {
    if (has(k)) return;
    const pk = generatePrivateKey();
    lines.push(`# ${label}: ${privateKeyToAccount(pk).address}`, `${k}=${pk}`);
  };
  evm("OWNER_PRIVATE_KEY", "Human owner / approver (Sepolia)");
  evm("AGENT_PRIVATE_KEY", "Shopping agent executor (Sepolia)");
  evm("MERCHANT_PRIVATE_KEY", "Merchant settlement wallet (Sepolia)");
  evm("HEDERA_AGENT_KEY", "Concierge agent Hedera ECDSA key");
  evm("HEDERA_MERCHANT_KEY", "Merchant signal agent Hedera ECDSA key");

  for (const k of ["SHOPPER_AP2_JWK", "MERCHANT_AP2_JWK"]) {
    if (has(k)) continue;
    const { privateJwk } = await generateSigningKey();
    lines.push(`${k}=${JSON.stringify(privateJwk)}`);
  }

  if (lines.length) appendFileSync(FILE, (current.endsWith("\n") || !current ? "" : "\n") + lines.join("\n") + "\n");
  console.log(lines.filter((l) => l.startsWith("#")).join("\n") || "All keys already present.");
}

main();
