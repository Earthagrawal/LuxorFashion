import { AccountId, Client, PrivateKey, TopicMessageSubmitTransaction } from "@hiero-ledger/sdk";
import { hederaTxIdToPath } from "./x402-server";

export type LedgerKind =
  | "mandate.indent"
  | "mandate.cart"
  | "mandate.payment"
  | "decision"
  | "x402.revenue"
  | "x402.cost"
  | "settlement"
  | "governance";

export type LedgerEvent = {
  v: 1;
  kind: LedgerKind;
  agent: string;
  at: string;
  /** USD amount for P&L kinds (positive revenue, positive cost). */
  usd?: number;
  ref?: string;
  data: Record<string, unknown>;
};

export type Anchor = { topicId: string; sequence: string; transaction: string; hashscan: string };

let client: Client | null = null;

export function hcsConfigured() {
  return !!(process.env.HEDERA_AGENT_ID && process.env.HEDERA_AGENT_KEY && process.env.HCS_TOPIC_ID);
}

function hc(): Client {
  if (client) return client;
  client = Client.forTestnet().setOperator(
    AccountId.fromString(process.env.HEDERA_AGENT_ID!),
    PrivateKey.fromStringECDSA(process.env.HEDERA_AGENT_KEY!),
  );
  return client;
}

/** Anchor one event to the agent's HCS audit topic (the agent pays its own fee). */
export async function anchor(e: Omit<LedgerEvent, "v" | "at" | "agent"> & { agent?: string }): Promise<Anchor | null> {
  if (!hcsConfigured()) return null;
  const msg: LedgerEvent = { v: 1, at: new Date().toISOString(), agent: e.agent ?? "concierge", ...e };
  let body = JSON.stringify(msg);
  if (body.length > 1000) body = JSON.stringify({ ...msg, data: { truncated: true, keys: Object.keys(msg.data) } });
  const topicId = process.env.HCS_TOPIC_ID!;
  const tx = await new TopicMessageSubmitTransaction().setTopicId(topicId).setMessage(body).execute(hc());
  const rc = await tx.getReceipt(hc());
  const txId = tx.transactionId.toString();
  return {
    topicId,
    sequence: rc.topicSequenceNumber?.toString() ?? "?",
    transaction: txId,
    hashscan: `https://hashscan.io/testnet/transaction/${hederaTxIdToPath(txId)}`,
  };
}
