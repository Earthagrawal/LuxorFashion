# Luxor Voice AI — Low-Resource Hinglish / Indian-English ASR & Local Inference

Research and engineering write-up for fine-tuning **`openai/whisper-tiny`** with **LoRA (PEFT)** on a domain-specific Hinglish / Indian-English luxury fashion shopping dataset, served through a fully local, low-latency **Push-to-Talk (PTT)** voice pipeline on **Windows 10/11 with a 4GB VRAM GPU** (`NVIDIA GeForce GTX 1650`).

---

## 1. End-to-End Architecture

```text
Browser (Atelier.tsx)
  │  MediaRecorder (WebM/Opus, Push-to-Talk)
  ▼
Next.js API Proxy (web/src/app/api/voice/query/route.ts)
  │  POST /api/voice/query (multipart/form-data)
  ▼
FastAPI Voice Server (voice_research/voice_server.py :8004)
  ├─ 1. Audio Decode ──► PyAV (`av`) / soundfile -> 16 kHz mono float32 (no system FFmpeg needed)
  ├─ 2. Silero VAD   ──► Trim leading/trailing silence (RMS energy fallback)
  ├─ 3. Whisper STT  ──► `whisper-luxor-lora` (merged PEFT adapter) or `openai/whisper-tiny` (fp16)
  ├─ 4. Agent Bridge ──► Next.js `/api/concierge/search` (:3000) -> fallback Python SA A2A (:8001)
  └─ 5. Local TTS    ──► Kokoro-82M / Piper / Windows SAPI5 (`pyttsx3`) -> base64 WAV
```

### Key Components
- **`web/src/components/Atelier.tsx`**: Push-to-Talk microphone button inside the hero search `<form>` (mouse, touch, and keyboard accessible), live `voiceStatus` indicator, automatic base64 WAV playback, recognized transcript rendering, and a per-turn latency breakdown pill (`VAD · STT · Agent · TTS · Total`) + active STT model tag.
- **`web/src/app/api/voice/query/route.ts`**: Node.js Next.js proxy forwarding `multipart/form-data` audio blobs to `LUXOR_VOICE_SERVER_URL` (`http://127.0.0.1:8004/api/voice/query`), normalizing model metadata and returning a clean `503` error when the local voice server is offline.
- **`voice_research/voice_server.py`**: FastAPI inference server exposing `GET /health` and `POST /api/voice/query`, warming up Whisper on startup so interactive queries avoid cold-start overhead.

---

## 2. Windows 4GB VRAM Hardware Constraints & Optimizations

Running Whisper training and inference on a **4GB VRAM GPU** (e.g., GTX 1650) requires keeping memory overhead predictable:
- **Precision (`fp16` AMP)**: `torch.amp.autocast(device_type="cuda", dtype=torch.float16)` during both training (`train_lora.py`) and inference (`voice_server.py`). Master LoRA weights stay in `fp32` so `torch.amp.GradScaler("cuda")` never hits unscaling errors on `fp16` parameters.
- **Micro-Batching**: `batch_size=4`, `grad_accum=2` (effective batch size `8`), `num_workers=0` (required for clean Windows multiprocessing behavior), and `pin_memory=True` on CUDA.
- **Frozen Base + Cache Disabled**: Base `openai/whisper-tiny` weights are frozen (`use_cache=False` during training), restricting gradients strictly to LoRA attention adapters.
- **Zero External FFmpeg Dependency**: `PyAV` (`av`) decodes browser `WebM/Opus` streams in-memory directly to `16 kHz` mono tensors, avoiding Windows `PATH` friction.

---

## 3. Dataset & On-the-Fly Augmentation

### 50-Prompt Catalog-Grounded Dataset (`voice_research/prompts.json`)
`voice_research/record_dataset.py` generates and records **50 Hinglish / Indian-English shopping queries** grounded directly in real SKUs, colors, materials, categories, and prices from `web/src/data/catalog.json`, stratified across intents:
- **Search (16 prompts)** — e.g., *"Yaar noir Capucines Noir calfskin leather handbag dikhao everyday luxury ke liye"*
- **Price Filters (12 prompts)** — e.g., *"One thousand dollars ke neeche ... handbag dikhao"*
- **Autonomous Price Watches (8 prompts)** — e.g., *"... 550 dollars ke neeche aaye toh auto buy kar dena"*
- **Cart / Checkout / Governance (8 prompts)**
- **Agent / Ledger / Status Queries (6 prompts)**

Recorded WAVs (`16 kHz`, mono) are saved under `voice_research/dataset/clips/` with `metadata.csv` and an intent-stratified **80/20** split (`train.csv` / `val.csv`).

### Lightweight Tensor Augmentation (`voice_research/augment.py`)
Applied probabilistically (`prob=0.75`) on training waveforms without SoX/FFmpeg:
- **Light Gaussian Room Noise**: Random SNR in `[18.0, 32.0]` dB
- **Speed Perturbation**: Linear resampling rate in `[0.93, 1.07]`
- **Random Gain Jitter**: Volume scaling in `[-3.0, +3.0]` dB

---

## 4. LoRA Fine-Tuning Configuration (`voice_research/train_lora.py`)

| Hyperparameter | Value | Notes |
| :--- | :--- | :--- |
| Base Model | `openai/whisper-tiny` | 39M params; fast inference & fits comfortably in 4GB VRAM |
| Target Modules | `["q_proj", "v_proj"]` | Query & value attention projections |
| LoRA Rank (`r`) | `8` | Low-rank bottleneck to prevent overfitting on 40 train clips |
| LoRA Alpha (`lora_alpha`) | `16` | Scaling factor `2x` rank |
| LoRA Dropout | `0.05` | Regularization |
| Optimizer & LR | `AdamW` (`lr=1e-3`, `weight_decay=0.01`) | Cosine schedule with 10% linear warmup |
| Epochs / Batch | `12` epochs, `batch_size=4`, `grad_accum=2` | Effective batch size `8`, `fp16` AMP + gradient clipping (`1.0`) |

---

## 5. Results & Evaluation Placeholders

Run `python -m voice_research.train_lora` and `python -m voice_research.evaluate` after recording your 50 clips to populate the artifacts below.

### Training vs. Validation Loss Curve
![Whisper-Tiny LoRA Training & Validation Loss Curve](voice_research/outputs/loss_curve.png)
*(Generated at `voice_research/outputs/loss_curve.png`; raw epoch metrics saved to `voice_research/outputs/training_metrics.json`.)*

### Base vs. LoRA Evaluation (`voice_research/outputs/eval_report.md`)

| Model | Val Clips | WER (%) | CER (%) | Mean Latency (ms) | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `openai/whisper-tiny` (Base) | — | *TBD* | *TBD* | *TBD* | Zero-shot baseline on `val.csv` |
| `whisper-luxor-lora` (Fine-Tuned) | — | *TBD* | *TBD* | *TBD* | Merged LoRA adapter (`q_proj`, `v_proj`, `r=8`) |

---

## 6. PowerShell Commands (Windows)

Activate the virtual environment from repo root (`d:\Coding\Projects\app`):

```powershell
.\.venv\Scripts\Activate.ps1
```

### A. Validate Augmentation & Record the 50-Clip Dataset
```powershell
python voice_research/record_dataset.py --validate-aug
python -m voice_research.record_dataset
```
*(Optional: pass `--regenerate-prompts` to rebuild `prompts.json` from `web/src/data/catalog.json`.)*

### B. Fine-Tune Whisper-Tiny with LoRA
```powershell
python -m voice_research.train_lora
```

### C. Evaluate Base vs. Fine-Tuned LoRA
```powershell
python -m voice_research.evaluate
```

### D. Launch Both Servers (Local Demo)
Terminal 1 — Local Voice AI Server (`:8004`):
```powershell
.\.venv\Scripts\python.exe -m voice_research.voice_server
```
Terminal 2 — Next.js Frontend + Voice Proxy (`:3000`):
```powershell
cd web
npm run dev
```
Open `http://localhost:3000`, hold the **🎙 Hold to speak** button in the Atelier search bar, and release to transcribe, query the concierge, and hear the local TTS reply.
