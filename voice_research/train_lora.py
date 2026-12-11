"""
PyTorch LoRA fine-tuning script for `openai/whisper-tiny` on Luxor's Hinglish / Indian-English
shopping dataset, tuned for a Windows 4GB VRAM GPU (`fp16=True`, `batch_size=4`, `grad_accum=2`).

Saves:
- LoRA adapter + processor to `voice_research/checkpoints/whisper-luxor-lora/`
- Training vs. validation loss curve to `voice_research/outputs/loss_curve.png`
- Raw step/epoch metrics JSON to `voice_research/outputs/training_metrics.json`
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf
import torch
from peft import LoraConfig, TaskType, get_peft_model
from torch.utils.data import DataLoader, Dataset
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from voice_research.augment import LuxorAudioAugmenter

REPO_ROOT = Path(__file__).resolve().parents[1]
VOICE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = VOICE_DIR / "dataset"
DEFAULT_CHECKPOINT_DIR = VOICE_DIR / "checkpoints" / "whisper-luxor-lora"
DEFAULT_OUTPUT_DIR = VOICE_DIR / "outputs"
MODEL_NAME = "openai/whisper-tiny"
TARGET_SR = 16000


def seed_everything(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def load_wav_16k(path: Path) -> torch.Tensor:
    audio, sr = sf.read(str(path), dtype="float32")
    if audio.ndim > 1:
        audio = np.mean(audio, axis=-1)
    wav = torch.from_numpy(audio.astype(np.float32))
    if sr != TARGET_SR and wav.numel() > 0:
        new_len = max(1, int(round(wav.numel() * TARGET_SR / sr)))
        wav = torch.nn.functional.interpolate(
            wav.view(1, 1, -1), size=new_len, mode="linear", align_corners=False
        ).view(-1)
    return wav


class LuxorWhisperDataset(Dataset):
    def __init__(
        self,
        csv_path: Path,
        processor: WhisperProcessor,
        augmenter: LuxorAudioAugmenter | None = None,
        max_audio_sec: float = 20.0,
    ) -> None:
        if not csv_path.exists():
            raise FileNotFoundError(
                f"Split file not found: {csv_path}\n"
                "Record your dataset first with: python -m voice_research.record_dataset"
            )
        with csv_path.open("r", newline="", encoding="utf-8") as f:
            self.rows: List[Dict[str, str]] = list(csv.DictReader(f))
        if not self.rows:
            raise ValueError(f"{csv_path} has 0 rows.")

        self.processor = processor
        self.augmenter = augmenter
        self.max_samples = int(max_audio_sec * TARGET_SR)

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        row = self.rows[idx]
        wav_path = REPO_ROOT / row["audio_path"]
        wav = load_wav_16k(wav_path)
        if wav.numel() > self.max_samples:
            wav = wav[: self.max_samples]

        if self.augmenter is not None:
            wav = self.augmenter(wav)

        input_features = self.processor.feature_extractor(
            wav.numpy(), sampling_rate=TARGET_SR, return_tensors="pt"
        ).input_features[0]

        labels = self.processor.tokenizer(
            row["text"],
            max_length=224,
            truncation=True,
        ).input_ids

        return {
            "input_features": input_features,
            "labels": labels,
        }


@dataclass
class WhisperSeq2SeqCollator:
    pad_token_id: int

    def __call__(self, features: List[Dict[str, Any]]) -> Dict[str, torch.Tensor]:
        input_features = torch.stack([f["input_features"] for f in features])
        max_label_len = max(len(f["labels"]) for f in features)
        padded_labels = []
        for f in features:
            seq = f["labels"]
            pad_len = max_label_len - len(seq)
            padded = seq + [-100] * pad_len
            padded_labels.append(padded)
        labels = torch.tensor(padded_labels, dtype=torch.long)
        return {
            "input_features": input_features,
            "labels": labels,
        }


@torch.no_grad()
def evaluate_loss(
    model: torch.nn.Module,
    val_loader: DataLoader,
    device: torch.device,
    use_amp: bool,
) -> float:
    model.eval()
    total_loss = 0.0
    total_batches = 0
    for batch in val_loader:
        input_features = batch["input_features"].to(device, non_blocking=True)
        labels = batch["labels"].to(device, non_blocking=True)
        with torch.amp.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
            outputs = model(input_features=input_features, labels=labels)
            loss = outputs.loss
        total_loss += float(loss.item())
        total_batches += 1
    model.train()
    return total_loss / max(1, total_batches)


def save_loss_plot(
    train_steps: List[int],
    train_losses: List[float],
    val_steps: List[int],
    val_losses: List[float],
    out_path: Path,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(8.5, 4.8), dpi=150)
    if train_steps:
        plt.plot(train_steps, train_losses, label="Train Loss (smoothed)", color="#C9A45C", linewidth=2.0)
    if val_steps:
        plt.plot(
            val_steps,
            val_losses,
            label="Validation Loss",
            color="#4FD1C5",
            marker="o",
            linewidth=2.0,
        )
    plt.title("Whisper-Tiny LoRA Fine-Tuning on Luxor Hinglish Dataset", fontsize=12)
    plt.xlabel("Optimizer Step")
    plt.ylabel("Cross-Entropy Loss")
    plt.grid(True, linestyle="--", alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(out_path)
    plt.close()


def train(args: argparse.Namespace) -> None:
    seed_everything(args.seed)

    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    use_amp = device.type == "cuda"
    print(f"Device: {device} | fp16 AMP: {use_amp}")
    if device.type == "cuda":
        vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
        print(f"GPU: {torch.cuda.get_device_name(0)} ({vram_gb:.2f} GB VRAM)")

    processor = WhisperProcessor.from_pretrained(args.model_name, language="en", task="transcribe")
    base_model = WhisperForConditionalGeneration.from_pretrained(args.model_name)
    base_model.config.forced_decoder_ids = None
    base_model.config.suppress_tokens = []
    base_model.config.use_cache = False

    # Note: Do NOT call `model.half()` before PEFT + GradScaler; let torch.amp.autocast(float16)
    # keep master LoRA weights in fp32 so GradScaler unscaling never raises "Attempting to unscale FP16 gradients".
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_2_SEQ_LM,
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        target_modules=["q_proj", "v_proj"],
        bias="none",
    )
    model = get_peft_model(base_model, lora_config)
    model.print_trainable_parameters()
    model.to(device)

    augmenter = LuxorAudioAugmenter(prob=0.75) if not args.no_augment else None
    train_ds = LuxorWhisperDataset(args.data_dir / "train.csv", processor, augmenter=augmenter)
    val_ds = LuxorWhisperDataset(args.data_dir / "val.csv", processor, augmenter=None)
    print(f"Loaded {len(train_ds)} train clips, {len(val_ds)} val clips")

    collator = WhisperSeq2SeqCollator(pad_token_id=processor.tokenizer.pad_token_id)
    train_loader = DataLoader(
        train_ds,
        batch_size=args.batch_size,
        shuffle=True,
        collate_fn=collator,
        num_workers=0,
        pin_memory=(device.type == "cuda"),
    )
    val_loader = DataLoader(
        val_ds,
        batch_size=args.batch_size,
        shuffle=False,
        collate_fn=collator,
        num_workers=0,
        pin_memory=(device.type == "cuda"),
    )

    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=args.lr,
        weight_decay=0.01,
    )
    total_update_steps = max(1, math.ceil(len(train_loader) / args.grad_accum) * args.epochs)
    warmup_steps = max(1, int(0.1 * total_update_steps))

    def lr_lambda(step: int) -> float:
        if step < warmup_steps:
            return float(step + 1) / float(warmup_steps)
        progress = float(step - warmup_steps) / float(max(1, total_update_steps - warmup_steps))
        return max(0.05, 0.5 * (1.0 + math.cos(math.pi * progress)))

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lr_lambda)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    train_steps: List[int] = []
    train_losses: List[float] = []
    val_steps: List[int] = []
    val_losses: List[float] = []

    init_val_loss = evaluate_loss(model, val_loader, device, use_amp)
    val_steps.append(0)
    val_losses.append(init_val_loss)
    print(f"[Step 000] Initial Val Loss: {init_val_loss:.4f}")

    best_val_loss = init_val_loss
    global_step = 0
    running_loss = 0.0
    micro_count = 0
    t0 = time.perf_counter()

    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    model.train()
    optimizer.zero_grad(set_to_none=True)

    for epoch in range(1, args.epochs + 1):
        for batch_idx, batch in enumerate(train_loader, start=1):
            input_features = batch["input_features"].to(device, non_blocking=True)
            labels = batch["labels"].to(device, non_blocking=True)

            with torch.amp.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
                outputs = model(input_features=input_features, labels=labels)
                loss = outputs.loss / args.grad_accum

            scaler.scale(loss).backward()
            running_loss += float(outputs.loss.item())
            micro_count += 1

            is_boundary = (batch_idx % args.grad_accum == 0) or (batch_idx == len(train_loader))
            if not is_boundary:
                continue

            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad(set_to_none=True)
            scheduler.step()
            global_step += 1

            step_loss = running_loss / max(1, micro_count)
            running_loss = 0.0
            micro_count = 0

            train_steps.append(global_step)
            train_losses.append(step_loss)

            if global_step % args.log_every == 0 or global_step == total_update_steps:
                lr_now = scheduler.get_last_lr()[0]
                print(
                    f"[Epoch {epoch:02d}/{args.epochs:02d} | Step {global_step:03d}/{total_update_steps:03d}] "
                    f"train_loss={step_loss:.4f} lr={lr_now:.2e}"
                )

        val_loss = evaluate_loss(model, val_loader, device, use_amp)
        val_steps.append(global_step)
        val_losses.append(val_loss)
        print(f"  --> Epoch {epoch:02d} Val Loss: {val_loss:.4f} (best: {best_val_loss:.4f})")

        if val_loss <= best_val_loss:
            best_val_loss = val_loss
            model.save_pretrained(str(args.checkpoint_dir))
            processor.save_pretrained(str(args.checkpoint_dir))

    # Ensure final adapter is saved even if epoch 0 was lowest
    if not (args.checkpoint_dir / "adapter_config.json").exists():
        model.save_pretrained(str(args.checkpoint_dir))
        processor.save_pretrained(str(args.checkpoint_dir))

    elapsed = time.perf_counter() - t0
    loss_plot_path = args.output_dir / "loss_curve.png"
    save_loss_plot(train_steps, train_losses, val_steps, val_losses, loss_plot_path)

    metrics = {
        "model_name": args.model_name,
        "device": str(device),
        "fp16": use_amp,
        "lora_r": args.lora_r,
        "lora_alpha": args.lora_alpha,
        "target_modules": ["q_proj", "v_proj"],
        "batch_size": args.batch_size,
        "grad_accum": args.grad_accum,
        "epochs": args.epochs,
        "lr": args.lr,
        "train_clips": len(train_ds),
        "val_clips": len(val_ds),
        "best_val_loss": round(best_val_loss, 4),
        "elapsed_sec": round(elapsed, 2),
        "train_steps": train_steps,
        "train_losses": [round(x, 4) for x in train_losses],
        "val_steps": val_steps,
        "val_losses": [round(x, 4) for x in val_losses],
    }
    metrics_path = args.output_dir / "training_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    print("\n" + "=" * 72)
    print(f"Training complete in {elapsed:.1f}s | Best Val Loss: {best_val_loss:.4f}")
    print(f"LoRA checkpoint saved -> {args.checkpoint_dir}")
    print(f"Loss curve saved      -> {loss_plot_path}")
    print("=" * 72)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune whisper-tiny with LoRA on Luxor dataset")
    parser.add_argument("--model-name", type=str, default=MODEL_NAME)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--checkpoint-dir", type=Path, default=DEFAULT_CHECKPOINT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--grad-accum", type=int, default=2)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--lora-r", type=int, default=8)
    parser.add_argument("--lora-alpha", type=int, default=16)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--log-every", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-augment", action="store_true")
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()
    train(args)


if __name__ == "__main__":
    main()
