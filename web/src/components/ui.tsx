"use client";

import { useState, type ReactNode } from "react";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function usd(n: number, digits = 0) {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function short(s: string, head = 6, tail = 4) {
  return s.length > head + tail + 1 ? `${s.slice(0, head)}…${s.slice(-tail)}` : s;
}

export function Hash({ value, href, head = 8, tail = 6, className }: { value: string; href?: string; head?: number; tail?: number; className?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <span className={cx("inline-flex items-center gap-1.5 font-mono text-[11.5px] text-mute", className)}>
      {href ? (
        <a href={href} target="_blank" rel="noreferrer" className="hover:text-gold-2 underline decoration-line-2 underline-offset-4 hover:decoration-gold">
          {short(value, head, tail)}
        </a>
      ) : (
        <span>{short(value, head, tail)}</span>
      )}
      <button
        aria-label="Copy"
        onClick={() => {
          navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 1200);
        }}
        className="text-dim hover:text-ivory transition"
      >
        {copied ? "✓" : "⧉"}
      </button>
    </span>
  );
}

type Tone = "gold" | "ok" | "warn" | "bad" | "mute" | "hedera" | "ens";
const TONES: Record<Tone, string> = {
  gold: "border-gold/40 text-gold-2 bg-gold/10",
  ok: "border-ok/35 text-ok bg-ok/10",
  warn: "border-warn/35 text-warn bg-warn/10",
  bad: "border-bad/40 text-bad bg-bad/10",
  mute: "border-line-2 text-mute bg-white/[0.02]",
  hedera: "border-hedera/40 text-hedera bg-hedera/10",
  ens: "border-ens/40 text-ens bg-ens/10",
};

export function Pill({ tone = "mute", children, dot, className }: { tone?: Tone; children: ReactNode; dot?: boolean; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10.5px] font-medium tracking-wide uppercase", TONES[tone], className)}>
      {dot && <span className="live-dot h-1.5 w-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

export function SectionHead({ eyebrow, title, children }: { eyebrow: string; title: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-6">
      <div>
        <div className="eyebrow mb-3">{eyebrow}</div>
        <h1 className="display text-4xl md:text-5xl leading-[1.02] text-ivory">{title}</h1>
      </div>
      {children}
    </div>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "ok" | "bad" | "gold" }) {
  return (
    <div className="card p-5">
      <div className="eyebrow">{label}</div>
      <div className={cx("display mt-2 text-3xl", tone === "ok" && "text-ok", tone === "bad" && "text-bad", tone === "gold" && "gold-text")}>{value}</div>
      {sub && <div className="mt-1 text-xs text-dim">{sub}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <span className={cx("inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent", className)} />;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center justify-center gap-2 px-6 py-14 text-center">
      <div className="display text-2xl text-ivory/90">{title}</div>
      {children && <div className="max-w-md text-sm text-mute">{children}</div>}
    </div>
  );
}

export async function api<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, body === undefined ? { cache: "no-store" } : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const j = (await r.json()) as T & { error?: string };
  if (!r.ok) throw new Error(j.error ?? `Request failed (${r.status})`);
  return j;
}
