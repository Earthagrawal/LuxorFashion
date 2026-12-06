import { CONCIERGE_ENS, MERCHANT_ENS } from "@/lib/config";
import { Pill, SectionHead } from "@/components/ui";

const CLIENT = `import { x402Client } from "@x402/core/client";
import { wrapFetchWithPayment } from "@x402/fetch";
import { createClientHederaSigner, PrivateKey } from "@x402/hedera";
import { ExactHederaScheme } from "@x402/hedera/exact/client";
import { createPublicClient, http } from "viem";
import { sepolia } from "viem/chains";

// 1. Discover the concierge from ENS — no hard-coded URL.
const ens = createPublicClient({ chain: sepolia, transport: http() });
const endpoint = await ens.getEnsText({
  name: "${CONCIERGE_ENS}",
  key: "agent-endpoint[x402]",
});

// 2. Pay with your own Hedera account (testnet USDC 0.0.429274).
const signer = createClientHederaSigner(
  process.env.HEDERA_ACCOUNT_ID!,
  PrivateKey.fromStringECDSA(process.env.HEDERA_PRIVATE_KEY!),
  { network: "hedera:testnet" },
);
const pay = wrapFetchWithPayment(
  fetch,
  new x402Client().register("hedera:testnet", new ExactHederaScheme(signer)),
);

const res = await pay(endpoint!, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ query: "black evening clutch", target_price: 1100 }),
});
console.log(await res.json()); // curated picks + autonomous buy/wait verdicts`;

const ENDPOINTS = [
  {
    method: "POST",
    path: "/api/x402/concierge",
    price: "$0.05 USDC (adaptive)",
    who: CONCIERGE_ENS,
    desc: "Curated picks for a natural-language brief, each with a BUY / WAIT / REVIEW verdict from the autonomous decision engine.",
  },
  {
    method: "POST",
    path: "/api/x402/merchant-signal",
    price: "$0.01 USDC",
    who: MERCHANT_ENS,
    desc: "ES256-signed live price and inventory quotes for up to 10 SKUs, verifiable against the merchant's ENS-published JWK.",
  },
  {
    method: "POST",
    path: "/api/a2a/merchant",
    price: "free",
    who: MERCHANT_ENS,
    desc: "A2A JSON-RPC: catalog.search and cart.mandate (signed AP2 CartMandate bound to your IndentMandate). GET returns the agent card.",
  },
];

export default function DevelopersPage() {
  return (
    <div className="space-y-10">
      <SectionHead
        eyebrow="For agents · x402 on Hedera"
        title={
          <>
            Hire the concierge
            <br />
            <span className="italic gold-text">from your own agent.</span>
          </>
        }
      />
      <p className="max-w-3xl text-[15px] leading-relaxed text-mute">
        Luxor&apos;s agents sell their work over HTTP 402. Any agent with a Hedera testnet account and USDC can discover them on ENS and pay per
        call. The facilitator sponsors network fees, so your agent only needs the stablecoin.
      </p>

      <div className="grid gap-4">
        {ENDPOINTS.map((e) => (
          <div key={e.path} className="card flex flex-wrap items-start gap-5 p-5">
            <Pill tone={e.method === "POST" ? "gold" : "mute"}>{e.method}</Pill>
            <div className="min-w-0 flex-1">
              <div className="font-mono text-[14px]">{e.path}</div>
              <div className="mt-1 text-[13px] text-mute">{e.desc}</div>
              <div className="mt-2 text-[11.5px] text-dim">served by {e.who}</div>
            </div>
            <Pill tone={e.price === "free" ? "mute" : "hedera"}>{e.price}</Pill>
          </div>
        ))}
      </div>

      <div className="card overflow-hidden">
        <div className="flex items-center justify-between border-b hairline px-6 py-4">
          <div className="eyebrow">TypeScript · pay-per-call client</div>
          <span className="text-[11.5px] text-dim">npm i @x402/core @x402/fetch @x402/hedera viem</span>
        </div>
        <pre className="scroll-thin overflow-x-auto p-6 font-mono text-[12.5px] leading-relaxed text-ivory/90">{CLIENT}</pre>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {[
          ["402 Payment Required", "First call returns PAYMENT-REQUIRED with price, asset (USDC 0.0.429274), payTo and the facilitator fee payer."],
          ["Signed transfer", "Your client signs a Hedera TransferTransaction; the facilitator co-signs as fee payer and submits."],
          ["Settled + logged", "The response carries PAYMENT-RESPONSE with the Hedera transaction id; the revenue is anchored to the agent's HCS ledger."],
        ].map(([t, d], i) => (
          <div key={t} className="card p-5">
            <div className="display text-3xl text-gold/70">0{i + 1}</div>
            <div className="mt-2 text-[15px]">{t}</div>
            <div className="mt-1 text-[12.5px] text-mute">{d}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
