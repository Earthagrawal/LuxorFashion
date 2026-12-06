/** Unit economics of the Luxor concierge agent (all USD, settled in Hedera USDC). */
export const SIGNAL_PRICE_USD = 0.01;
export const CONCIERGE_BASE_PRICE_USD = 0.05;
/** Approximate HCS message fee charged to the agent's own account. */
export const HCS_FEE_USD = 0.0008;

/**
 * Adaptive pricing: as the agent's USDC float shrinks it raises its price
 * to protect margin; with a healthy float it stays at the base price.
 */
export function conciergePrice(usdcBalance: number | null): { price: number; tier: "standard" | "conserve" | "survival" } {
  if (usdcBalance === null || usdcBalance >= 2) return { price: CONCIERGE_BASE_PRICE_USD, tier: "standard" };
  if (usdcBalance >= 0.5) return { price: 0.07, tier: "conserve" };
  return { price: 0.1, tier: "survival" };
}
