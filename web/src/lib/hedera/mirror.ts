import { HEDERA_MIRROR } from "@/lib/config";
import type { LedgerEvent } from "./hcs";

export const USDC_TOKEN = "0.0.429274";

export type LedgerRow = LedgerEvent & { sequence: number; consensus: string; payer: string };

export async function topicMessages(topicId: string, limit = 100): Promise<LedgerRow[]> {
  const r = await fetch(`${HEDERA_MIRROR}/api/v1/topics/${topicId}/messages?order=desc&limit=${limit}`, { cache: "no-store" });
  if (!r.ok) return [];
  const j = (await r.json()) as { messages: { sequence_number: number; consensus_timestamp: string; message: string; payer_account_id: string }[] };
  const out: LedgerRow[] = [];
  for (const m of j.messages ?? []) {
    try {
      const data = JSON.parse(Buffer.from(m.message, "base64").toString("utf8")) as LedgerEvent;
      if (data?.v !== 1) continue;
      out.push({ ...data, sequence: m.sequence_number, consensus: m.consensus_timestamp, payer: m.payer_account_id });
    } catch {
      /* non-ledger message */
    }
  }
  return out;
}

export async function accountBalances(accountId: string): Promise<{ hbar: number; usdc: number } | null> {
  const r = await fetch(`${HEDERA_MIRROR}/api/v1/accounts/${accountId}`, { cache: "no-store" });
  if (!r.ok) return null;
  const j = (await r.json()) as { balance: { balance: number; tokens: { token_id: string; balance: number }[] } };
  const usdc = j.balance.tokens.find((t) => t.token_id === USDC_TOKEN)?.balance ?? 0;
  return { hbar: j.balance.balance / 1e8, usdc: usdc / 1e6 };
}

/** Recent USDC transfers in/out of an account (for the P&L view). */
export async function usdcTransfers(accountId: string, limit = 50) {
  const r = await fetch(
    `${HEDERA_MIRROR}/api/v1/transactions?account.id=${accountId}&transactiontype=CRYPTOTRANSFER&order=desc&limit=${limit}`,
    { cache: "no-store" },
  );
  if (!r.ok) return [];
  const j = (await r.json()) as {
    transactions: { transaction_id: string; consensus_timestamp: string; result: string; token_transfers?: { token_id: string; account: string; amount: number }[] }[];
  };
  return (j.transactions ?? [])
    .map((t) => {
      const mine = (t.token_transfers ?? []).filter((x) => x.token_id === USDC_TOKEN && x.account === accountId);
      const amt = mine.reduce((s, x) => s + x.amount, 0) / 1e6;
      const counterparty = (t.token_transfers ?? []).find((x) => x.token_id === USDC_TOKEN && x.account !== accountId && Math.sign(x.amount) !== Math.sign(amt))?.account;
      return { id: t.transaction_id, at: t.consensus_timestamp, usdc: amt, counterparty: counterparty ?? null, result: t.result };
    })
    .filter((t) => t.usdc !== 0);
}
