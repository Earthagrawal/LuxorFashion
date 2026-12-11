"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CATALOG, CATEGORIES, type Product } from "@/data/catalog";
import { allQuotes, quote, type LiveQuote } from "@/lib/agents/pricing";
import type { ParsedIntent } from "@/lib/agents/concierge";
import type { ScoredProduct } from "@/lib/agents/merchant";
import { store } from "@/lib/client/store";
import { ProductArt } from "./ProductArt";
import { ProductSheet } from "./ProductSheet";
import { PulseCard } from "./PulseCard";
import { WatchPanel } from "./WatchPanel";
import { api, cx, Pill, Spinner, usd } from "./ui";

const PROMPTS = [
  "A black leather jacket for evening, under $5,000",
  "White sneakers for men — buy if they drop below $650",
  "Something festive in gold for her",
  "A travel duffle that will last a decade",
];

type VoiceLatency = {
  vad: number;
  stt: number;
  agent: number;
  tts: number;
  total: number;
};

type VoiceQueryResponse = {
  transcript: string;
  reply_text: string;
  audio_base64: string | null;
  audio_mime?: string;
  stt_model?: string;
  tts_backend?: string;
  concierge?: {
    intent: ParsedIntent;
    results: ScoredProduct[];
    discovery: Turn["discovery"];
  } | null;
  latency_ms: VoiceLatency;
};

type Turn = {
  q: string;
  viaVoice?: boolean;
  sttModel?: string;
  ttsBackend?: string;
  latencyMs?: VoiceLatency;
  intent?: ParsedIntent;
  results?: ScoredProduct[];
  discovery?: { merchant: string; a2a: string; verified: boolean };
  error?: string;
};

export function Atelier() {
  const [query, setQuery] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState<string | null>(null);
  const [cat, setCat] = useState<string>("All");
  const [open, setOpen] = useState<Product | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const chatRef = useRef<HTMLDivElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, []);

  const quotes = useMemo(() => new Map(allQuotes(now).map((q) => [q.sku_id, q])), [now]);
  const grid = useMemo(() => CATALOG.filter((p) => cat === "All" || p.category === cat), [cat]);
  const markdowns = useMemo(() => [...quotes.values()].filter((q) => q.markdown), [quotes]);

  async function ask(q: string) {
    if (!q.trim() || busy) return;
    setBusy(true);
    setQuery("");
    setTurns((t) => [...t, { q }]);
    try {
      const r = await api<{ intent: ParsedIntent; results: ScoredProduct[]; discovery: Turn["discovery"] }>("/api/concierge/search", { query: q });
      setTurns((t) => [...t.slice(0, -1), { q, ...r }]);
    } catch (e) {
      setTurns((t) => [...t.slice(0, -1), { q, error: (e as Error).message }]);
    } finally {
      setBusy(false);
      setTimeout(() => chatRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    }
  }

  function playBase64Audio(b64: string, mime = "audio/wav") {
    try {
      const binary = atob(b64);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      const blob = new Blob([bytes], { type: mime });
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.onended = () => URL.revokeObjectURL(url);
      void audio.play().catch(() => {
        // Browser autoplay policy may block if user gesture expired
      });
    } catch {
      // Ignore malformed audio payloads
    }
  }

  async function sendVoiceBlob(blob: Blob) {
    setBusy(true);
    setVoiceStatus("Transcribing & querying concierge…");
    setTurns((t) => [...t, { q: "🎙️ Processing voice query…", viaVoice: true }]);

    try {
      const fd = new FormData();
      fd.append("audio", blob, "luxor-voice.webm");
      const res = await fetch("/api/voice/query", { method: "POST", body: fd });
      const data = (await res.json()) as VoiceQueryResponse & { error?: string };
      if (!res.ok) throw new Error(data.error ?? `Voice request failed (${res.status})`);

      const recognized = data.transcript?.trim() || "(no speech detected)";
      setQuery(data.transcript?.trim() ?? "");

      if (data.audio_base64) {
        playBase64Audio(data.audio_base64, data.audio_mime ?? "audio/wav");
      }

      const fallbackIntent: ParsedIntent = data.concierge?.intent ?? {
        filters: {
          category: null,
          color: null,
          gender: null,
          occasion: null,
          material: null,
          max_price: null,
          keywords: [],
        },
        budget_usd: null,
        target_price: null,
        reply: data.reply_text,
        engine: "rules",
      };

      setTurns((t) => [
        ...t.slice(0, -1),
        {
          q: recognized,
          viaVoice: true,
          sttModel: data.stt_model,
          ttsBackend: data.tts_backend,
          latencyMs: data.latency_ms,
          intent: fallbackIntent,
          results: data.concierge?.results ?? [],
          discovery: data.concierge?.discovery,
        },
      ]);
      setVoiceStatus(null);
    } catch (e) {
      const msg = (e as Error).message;
      setTurns((t) => [...t.slice(0, -1), { q: "🎙️ Voice query", viaVoice: true, error: msg }]);
      setVoiceStatus(null);
    } finally {
      setBusy(false);
      setTimeout(() => chatRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    }
  }

  async function startRecording() {
    if (busy || recording) return;
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setVoiceStatus("Microphone API unavailable in this browser.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      audioChunksRef.current = [];
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop());
        streamRef.current = null;
        const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (blob.size > 250) {
          void sendVoiceBlob(blob);
        } else {
          setVoiceStatus("Recording too short — hold the mic button while speaking.");
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
      setVoiceStatus("Listening… release mic to send");
    } catch {
      setVoiceStatus("Microphone permission denied.");
    }
  }

  function stopRecording() {
    if (!recording) return;
    setRecording(false);
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
  }

  return (
    <>
      {/* ---------------- Hero ---------------- */}
      <section className="relative grid gap-10 pt-6 lg:grid-cols-[1.25fr_0.75fr] lg:pt-12">
        <div>
          <div className="mb-6 flex flex-wrap gap-2">
            <Pill tone="ens">ENSv2 identity</Pill>
            <Pill tone="gold">Bloxchain guardrails</Pill>
            <Pill tone="hedera">x402 · Hedera consensus</Pill>
          </div>
          <h1 className="display text-[44px] leading-[0.98] md:text-[76px]">
            Luxury, acquired by
            <br />
            <span className="italic gold-text">agents you can verify.</span>
          </h1>
          <p className="mt-6 max-w-xl text-[15px] leading-relaxed text-mute">
            Tell the Luxor concierge what you want and the price you&apos;re willing to pay. It finds the merchant through ENS, pays for verified
            market intelligence on its own, and buys within limits enforced on-chain. Every decision is written to Hedera.
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(query);
            }}
            className="mt-9 flex items-center gap-2 rounded-full border border-line-2 bg-ink-2/80 p-1.5 pl-6 shadow-[0_20px_60px_-30px_rgba(201,164,92,0.5)] focus-within:border-gold/60"
          >
            <span className="text-gold">✦</span>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Describe the piece, the occasion, your price…"
              className="h-11 flex-1 bg-transparent text-[15px] outline-none placeholder:text-dim"
            />
            <button
              type="button"
              disabled={busy && !recording}
              title="Hold to speak (Push-to-Talk)"
              aria-label={recording ? "Release to send voice query" : "Hold to speak"}
              aria-pressed={recording}
              onMouseDown={() => void startRecording()}
              onMouseUp={stopRecording}
              onMouseLeave={() => {
                if (recording) stopRecording();
              }}
              onTouchStart={(e) => {
                e.preventDefault();
                void startRecording();
              }}
              onTouchEnd={(e) => {
                e.preventDefault();
                stopRecording();
              }}
              onTouchCancel={stopRecording}
              onKeyDown={(e) => {
                if ((e.key === " " || e.key === "Enter") && !recording) {
                  e.preventDefault();
                  void startRecording();
                }
              }}
              onKeyUp={(e) => {
                if ((e.key === " " || e.key === "Enter") && recording) {
                  e.preventDefault();
                  stopRecording();
                }
              }}
              className={cx(
                "flex h-11 shrink-0 items-center gap-2 rounded-full border px-4 text-xs font-medium transition select-none",
                recording
                  ? "animate-pulse border-bad/70 bg-bad/15 text-bad shadow-[0_0_20px_rgba(229,57,53,0.35)]"
                  : "border-gold/40 bg-gold/10 text-gold-2 hover:border-gold/70 hover:bg-gold/20 disabled:opacity-50",
              )}
            >
              <span aria-hidden="true">{recording ? "●" : "🎙"}</span>
              <span className="hidden sm:inline">{recording ? "Release" : "Hold to speak"}</span>
            </button>
            <button disabled={busy} className="btn-gold flex h-11 items-center gap-2 rounded-full px-6 text-sm font-semibold">
              {busy ? <Spinner /> : null} Ask concierge
            </button>
          </form>
          {voiceStatus && (
            <div className="mt-2.5 flex items-center gap-2 pl-4 text-[12px] text-gold-2" role="status" aria-live="polite">
              <span className={cx("h-2 w-2 rounded-full", recording ? "animate-ping bg-bad" : "bg-gold")} />
              <span>{voiceStatus}</span>
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            {PROMPTS.map((p) => (
              <button key={p} onClick={() => ask(p)} className="rounded-full border hairline px-3.5 py-1.5 text-[12px] text-mute transition hover:border-gold/50 hover:text-ivory">
                {p}
              </button>
            ))}
          </div>
        </div>
        <PulseCard />
      </section>

      {/* ---------------- Live price ticker ---------------- */}
      <div className="relative mt-16 overflow-hidden border-y hairline py-3">
        <div className="marquee flex w-max gap-10 whitespace-nowrap">
          {[...CATALOG, ...CATALOG].map((p, i) => {
            const q = quotes.get(p.id)!;
            return (
              <span key={i} className="flex items-center gap-2 text-[12px]">
                <span className="text-dim">{p.id}</span>
                <span className="text-ivory/90">{p.name}</span>
                <span className={cx("font-mono", q.change_pct < -5 ? "text-ok" : q.change_pct > 0 ? "text-mute" : "text-ivory/80")}>{usd(q.price)}</span>
                <span className={cx("font-mono text-[11px]", q.change_pct < 0 ? "text-ok" : "text-bad/80")}>
                  {q.change_pct > 0 ? "▲" : "▼"} {Math.abs(q.change_pct)}%
                </span>
              </span>
            );
          })}
        </div>
      </div>

      {/* ---------------- Concierge conversation ---------------- */}
      {turns.length > 0 && (
        <section ref={chatRef} className="mt-14 scroll-mt-24 space-y-10">
          {turns.map((t, i) => (
            <div key={i} className="rise">
              <div className="flex justify-end">
                <div className="max-w-xl rounded-2xl rounded-br-sm border hairline bg-white/[0.04] px-5 py-3 text-[14px]">{t.q}</div>
              </div>
              <div className="mt-4 flex gap-4">
                <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full border border-gold/40 bg-gold/10 text-gold">✦</div>
                <div className="min-w-0 flex-1">
                  {!t.intent && !t.error && (
                    <div className="flex items-center gap-2 text-sm text-mute">
                      <Spinner /> Resolving merchant.luxorfashion.eth and querying its A2A endpoint…
                    </div>
                  )}
                  {t.error && <div className="text-sm text-bad">{t.error}</div>}
                  {t.intent && (
                    <>
                      <p className="display text-2xl leading-snug text-ivory/95">{t.intent.reply}</p>
                      <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px]">
                        {Object.entries(t.intent.filters)
                          .filter(([k, v]) => v && k !== "keywords")
                          .map(([k, v]) => (
                            <Pill key={k}>
                              {k.replace("_", " ")}: {k === "max_price" ? usd(Number(v)) : String(v)}
                            </Pill>
                          ))}
                        {t.intent.target_price && <Pill tone="gold">buy below {usd(t.intent.target_price)}</Pill>}
                        {t.discovery && (
                          <Pill tone="ens">
                            via {t.discovery.merchant} {t.discovery.verified ? "· ENSIP-25 ✓" : ""}
                          </Pill>
                        )}
                        <span className="text-dim">intent · {t.intent.engine === "gemini" ? "Gemini" : "rules"}</span>
                        {(t.viaVoice || t.latencyMs) && (
                          <>
                            <Pill tone="gold">{t.sttModel ?? "openai/whisper-tiny"}</Pill>
                            {t.latencyMs && (
                              <span
                                className="rounded-full border border-gold/25 bg-gold/[0.06] px-2.5 py-0.5 font-mono text-[10.5px] text-ivory/80"
                                title={`TTS backend: ${t.ttsBackend ?? "none"}`}
                              >
                                VAD {Math.round(t.latencyMs.vad)}ms · STT {Math.round(t.latencyMs.stt)}ms · Agent {Math.round(t.latencyMs.agent)}ms · TTS {Math.round(t.latencyMs.tts)}ms · Total {Math.round(t.latencyMs.total)}ms
                              </span>
                            )}
                          </>
                        )}
                      </div>
                      <div className="mt-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4">
                        {(t.results ?? []).map((r) => (
                          <Card key={r.product.id} p={r.product} q={quote(r.product, now)} onOpen={() => setOpen(r.product)} target={t.intent?.target_price ?? null} />
                        ))}
                        {t.results?.length === 0 && <div className="col-span-full text-sm text-mute">Nothing in the current collection matches. Try loosening a constraint.</div>}
                      </div>
                    </>
                  )}
                </div>
              </div>
            </div>
          ))}
        </section>
      )}

      {/* ---------------- Watches ---------------- */}
      <WatchPanel />

      {/* ---------------- Collection ---------------- */}
      <section className="mt-20">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <div className="eyebrow mb-3">The collection · priced live by the merchant agent</div>
            <h2 className="display text-4xl md:text-5xl">Maison Luxor</h2>
          </div>
          <div className="text-right text-xs text-dim">
            {markdowns.length} flash markdowns this pricing epoch
            <br />
            quotes refresh every 10 minutes
          </div>
        </div>
        <div className="scroll-thin mt-6 flex gap-2 overflow-x-auto pb-2">
          {["All", ...CATEGORIES].map((c) => (
            <button
              key={c}
              onClick={() => setCat(c)}
              className={cx("whitespace-nowrap rounded-full border px-4 py-1.5 text-[12.5px] transition", cat === c ? "border-gold/60 bg-gold/10 text-gold-2" : "hairline text-mute hover:text-ivory")}
            >
              {c}
            </button>
          ))}
        </div>
        <div className="mt-6 grid grid-cols-2 gap-x-4 gap-y-8 md:grid-cols-3 xl:grid-cols-4">
          {grid.map((p) => (
            <Card key={p.id} p={p} q={quotes.get(p.id)!} onOpen={() => setOpen(p)} />
          ))}
        </div>
      </section>

      {open && <ProductSheet product={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function Card({ p, q, onOpen, target }: { p: Product; q: LiveQuote; onOpen: () => void; target?: number | null }) {
  const below = q.price < p.price;
  return (
    <article className="group cursor-pointer" onClick={onOpen}>
      <div className="relative overflow-hidden rounded-2xl border hairline">
        <ProductArt product={p} className="aspect-[4/5] w-full transition duration-700 group-hover:scale-[1.04]" />
        <div className="absolute left-3 top-3 flex gap-1.5">
          {q.markdown && <Pill tone="ok">Flash −{Math.round(((p.price - q.price) / p.price) * 100)}%</Pill>}
          {!p.inStock && <Pill tone="bad">Sold out</Pill>}
        </div>
        <button
          onClick={(e) => {
            e.stopPropagation();
            store.addToBag(p.id);
          }}
          disabled={!p.inStock}
          className="absolute bottom-3 right-3 translate-y-2 rounded-full bg-ivory px-4 py-2 text-[12px] font-semibold text-ink opacity-0 shadow-lg transition group-hover:translate-y-0 group-hover:opacity-100 disabled:hidden"
        >
          + Add to bag
        </button>
      </div>
      <div className="mt-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="display truncate text-[19px] leading-tight">{p.name}</div>
          <div className="truncate text-[12px] text-dim">
            {p.gender} · {p.color ?? "—"} · {p.material ?? p.type}
          </div>
        </div>
        <div className="text-right">
          <div className={cx("text-[14px]", below ? "text-ok" : "text-ivory")}>{usd(q.price)}</div>
          {below && <div className="text-[11px] text-dim line-through">{usd(p.price)}</div>}
          {target && <div className={cx("text-[10.5px]", q.price <= target ? "text-ok" : "text-warn")}>target {usd(target)}</div>}
        </div>
      </div>
    </article>
  );
}
