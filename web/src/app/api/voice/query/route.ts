import { NextResponse, type NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type VoiceServerPayload = {
  transcript?: string;
  reply_text?: string;
  audio_base64?: string | null;
  audio_mime?: string;
  stt_model?: string;
  tts_backend?: string;
  model?: {
    lora_loaded?: boolean;
    tts_backend?: string;
  };
  concierge?: unknown;
  latency_ms?: {
    vad: number;
    stt: number;
    agent: number;
    tts: number;
    total: number;
  };
  detail?: string;
  error?: string;
};

export async function POST(req: NextRequest) {
  const voiceUrl =
    process.env.LUXOR_VOICE_SERVER_URL ?? "http://127.0.0.1:8004/api/voice/query";

  let formData: FormData;
  try {
    formData = await req.formData();
  } catch {
    return NextResponse.json(
      { error: "Expected multipart/form-data with an 'audio' file." },
      { status: 400 },
    );
  }

  const audio = formData.get("audio");
  if (!audio || !(audio instanceof Blob) || audio.size === 0) {
    return NextResponse.json(
      { error: "Missing or empty 'audio' file in multipart form." },
      { status: 400 },
    );
  }

  const forwardForm = new FormData();
  const filename =
    "name" in audio && typeof audio.name === "string" && audio.name
      ? audio.name
      : "luxor-voice.webm";
  forwardForm.append("audio", audio, filename);

  const skipAgent = formData.get("skip_agent");
  if (typeof skipAgent === "string") {
    forwardForm.append("skip_agent", skipAgent);
  }

  let upstream: Response;
  try {
    upstream = await fetch(voiceUrl, {
      method: "POST",
      body: forwardForm,
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      {
        error:
          "Local Luxor Voice AI server is offline. Start it with `python voice_research/voice_server.py` (port 8004).",
      },
      { status: 503 },
    );
  }

  let payload: VoiceServerPayload;
  try {
    payload = (await upstream.json()) as VoiceServerPayload;
  } catch {
    return NextResponse.json(
      { error: `Voice server returned non-JSON response (${upstream.status}).` },
      { status: 502 },
    );
  }

  if (!upstream.ok) {
    return NextResponse.json(
      {
        error:
          payload.detail ??
          payload.error ??
          `Voice server error (${upstream.status}).`,
      },
      { status: upstream.status },
    );
  }

  const sttModel =
    payload.stt_model ??
    (payload.model?.lora_loaded ? "whisper-luxor-lora" : "openai/whisper-tiny");
  const ttsBackend = payload.tts_backend ?? payload.model?.tts_backend ?? "none";

  return NextResponse.json({
    ...payload,
    audio_mime: payload.audio_mime ?? "audio/wav",
    stt_model: sttModel,
    tts_backend: ttsBackend,
  });
}
