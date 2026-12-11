"""
Local Voice Inference Server for Luxor (`POST /api/voice/query`).

Pipeline:
1. Decode browser `webm`/`ogg`/`wav` upload to 16kHz mono float32 audio (using `soundfile`
   or PyAV `av` for browser MediaRecorder Opus/WebM streams — no external FFmpeg binary needed).
2. Silero VAD: trim leading and trailing silence to cut Whisper compute & latency.
3. Local Whisper STT: loads merged LoRA adapter from `voice_research/checkpoints/whisper-luxor-lora/`
   with automatic fallback to base `openai/whisper-tiny` in fp16 on 4GB VRAM GPU.
4. Luxor Shopping Agent bridge: forwards the recognized transcript to either:
   - Next.js Concierge Search API (port 3000) so the web UI gets structured
     `{ intent, results, discovery }` cards + concierge reply, OR
   - Python A2A Shopping Agent (port 8001) if Next.js isn't running.
5. Local Neural TTS: synthesizes `reply_text` via `kokoro` (82M), `piper-tts`, or Windows SAPI5
   (`pyttsx3`), returning base64 WAV audio (with graceful empty-audio fallback if none installed).
"""

from __future__ import annotations

import base64
import io
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import httpx
import numpy as np
import soundfile as sf
import torch
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from transformers import WhisperForConditionalGeneration, WhisperProcessor

REPO_ROOT = Path(__file__).resolve().parents[1]
VOICE_DIR = Path(__file__).resolve().parent
CHECKPOINT_DIR = VOICE_DIR / "checkpoints" / "whisper-luxor-lora"
BASE_MODEL_NAME = os.getenv("LUXOR_WHISPER_MODEL", "openai/whisper-tiny")
TARGET_SR = 16000

LOCALHOST_HOST = "localhost"
NEXT_CONCIERGE_URL = os.getenv("LUXOR_CONCIERGE_URL", f"http://{LOCALHOST_HOST}:3000/api/concierge/search")
PYTHON_SA_URL = os.getenv("LUXOR_SA_A2A_URL", f"http://{LOCALHOST_HOST}:8001")


def _resample_1d(wav: np.ndarray, orig_sr: int, target_sr: int = TARGET_SR) -> np.ndarray:
    if orig_sr == target_sr or wav.size == 0:
        return wav.astype(np.float32)
    t = torch.from_numpy(wav.astype(np.float32)).view(1, 1, -1)
    new_len = max(1, int(round(wav.size * target_sr / orig_sr)))
    out = torch.nn.functional.interpolate(t, size=new_len, mode="linear", align_corners=False)
    return out.view(-1).numpy().astype(np.float32)


def decode_audio_bytes_to_16k(raw_bytes: bytes, filename: str = "audio.webm") -> np.ndarray:
    """Decode WAV/FLAC via soundfile or WebM/Opus/MP4 via PyAV (`av`) into 16kHz mono float32."""
    if not raw_bytes:
        return np.zeros(0, dtype=np.float32)

    # 1. Try direct soundfile decode (works for WAV, FLAC, OGG/Vorbis)
    try:
        audio, sr = sf.read(io.BytesIO(raw_bytes), dtype="float32")
        if audio.ndim > 1:
            audio = np.mean(audio, axis=-1)
        return _resample_1d(audio, sr, TARGET_SR)
    except Exception:
        pass

    # 2. Decode browser MediaRecorder WebM/Opus via PyAV (bundled FFmpeg libs, zero PATH setup)
    try:
        import av

        container = av.open(io.BytesIO(raw_bytes))
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=TARGET_SR)
        frames_out = []
        for frame in container.decode(audio=0):
            resampled_frames = resampler.resample(frame)
            for rf in resampled_frames:
                arr = rf.to_ndarray()
                frames_out.append(arr.reshape(-1))
        if frames_out:
            return np.concatenate(frames_out, axis=0).astype(np.float32)
    except Exception as av_err:
        # 3. Last resort: system ffmpeg if installed
        try:
            suffix = Path(filename).suffix or ".webm"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp_in:
                tmp_in.write(raw_bytes)
                in_path = tmp_in.name
            out_path = in_path + ".wav"
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-i", in_path, "-ac", "1", "-ar", str(TARGET_SR), out_path],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                )
                audio, sr = sf.read(out_path, dtype="float32")
                return _resample_1d(audio, sr, TARGET_SR)
            finally:
                for p in (in_path, out_path):
                    if os.path.exists(p):
                        os.remove(p)
        except Exception:
            raise HTTPException(
                status_code=400,
                detail=f"Could not decode audio payload ({filename}). Install `av` or `soundfile`: {av_err}",
            )

    return np.zeros(0, dtype=np.float32)


class SileroVADTrimmer:
    """Trims leading & trailing silence using Silero VAD, with RMS energy fallback."""

    def __init__(self) -> None:
        self.model = None
        self.get_speech_timestamps = None
        try:
            from silero_vad import get_speech_timestamps, load_silero_vad

            self.model = load_silero_vad()
            self.get_speech_timestamps = get_speech_timestamps
        except Exception as exc:
            print(f"[VoiceAPI] Silero VAD unavailable ({exc}); using RMS energy trim fallback.", file=sys.stderr)

    def trim(self, audio_16k: np.ndarray, pad_ms: int = 180) -> np.ndarray:
        if audio_16k.size < 320:
            return audio_16k

        pad_samples = int(TARGET_SR * pad_ms / 1000)

        if self.model is not None and self.get_speech_timestamps is not None:
            wav_tensor = torch.from_numpy(audio_16k)
            timestamps = self.get_speech_timestamps(
                wav_tensor,
                self.model,
                sampling_rate=TARGET_SR,
                threshold=0.35,
                min_speech_duration_ms=120,
                min_silence_duration_ms=150,
            )
            if timestamps:
                start = max(0, timestamps[0]["start"] - pad_samples)
                end = min(audio_16k.size, timestamps[-1]["end"] + pad_samples)
                return audio_16k[start:end]

        # Lightweight RMS energy fallback
        frame_len = 320  # 20ms
        n_frames = audio_16k.size // frame_len
        if n_frames == 0:
            return audio_16k
        frames = audio_16k[: n_frames * frame_len].reshape(n_frames, frame_len)
        rms = np.sqrt(np.mean(frames ** 2, axis=1))
        thresh = max(0.008, float(np.percentile(rms, 25)) * 2.2)
        active = np.where(rms > thresh)[0]
        if active.size == 0:
            return audio_16k
        start = max(0, int(active[0]) * frame_len - pad_samples)
        end = min(audio_16k.size, int(active[-1] + 1) * frame_len + pad_samples)
        return audio_16k[start:end]


class LuxorWhisperSTT:
    """Loads fine-tuned LoRA checkpoint if available, otherwise falls back to base whisper-tiny."""

    def __init__(self) -> None:
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.use_amp = self.device.type == "cuda"
        self.adapter_loaded = False

        self.processor = WhisperProcessor.from_pretrained(BASE_MODEL_NAME, language="en", task="transcribe")
        base_model = WhisperForConditionalGeneration.from_pretrained(BASE_MODEL_NAME)
        base_model.config.forced_decoder_ids = None
        base_model.config.suppress_tokens = []

        if (CHECKPOINT_DIR / "adapter_config.json").exists():
            try:
                from peft import PeftModel

                peft_model = PeftModel.from_pretrained(base_model, str(CHECKPOINT_DIR))
                base_model = peft_model.merge_and_unload()
                self.adapter_loaded = True
                print(f"[VoiceAPI] Loaded & merged LoRA adapter from {CHECKPOINT_DIR}")
            except Exception as exc:
                print(f"[VoiceAPI] Failed to load LoRA adapter ({exc}); falling back to base.", file=sys.stderr)
        else:
            print(f"[VoiceAPI] No LoRA checkpoint at {CHECKPOINT_DIR}; using base {BASE_MODEL_NAME}.")

        self.model = base_model.to(self.device)
        self.model.eval()

        # Warmup once on startup so the first user voice query is fast
        dummy = np.zeros(TARGET_SR, dtype=np.float32)
        _ = self.transcribe(dummy)

    @torch.no_grad()
    def transcribe(self, audio_16k: np.ndarray) -> str:
        if audio_16k.size < 160:
            return ""
        input_features = self.processor.feature_extractor(
            audio_16k, sampling_rate=TARGET_SR, return_tensors="pt"
        ).input_features.to(self.device)

        with torch.amp.autocast(device_type=self.device.type, dtype=torch.float16, enabled=self.use_amp):
            generated_ids = self.model.generate(input_features, max_new_tokens=128)
        if self.device.type == "cuda":
            torch.cuda.synchronize()

        text = self.processor.batch_decode(generated_ids, skip_special_tokens=True)[0].strip()
        return text


class LocalTTSSynthesizer:
    """Synthesizes concise speech locally (`kokoro` -> `piper` -> `pyttsx3` -> clean empty fallback)."""

    def __init__(self) -> None:
        self.backend = "none"
        self.kokoro_pipeline = None
        self.piper_voice = None

        # 1. Try Kokoro-82M (`pip install kokoro`)
        try:
            from kokoro import KPipeline

            self.kokoro_pipeline = KPipeline(lang_code="a")
            self.backend = "kokoro"
            print("[VoiceAPI] Local TTS initialized: Kokoro-82M")
            return
        except Exception:
            pass

        # 2. Try Piper TTS if a local .onnx voice model is configured
        piper_model = os.getenv("PIPER_MODEL_PATH", "")
        if piper_model and os.path.exists(piper_model):
            try:
                from piper.voice import PiperVoice

                self.piper_voice = PiperVoice.load(piper_model)
                self.backend = "piper"
                print(f"[VoiceAPI] Local TTS initialized: Piper ({piper_model})")
                return
            except Exception:
                pass

        # 3. Try offline Windows SAPI5 via pyttsx3
        try:
            import pyttsx3  # noqa: F401

            self.backend = "pyttsx3"
            print("[VoiceAPI] Local TTS initialized: pyttsx3 (Windows SAPI5)")
            return
        except Exception:
            pass

        print("[VoiceAPI] No local TTS engine installed; audio_base64 will return null.", file=sys.stderr)

    @staticmethod
    def _clean_for_speech(text: str) -> str:
        clean = re.sub(r"[`*_#]+", "", text)
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean[:320]

    def synthesize_base64(self, text: str) -> Tuple[Optional[str], str]:
        speech_text = self._clean_for_speech(text)
        if not speech_text or self.backend == "none":
            return None, self.backend

        try:
            if self.backend == "kokoro" and self.kokoro_pipeline is not None:
                chunks = []
                for _, _, audio in self.kokoro_pipeline(speech_text, voice="af_heart", speed=1.05):
                    chunks.append(np.asarray(audio, dtype=np.float32))
                if chunks:
                    full_audio = np.concatenate(chunks, axis=0)
                    buf = io.BytesIO()
                    sf.write(buf, full_audio, 24000, format="WAV", subtype="PCM_16")
                    return base64.b64encode(buf.getvalue()).decode("ascii"), "kokoro"

            if self.backend == "piper" and self.piper_voice is not None:
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wav_file:
                    self.piper_voice.synthesize(speech_text, wav_file)
                return base64.b64encode(buf.getvalue()).decode("ascii"), "piper"

            if self.backend == "pyttsx3":
                import pyttsx3

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    tmp_path = tmp.name
                try:
                    engine = pyttsx3.init()
                    engine.setProperty("rate", 185)
                    engine.save_to_file(speech_text, tmp_path)
                    engine.runAndWait()
                    if os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 44:
                        wav_bytes = Path(tmp_path).read_bytes()
                        return base64.b64encode(wav_bytes).decode("ascii"), "pyttsx3"
                finally:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
        except Exception as exc:
            print(f"[VoiceAPI] TTS synthesis failed ({exc}); returning null audio.", file=sys.stderr)

        return None, self.backend


async def query_luxor_shopping_agent(transcript: str) -> Dict[str, Any]:
    """
    Route the recognized voice query to Luxor's existing Shopping Agent:
    1. Prefer Next.js Concierge Search (`/api/concierge/search`) so the frontend receives
       full `{ intent, results, discovery }` product cards + concierge reply.
    2. Fall back to Python A2A Shopping Agent (port 8001) if Next.js isn't reachable.
    """
    async with httpx.AsyncClient(timeout=25.0) as client:
        # Primary: Next.js Luxor Concierge
        try:
            resp = await client.post(NEXT_CONCIERGE_URL, json={"query": transcript})
            if resp.status_code == 200:
                data = resp.json()
                reply_text = (
                    data.get("intent", {}).get("reply")
                    or f"Found {len(data.get('results', []))} matching pieces in Maison Luxor."
                )
                return {
                    "reply_text": reply_text,
                    "concierge": data,
                }
        except Exception:
            pass

        # Fallback: Python A2A Shopping Agent (port 8001)
        try:
            a2a_payload = {
                "jsonrpc": "2.0",
                "id": "voice-query-1",
                "method": "message/send",
                "params": {
                    "message": {
                        "role": "user",
                        "parts": [{"kind": "text", "text": transcript}],
                        "messageId": f"voice-{int(time.time() * 1000)}",
                    }
                },
            }
            resp = await client.post(PYTHON_SA_URL, json=a2a_payload)
            if resp.status_code == 200:
                body = resp.json()
                artifacts = body.get("result", {}).get("artifacts", [])
                for art in artifacts:
                    for part in art.get("parts", []):
                        if part.get("text"):
                            return {"reply_text": part["text"], "concierge": None}
        except Exception:
            pass

    return {
        "reply_text": f"Heard: \"{transcript}\". Start the Luxor web app or Shopping Agent to fetch live catalog matches.",
        "concierge": None,
    }


app = FastAPI(title="Luxor Local Voice AI Inference Server", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

vad_trimmer = SileroVADTrimmer()
stt_engine = LuxorWhisperSTT()
tts_engine = LocalTTSSynthesizer()


@app.get("/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "device": str(stt_engine.device),
        "fp16": stt_engine.use_amp,
        "lora_loaded": stt_engine.adapter_loaded,
        "checkpoint_dir": str(CHECKPOINT_DIR),
        "tts_backend": tts_engine.backend,
    }


@app.post("/api/voice/query")
async def voice_query(
    audio: UploadFile = File(...),
    skip_agent: bool = Form(False),
) -> Dict[str, Any]:
    t_total_start = time.perf_counter()

    raw_bytes = await audio.read()
    audio_16k = decode_audio_bytes_to_16k(raw_bytes, filename=audio.filename or "audio.webm")
    if audio_16k.size < 160:
        raise HTTPException(status_code=400, detail="Audio recording was empty or too short.")

    # 1. Silero VAD silence trim
    t0 = time.perf_counter()
    trimmed_audio = vad_trimmer.trim(audio_16k)
    vad_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    # 2. Local Whisper STT (LoRA fine-tuned or base fallback)
    t0 = time.perf_counter()
    transcript = stt_engine.transcribe(trimmed_audio)
    stt_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    if not transcript:
        total_ms = round((time.perf_counter() - t_total_start) * 1000.0, 1)
        return {
            "transcript": "",
            "reply_text": "I couldn't catch any speech—try holding the mic button a moment longer.",
            "audio_base64": None,
            "concierge": None,
            "model": {
                "lora_loaded": stt_engine.adapter_loaded,
                "tts_backend": tts_engine.backend,
            },
            "latency_ms": {
                "vad": vad_ms,
                "stt": stt_ms,
                "agent": 0.0,
                "tts": 0.0,
                "total": total_ms,
            },
        }

    # 3. Luxor Shopping Agent
    t0 = time.perf_counter()
    if skip_agent:
        agent_out = {"reply_text": transcript, "concierge": None}
    else:
        agent_out = await query_luxor_shopping_agent(transcript)
    agent_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    reply_text = agent_out["reply_text"]

    # 4. Local TTS
    t0 = time.perf_counter()
    audio_base64, tts_backend = tts_engine.synthesize_base64(reply_text)
    tts_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    total_ms = round((time.perf_counter() - t_total_start) * 1000.0, 1)

    return {
        "transcript": transcript,
        "reply_text": reply_text,
        "audio_base64": audio_base64,
        "concierge": agent_out["concierge"],
        "model": {
            "lora_loaded": stt_engine.adapter_loaded,
            "tts_backend": tts_backend,
        },
        "latency_ms": {
            "vad": vad_ms,
            "stt": stt_ms,
            "agent": agent_ms,
            "tts": tts_ms,
            "total": total_ms,
        },
    }


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("VOICE_PORT", "8004"))
    uvicorn.run("voice_research.voice_server:app", host="0.0.0.0", port=port, reload=False)
