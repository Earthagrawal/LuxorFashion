"use client";

import type { Step } from "@/lib/agents/orchestrator";
import { cx, Hash, Spinner } from "./ui";

const ICON: Record<Step["status"] | "run", string> = { ok: "✓", warn: "!", fail: "✕", skip: "–", run: "" };
const TONE: Record<Step["status"] | "run", string> = {
  ok: "border-ok/50 text-ok",
  warn: "border-warn/50 text-warn",
  fail: "border-bad/60 text-bad",
  skip: "border-line-2 text-dim",
  run: "border-gold/60 text-gold",
};

export function Steps({ steps, running }: { steps: Step[]; running?: string | null }) {
  return (
    <ol className="relative space-y-3">
      {steps.map((s, i) => (
        <li key={`${s.id}-${i}`} className="rise flex gap-3" style={{ animationDelay: `${i * 40}ms` }}>
          <span className={cx("mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border text-[10px] font-bold", TONE[s.status])}>{ICON[s.status]}</span>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] text-ivory/95">{s.label}</div>
            {s.detail && (
              <div className="mt-0.5 truncate text-[11.5px] text-dim">
                {/^(0x[0-9a-f]{16,}|\d+\.\d+\.\d+@)/i.test(s.detail) ? <Hash value={s.detail} href={s.link} head={10} tail={8} /> : s.detail}
                {s.link && !/^(0x|\d+\.\d+\.\d+@)/i.test(s.detail) && (
                  <a href={s.link} target="_blank" rel="noreferrer" className="ml-2 text-gold hover:text-gold-2">
                    view ↗
                  </a>
                )}
              </div>
            )}
          </div>
        </li>
      ))}
      {running && (
        <li className="flex gap-3">
          <span className={cx("mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border", TONE.run)}>
            <Spinner className="h-2.5 w-2.5 border-[1.5px]" />
          </span>
          <div className="text-[13px] text-gold-2">{running}</div>
        </li>
      )}
    </ol>
  );
}
