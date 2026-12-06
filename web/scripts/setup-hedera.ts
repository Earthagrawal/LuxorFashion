/**
 * Provisions the Hedera side of Luxor on testnet.
 *   - creates the concierge and merchant-signal agent accounts (ECDSA keys
 *     from .env.local) funded by HEDERA_OPERATOR_ID
 *   - associates testnet USDC (0.0.429274) on both
 *   - creates the agent's HCS audit topic (submit key = concierge key)
 *
 *   npx tsx scripts/setup-hedera.ts
 */
import { setEnv, need, log } from "./lib/env";
import {
  AccountCreateTransaction,
  AccountId,
  Client,
  Hbar,
  PrivateKey,
  TokenAssociateTransaction,
  TokenId,
  TopicCreateTransaction,
} from "@hiero-ledger/sdk";

const USDC = TokenId.fromString("0.0.429274");
const strip0x = (k: string) => k.replace(/^0x/, "");

function parseKey(raw: string): PrivateKey {
  const k = raw.trim();
  if (k.startsWith("302")) return PrivateKey.fromStringDer(k);
  return PrivateKey.fromStringECDSA(strip0x(k));
}

async function main() {
  const operatorId = AccountId.fromString(need("HEDERA_OPERATOR_ID"));
  const operatorKey = parseKey(need("HEDERA_OPERATOR_KEY"));
  const op = Client.forTestnet().setOperator(operatorId, operatorKey);

  const ensureAccount = async (idVar: string, keyVar: string, label: string, hbar: number) => {
    const key = PrivateKey.fromStringECDSA(strip0x(need(keyVar)));
    let id = process.env[idVar];
    if (!id) {
      // The key's EVM alias may already back an account (e.g. faucet-created hollow account).
      const evm = key.publicKey.toEvmAddress();
      const existing = await fetch(`https://testnet.mirrornode.hedera.com/api/v1/accounts/0x${evm}`).then((r) => (r.ok ? r.json() : null));
      if (existing?.account) {
        id = existing.account as string;
        setEnv(idVar, id, label);
        log(`✓ Adopted existing ${label} ${id} (alias 0x${evm}); first signed transaction completes it`);
      }
    }
    if (!id) {
      const tx = await new AccountCreateTransaction()
        .setECDSAKeyWithAlias(key)
        .setInitialBalance(new Hbar(hbar))
        .setMaxAutomaticTokenAssociations(10)
        .setAccountMemo(label)
        .execute(op);
      id = (await tx.getReceipt(op)).accountId!.toString();
      setEnv(idVar, id, label);
      log(`✓ Created ${label} ${id}`);
    } else log(`• ${label} ${id}`);
    const c = Client.forTestnet().setOperator(AccountId.fromString(id), key);
    try {
      const a = await new TokenAssociateTransaction().setAccountId(id).setTokenIds([USDC]).execute(c);
      await a.getReceipt(c);
      log(`✓ ${label} associated with USDC`);
    } catch (e) {
      const m = (e as Error).message;
      if (m.includes("TOKEN_ALREADY_ASSOCIATED")) log(`• ${label} already associated with USDC`);
      else throw e;
    } finally {
      c.close();
    }
    return { id, key };
  };

  const agent = await ensureAccount("HEDERA_AGENT_ID", "HEDERA_AGENT_KEY", "Luxor concierge agent", 25);
  await ensureAccount("HEDERA_MERCHANT_ID", "HEDERA_MERCHANT_KEY", "Luxor merchant signal agent", 5);

  if (!process.env.HCS_TOPIC_ID) {
    const c = Client.forTestnet().setOperator(AccountId.fromString(agent.id), agent.key);
    const tx = await new TopicCreateTransaction()
      .setTopicMemo("Luxor concierge — AP2 mandates, decisions, x402 P&L")
      .setSubmitKey(agent.key.publicKey)
      .setAdminKey(agent.key.publicKey)
      .execute(c);
    const topic = (await tx.getReceipt(c)).topicId!.toString();
    setEnv("HCS_TOPIC_ID", topic, "HCS audit topic");
    log(`✓ HCS topic ${topic}  https://hashscan.io/testnet/topic/${topic}`);
    c.close();
  } else log(`• HCS topic ${process.env.HCS_TOPIC_ID}`);

  op.close();
  log(`\nNext: fund the concierge with testnet USDC at https://faucet.circle.com (Hedera Testnet → ${agent.id}).`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
