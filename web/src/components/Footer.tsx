import Link from "next/link";
import { CONCIERGE_ENS, MERCHANT_ENS, explorer } from "@/lib/config";

export function Footer() {
  return (
    <footer className="border-t hairline">
      <div className="mx-auto grid max-w-[1320px] gap-10 px-5 py-14 md:grid-cols-4 md:px-8">
        <div className="md:col-span-2">
          <div className="display text-3xl gold-text tracking-[0.18em]">LUXOR</div>
          <p className="mt-3 max-w-sm text-sm leading-relaxed text-mute">
            A maison run by agents you can verify. Every counterparty is discovered on ENS, every intent is signed, every dollar moves under
            on-chain policy, and every decision is written to Hedera consensus.
          </p>
        </div>
        <div className="space-y-2 text-sm">
          <div className="eyebrow mb-3">Identities</div>
          <a className="block text-mute hover:text-ivory" href={explorer.ensName(CONCIERGE_ENS)} target="_blank" rel="noreferrer">{CONCIERGE_ENS}</a>
          <a className="block text-mute hover:text-ivory" href={explorer.ensName(MERCHANT_ENS)} target="_blank" rel="noreferrer">{MERCHANT_ENS}</a>
        </div>
        <div className="space-y-2 text-sm">
          <div className="eyebrow mb-3">Protocol</div>
          <Link className="block text-mute hover:text-ivory" href="/agents">ENS agent identity</Link>
          <Link className="block text-mute hover:text-ivory" href="/treasury">Governed treasury</Link>
          <Link className="block text-mute hover:text-ivory" href="/ledger">Hedera ledger & P&L</Link>
          <Link className="block text-mute hover:text-ivory" href="/developers">x402 API</Link>
        </div>
      </div>
      <div className="border-t hairline py-5 text-center text-[11px] tracking-[0.2em] text-dim">ENS · AP2 · x402 · HEDERA CONSENSUS · BLOXCHAIN GUARDRAILS</div>
    </footer>
  );
}
