/** Central runtime configuration. Public values may be exposed to the browser. */

export const ENS_PARENT = process.env.NEXT_PUBLIC_ENS_PARENT ?? "luxorfashion.eth";
export const MERCHANT_ENS = `merchant.${ENS_PARENT}`;
export const CONCIERGE_ENS = `concierge.${ENS_PARENT}`;

export const SEPOLIA_RPC =
  process.env.SEPOLIA_RPC_URL ?? "https://ethereum-sepolia-rpc.publicnode.com";

export const HEDERA_NETWORK = "testnet" as const;
export const HEDERA_MIRROR = "https://testnet.mirrornode.hedera.com";

export const explorer = {
  sepoliaTx: (h: string) => `https://sepolia.etherscan.io/tx/${h}`,
  sepoliaAddr: (a: string) => `https://sepolia.etherscan.io/address/${a}`,
  ensName: (n: string) => `https://sepolia.app.ens.domains/${n}`,
  hashscanTx: (id: string) => `https://hashscan.io/testnet/transaction/${id}`,
  hashscanTopic: (id: string) => `https://hashscan.io/testnet/topic/${id}`,
  hashscanAccount: (id: string) => `https://hashscan.io/testnet/account/${id}`,
};

/** Server-only secret lookup that fails loudly with a readable message. */
export function requireEnv(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`Missing environment variable ${name}`);
  return v;
}
