import { CONCIERGE_ENS, MERCHANT_ENS } from "@/lib/config";
import { resolveAgent, type AgentProfile } from "./resolve";
import type { PublicJwk } from "@/lib/ap2/mandates";

/** Short-lived per-instance cache so a checkout doesn't re-resolve every record. */
const cache = new Map<string, { at: number; p: Promise<AgentProfile> }>();
const TTL = 60_000;

export function getAgent(name: string, fresh = false): Promise<AgentProfile> {
  const hit = cache.get(name);
  if (!fresh && hit && Date.now() - hit.at < TTL) return hit.p;
  const p = resolveAgent(name).catch((e) => {
    cache.delete(name);
    throw e;
  });
  cache.set(name, { at: Date.now(), p });
  return p;
}

export const getMerchant = (fresh = false) => getAgent(MERCHANT_ENS, fresh);
export const getConcierge = (fresh = false) => getAgent(CONCIERGE_ENS, fresh);

export class DiscoveryError extends Error {}

/** Everything the shopping agent needs about its counterparty — from ENS only. */
export async function discoverMerchant() {
  const m = await getMerchant();
  if (!m.resolver) throw new DiscoveryError(`${m.name} has no resolver on Sepolia`);
  const a2a = m.endpoints.a2a;
  if (!a2a) throw new DiscoveryError(`${m.name} publishes no agent-endpoint[a2a]`);
  if (!m.ap2Jwk) throw new DiscoveryError(`${m.name} publishes no ap2-signing-jwk`);
  let jwk: PublicJwk;
  try {
    jwk = JSON.parse(m.ap2Jwk) as PublicJwk;
  } catch {
    throw new DiscoveryError("ap2-signing-jwk is not valid JSON");
  }
  return { profile: m, a2a, x402: m.endpoints.x402 ?? null, jwk };
}
