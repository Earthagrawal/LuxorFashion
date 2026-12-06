export type Decision = "BUY_NOW" | "HOLD_FOR_REVIEW" | "WAIT" | "REJECT";

export type DecisionInput = {
  sku_id: string;
  name: string;
  qty: number;
  current_price: number;
  list_price: number;
  target_price: number | null;
  budget_usd: number | null;
  in_stock: boolean;
  /** Routine-spend ceiling enforced on-chain by the governed treasury (USD). */
  auto_cap_usd: number;
  /** Signal cost paid via x402 to obtain this quote (USD). */
  signal_cost_usd: number;
};

export type DecisionResult = {
  decision: Decision;
  amount_usd: number;
  savings_usd: number;
  confidence: number;
  rationale: string[];
};

/**
 * Autonomous price-drop policy. Every branch is explainable and the full
 * rationale is anchored to the HCS audit topic alongside the inputs.
 */
export function decide(i: DecisionInput): DecisionResult {
  const amount = i.current_price * i.qty;
  const savings = Math.max(0, (i.list_price - i.current_price) * i.qty);
  const r: string[] = [];
  const pct = Math.round(((i.list_price - i.current_price) / i.list_price) * 1000) / 10;
  r.push(`Verified merchant quote: $${i.current_price.toLocaleString()} vs list $${i.list_price.toLocaleString()} (${pct}% under list).`);

  if (!i.in_stock) {
    r.push("Merchant reports zero inventory across stores — no order can be placed.");
    return { decision: "REJECT", amount_usd: amount, savings_usd: 0, confidence: 0.99, rationale: r };
  }
  if (i.budget_usd && amount > i.budget_usd) {
    r.push(`Order value $${amount.toLocaleString()} exceeds the shopper's IndentMandate budget of $${i.budget_usd.toLocaleString()}.`);
    return { decision: "REJECT", amount_usd: amount, savings_usd: savings, confidence: 0.97, rationale: r };
  }
  if (i.target_price !== null && i.current_price > i.target_price) {
    const gap = i.current_price - i.target_price;
    r.push(`Target $${i.target_price.toLocaleString()} not reached (gap $${gap.toLocaleString()}). Re-checking next pricing epoch; signal cost $${i.signal_cost_usd.toFixed(2)}.`);
    return { decision: "WAIT", amount_usd: amount, savings_usd: savings, confidence: 0.9, rationale: r };
  }
  if (i.target_price !== null) r.push(`Price-drop condition met: $${i.current_price.toLocaleString()} ≤ target $${i.target_price.toLocaleString()}.`);
  if (amount > i.auto_cap_usd) {
    r.push(`Amount exceeds the on-chain routine cap of $${i.auto_cap_usd.toLocaleString()} → routed to Review-Before-Settle for the account owner.`);
    return { decision: "HOLD_FOR_REVIEW", amount_usd: amount, savings_usd: savings, confidence: 0.95, rationale: r };
  }
  r.push(`Within routine cap of $${i.auto_cap_usd.toLocaleString()} → agent settles autonomously through the governed account.`);
  return { decision: "BUY_NOW", amount_usd: amount, savings_usd: savings, confidence: 0.93, rationale: r };
}
