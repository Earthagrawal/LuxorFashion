"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useStore } from "@/lib/client/store";
import { cx } from "./ui";

const LINKS = [
  { href: "/", label: "Atelier" },
  { href: "/agents", label: "Agents" },
  { href: "/treasury", label: "Treasury" },
  { href: "/ledger", label: "Ledger" },
  { href: "/orders", label: "Orders" },
  { href: "/developers", label: "Developers" },
];

type Status = { treasury: boolean; hedera: boolean; hcs: boolean; llm: boolean; ens: { concierge: string } };

export function Nav() {
  const path = usePathname();
  const bag = useStore((s) => s.bag);
  const count = bag.reduce((n, b) => n + b.qty, 0);
  const [status, setStatus] = useState<Status | null>(null);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    fetch("/api/status").then((r) => r.json()).then(setStatus).catch(() => null);
    const on = () => setScrolled(window.scrollY > 8);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  return (
    <header className={cx("fixed inset-x-0 top-0 z-50 transition-all", scrolled ? "glass border-b hairline" : "bg-transparent")}>
      <div className="mx-auto flex h-16 max-w-[1320px] items-center gap-8 px-5 md:px-8">
        <Link href="/" className="flex items-baseline gap-2">
          <span className="display text-[26px] font-semibold tracking-[0.18em] gold-text">LUXOR</span>
          <span className="hidden text-[9.5px] tracking-[0.3em] text-dim sm:inline">AGENTIC MAISON</span>
        </Link>
        <nav className="hidden items-center gap-1 lg:flex">
          {LINKS.map((l) => {
            const active = l.href === "/" ? path === "/" : path.startsWith(l.href);
            return (
              <Link
                key={l.href}
                href={l.href}
                className={cx(
                  "rounded-full px-3.5 py-1.5 text-[13px] transition",
                  active ? "bg-white/[0.06] text-ivory" : "text-mute hover:text-ivory",
                )}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <div className="hidden items-center gap-3 rounded-full border hairline px-3 py-1.5 md:flex">
            <Net label="ENS" on={!!status} tone="text-ens" />
            <Net label="Bloxchain" on={!!status?.treasury} tone="text-gold" />
            <Net label="Hedera" on={!!status?.hcs} tone="text-hedera" />
          </div>
          <Link
            href="/?bag=1"
            className="relative flex h-9 items-center gap-2 rounded-full border hairline px-3.5 text-[13px] text-ivory hover:border-gold"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M5 8h14l-1.2 12.2a1 1 0 0 1-1 .8H7.2a1 1 0 0 1-1-.8z M9 8V6a3 3 0 0 1 6 0v2" />
            </svg>
            Bag
            {count > 0 && <span className="grid h-5 min-w-5 place-items-center rounded-full bg-gold px-1 text-[10px] font-semibold text-ink">{count}</span>}
          </Link>
        </div>
      </div>
      <nav className="scroll-thin flex gap-1 overflow-x-auto px-5 pb-2 lg:hidden">
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href} className={cx("whitespace-nowrap rounded-full px-3 py-1 text-[12px]", path === l.href ? "bg-white/[0.07] text-ivory" : "text-mute")}>
            {l.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}

function Net({ label, on, tone }: { label: string; on: boolean; tone: string }) {
  return (
    <span className="flex items-center gap-1.5 text-[11px] text-mute">
      <span className={cx("h-1.5 w-1.5 rounded-full", on ? cx("live-dot bg-current", tone) : "bg-line-2")} />
      {label}
    </span>
  );
}
