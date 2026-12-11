"""
CLI dataset recorder & catalog prompt generator for Luxor Hinglish / Indian-English ASR.

Features:
1. Can extract real product names, categories, materials, colors, and prices directly from
   `web/src/data/catalog.json` to regenerate or refresh `voice_research/prompts.json` (50 queries).
2. Interactive terminal CLI using `sounddevice` + `soundfile` to record 16kHz mono WAV clips,
   supports re-recording / skipping / resuming partial sessions, writes `metadata.csv`,
   and builds an intent-stratified 80/20 `train.csv` / `val.csv` split.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
VOICE_DIR = Path(__file__).resolve().parent
CATALOG_PATH = REPO_ROOT / "web" / "src" / "data" / "catalog.json"
DEFAULT_PROMPTS_PATH = VOICE_DIR / "prompts.json"
DEFAULT_DATA_DIR = VOICE_DIR / "dataset"
SAMPLE_RATE = 16000


def generate_prompts_from_catalog(
    catalog_path: Path = CATALOG_PATH,
    out_path: Path = DEFAULT_PROMPTS_PATH,
) -> List[Dict[str, Any]]:
    """
    Generate 50 realistic Hinglish + Indian-English shopping queries grounded in Luxor's
    real catalog (`web/src/data/catalog.json`).
    """
    if not catalog_path.exists():
        raise FileNotFoundError(f"Catalog not found at {catalog_path}")

    catalog: List[Dict[str, Any]] = json.loads(catalog_path.read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in catalog}

    def p(sku: str) -> Dict[str, Any]:
        return by_id[sku]

    # Ground every template directly in real SKU names, colors, materials, categories, and prices
    templates: List[tuple[str, List[str], str]] = [
        # --- Search (16) ---
        ("search", ["LXR-HB-001"], f"Yaar {p('LXR-HB-001')['color'].lower()} {p('LXR-HB-001')['name']} calfskin leather handbag dikhao everyday luxury ke liye"),
        ("search", ["LXR-HB-002"], f"{p('LXR-HB-002')['color']} color mein {p('LXR-HB-002')['name']} monogram canvas wala available hai kya"),
        ("search", ["LXR-HB-003"], f"Show me the {p('LXR-HB-003')['color'].lower()} {p('LXR-HB-003')['name']} in epi leather for casual luxury"),
        ("search", ["LXR-HB-004"], f"Evening wear ke liye {p('LXR-HB-004')['color'].lower()} {p('LXR-HB-004')['name']} lambskin mein dikhana"),
        ("search", ["LXR-HB-005"], f"Check if the {p('LXR-HB-005')['color'].lower()} {p('LXR-HB-005')['name']} is back in stock"),
        ("search", ["LXR-SH-001"], f"Men ke liye {p('LXR-SH-001')['color'].lower()} {p('LXR-SH-001')['name']} size {p('LXR-SH-001')['size']} dikhao please"),
        ("search", ["LXR-SH-003"], f"Women ke liye {p('LXR-SH-003')['color'].lower()} Etoile Pump 90 evening wear shoes search karo"),
        ("search", ["LXR-SH-004"], f"Office business look ke liye {p('LXR-SH-004')['color'].lower()} {p('LXR-SH-004')['name']} shoes dikhana"),
        ("search", ["LXR-JK-001"], f"{p('LXR-JK-001')['color']} {p('LXR-JK-001')['name']} jacket men medium size mein hai kya"),
        ("search", ["LXR-JK-006"], f"Women ke liye {p('LXR-JK-006')['color'].lower()} {p('LXR-JK-006')['name']} business occasion ke liye chahiye"),
        ("search", ["LXR-JK-008"], f"Show me the {p('LXR-JK-008')['color'].lower()} {p('LXR-JK-008')['name']} jacket for evening wear"),
        ("search", ["LXR-DR-001"], f"{p('LXR-DR-001')['color']} {p('LXR-DR-001')['name']} women evening party ke liye dikhao"),
        ("search", ["LXR-DR-002"], f"Festive wear ke liye {p('LXR-DR-002')['color'].lower()} {p('LXR-DR-002')['name']} silk mein chahiye"),
        ("search", ["LXR-TR-001"], f"Travel ke liye {p('LXR-TR-001')['color'].lower()} {p('LXR-TR-001')['name']} monogram canvas bag dikhao"),
        ("search", ["LXR-JW-002"], f"{p('LXR-JW-002')['color']} Lumiere Pendant Necklace women evening wear ke liye search karo"),
        ("search", ["LXR-WT-001"], f"Men ke liye {p('LXR-WT-001')['color'].lower()} {p('LXR-WT-001')['name']} watch details dikhao"),
        # --- Price Filters (12) ---
        ("price_filter", ["LXR-HB-006"], f"One thousand dollars ke neeche {p('LXR-HB-006')['color'].lower()} {p('LXR-HB-006')['name']} handbag dikhao"),
        ("price_filter", ["LXR-SH-005"], f"Under 700 dollars women ke liye {p('LXR-SH-005')['color'].lower()} {p('LXR-SH-005')['name']} available hai kya"),
        ("price_filter", ["LXR-JK-002"], f"{p('LXR-JK-002')['color']} {p('LXR-JK-002')['name']} chahiye evening wear ke liye under 4500 dollars"),
        ("price_filter", ["LXR-JK-004"], f"Twelve hundred dollars budget mein {p('LXR-JK-004')['color'].lower()} {p('LXR-JK-004')['name']} jacket dikhao"),
        ("price_filter", ["LXR-JK-007"], f"{p('LXR-JK-007')['color']} {p('LXR-JK-007')['name']} wool mein 1300 dollars ke andar milega kya"),
        ("price_filter", ["LXR-TP-001", "LXR-TP-004"], f"Men ke liye shirts dikhao under 1000 dollars like {p('LXR-TP-001')['name']} ya {p('LXR-TP-004')['name']}"),
        ("price_filter", ["LXR-TP-002", "LXR-TP-005"], f"Five hundred dollars ke neeche cotton t-shirts dikhao {p('LXR-TP-002')['name']} ya {p('LXR-TP-005')['name']}"),
        ("price_filter", ["LXR-PT-001", "LXR-PT-002"], f"Nine hundred dollars ke andar {p('LXR-PT-001')['name']} ya {p('LXR-PT-002')['name']} dikhana"),
        ("price_filter", ["LXR-SL-001", "LXR-SL-002"], f"Six hundred dollars budget mein {p('LXR-SL-001')['name']} ya {p('LXR-SL-002')['name']} batao"),
        ("price_filter", ["LXR-SG-001", "LXR-SG-002"], f"Under 550 dollars sunglasses dikhao {p('LXR-SG-001')['name']} aur {p('LXR-SG-002')['name']}"),
        ("price_filter", ["LXR-BT-001", "LXR-BT-002"], f"Eight hundred dollars ke neeche Signature Reversible Belt ya {p('LXR-BT-002')['name']} search karo"),
        ("price_filter", ["LXR-FR-001", "LXR-AC-001"], f"Under 450 dollars gifting ke liye Nuit Doree Travel Spray ya {p('LXR-AC-001')['name']} dikhao"),
        # --- Autonomous Price Watches (8) ---
        ("price_watch", ["LXR-SH-002"], f"{p('LXR-SH-002')['color']} {p('LXR-SH-002')['name']} 550 dollars ke neeche aaye toh auto buy kar dena"),
        ("price_watch", ["LXR-SH-001"], f"{p('LXR-SH-001')['color']} {p('LXR-SH-001')['name']} pe price watch lagao buy if it drops below 650"),
        ("price_watch", ["LXR-HB-003"], f"{p('LXR-HB-003')['name']} abhi {p('LXR-HB-003')['salePrice']} pe sale mein hai agar 1100 tak gire toh order kar dena"),
        ("price_watch", ["LXR-JK-003"], f"{p('LXR-JK-003')['color']} {p('LXR-JK-003')['name']} 1800 dollars ke neeche drop ho toh buy watch set karo"),
        ("price_watch", ["LXR-JK-005"], f"{p('LXR-JK-005')['color']} {p('LXR-JK-005')['name']} ka price 2300 ke neeche aaye toh mujhe buy karwana"),
        ("price_watch", ["LXR-DR-003"], f"{p('LXR-DR-003')['color']} {p('LXR-DR-003')['name']} 1500 dollars pe aaye toh concierge auto purchase kar le"),
        ("price_watch", ["LXR-TR-002"], f"{p('LXR-TR-002')['color']} {p('LXR-TR-002')['name']} pe alert lagao target price 3800 dollars"),
        ("price_watch", ["LXR-JW-001"], f"{p('LXR-JW-001')['color']} {p('LXR-JW-001')['name']} festive ke liye 950 ke neeche gire toh kharid lena"),
        # --- Add to Cart (8) ---
        ("add_to_cart", ["LXR-HB-001"], f"{p('LXR-HB-001')['name']} {p('LXR-HB-001')['color'].lower()} handbag ko mere bag mein add kar do"),
        ("add_to_cart", ["LXR-TP-003"], "Noir Pique Polo black large size cart mein daal do please"),
        ("add_to_cart", ["LXR-SL-002"], f"{p('LXR-SL-002')['name']} {p('LXR-SL-002')['price']} dollars wala bag mein add karo"),
        ("add_to_cart", ["LXR-SL-003"], f"{p('LXR-SL-003')['color']} {p('LXR-SL-003')['name']} ko shopping cart mein add kar dena"),
        ("add_to_cart", ["LXR-PT-003"], f"{p('LXR-PT-003')['color']} {p('LXR-PT-003')['name']} medium size mere bag mein add karo"),
        ("add_to_cart", ["LXR-JW-003", "LXR-JW-004"], f"{p('LXR-JW-003')['name']} aur {p('LXR-JW-004')['name']} dono ko cart mein add kar do"),
        ("add_to_cart", ["LXR-WT-002"], f"{p('LXR-WT-002')['name']} {p('LXR-WT-002')['color'].lower()} watch strap ko mere bag mein daal do"),
        ("add_to_cart", ["LXR-FR-001"], f"Nuit Doree Travel Spray {p('LXR-FR-001')['price']} dollars wala abhi cart mein add karo"),
        # --- Checkout & Agentic Settlement (6) ---
        ("checkout", ["LXR-SH-002"], "Mera bag checkout kar do Bloxchain routine settlement se under 1000 dollars"),
        ("checkout", ["LXR-JK-002"], f"{p('LXR-JK-002')['name']} ke liye review before settle request bhej do treasury pe"),
        ("checkout", ["LXR-SG-001", "LXR-SL-001"], f"{p('LXR-SG-001')['name']} aur {p('LXR-SL-001')['name']} ka cart mandate sign karke checkout karo"),
        ("checkout", ["LXR-HB-006"], f"{p('LXR-HB-006')['name']} ko Hedera USDC payment preference ke saath checkout kar do"),
        ("checkout", ["LXR-TP-002", "LXR-BT-001"], f"{p('LXR-TP-002')['name']} aur Signature Reversible Belt ka live price quote aur total batao"),
        ("checkout", ["LXR-WT-001"], f"Merchant luxorfashion dot eth verify karke {p('LXR-WT-001')['name']} ka order quote banao"),
    ]

    prompts: List[Dict[str, Any]] = []
    for idx, (intent, sku_ids, text) in enumerate(templates, start=1):
        prompts.append(
            {
                "id": f"utt_{idx:03d}",
                "intent": intent,
                "sku_ids": sku_ids,
                "text": text,
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(prompts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return prompts


def _record_until_enter(sample_rate: int = SAMPLE_RATE, device: int | str | None = None) -> np.ndarray:
    """Record 16kHz mono float32 audio until the user presses Enter."""
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError(
            "sounddevice is not installed. Run `pip install sounddevice soundfile` in your venv."
        ) from exc

    chunks: List[np.ndarray] = []

    def callback(indata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
        if status:
            print(f"  [audio warning] {status}", file=sys.stderr)
        chunks.append(indata[:, 0].copy())

    with sd.InputStream(
        samplerate=sample_rate,
        channels=1,
        dtype="float32",
        device=device,
        callback=callback,
    ):
        input("  >>> RECORDING... Speak clearly now, then press [Enter] to stop: ")

    if not chunks:
        return np.zeros(0, dtype=np.float32)

    audio = np.concatenate(chunks, axis=0)
    # Peak-normalize gently if quiet, avoiding clipping
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if 0.01 < peak < 0.7:
        audio = audio * (0.85 / peak)
    return np.clip(audio, -1.0, 1.0).astype(np.float32)


def write_splits(
    data_dir: Path,
    rows: List[Dict[str, str]],
    val_ratio: float = 0.2,
    seed: int = 42,
) -> tuple[int, int]:
    """Write `metadata.csv`, plus an intent-stratified 80/20 `train.csv` and `val.csv`."""
    data_dir.mkdir(parents=True, exist_ok=True)
    fieldnames = ["id", "intent", "audio_path", "text", "duration_sec"]

    meta_path = data_dir / "metadata.csv"
    with meta_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    rng = random.Random(seed)
    by_intent: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_intent[row.get("intent", "unknown")].append(row)

    train_rows: List[Dict[str, str]] = []
    val_rows: List[Dict[str, str]] = []

    for intent, group in sorted(by_intent.items()):
        shuffled = list(group)
        rng.shuffle(shuffled)
        if len(shuffled) <= 1:
            train_rows.extend(shuffled)
            continue
        n_val = max(1, int(round(len(shuffled) * val_ratio)))
        val_rows.extend(shuffled[:n_val])
        train_rows.extend(shuffled[n_val:])

    rng.shuffle(train_rows)
    rng.shuffle(val_rows)

    for split_name, split_rows in (("train.csv", train_rows), ("val.csv", val_rows)):
        split_path = data_dir / split_name
        with split_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(split_rows)

    return len(train_rows), len(val_rows)


def load_existing_metadata(data_dir: Path) -> Dict[str, Dict[str, str]]:
    meta_path = data_dir / "metadata.csv"
    if not meta_path.exists():
        return {}
    existing: Dict[str, Dict[str, str]] = {}
    with meta_path.open("r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            wav_full = REPO_ROOT / row["audio_path"]
            if wav_full.exists():
                existing[row["id"]] = row
    return existing


def run_cli(
    prompts_path: Path = DEFAULT_PROMPTS_PATH,
    data_dir: Path = DEFAULT_DATA_DIR,
    device: int | str | None = None,
    val_ratio: float = 0.2,
    seed: int = 42,
) -> None:
    try:
        import soundfile as sf
    except ImportError as exc:
        raise RuntimeError("soundfile is not installed. Run `pip install soundfile` in your venv.") from exc

    if not prompts_path.exists():
        print(f"Generating 50 prompts from {CATALOG_PATH} -> {prompts_path}")
        generate_prompts_from_catalog(CATALOG_PATH, prompts_path)

    prompts: List[Dict[str, Any]] = json.loads(prompts_path.read_text(encoding="utf-8"))
    wav_dir = data_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)

    recorded = load_existing_metadata(data_dir)
    print("=" * 72)
    print("Luxor Hinglish / Indian-English Voice Dataset Recorder (16kHz Mono WAV)")
    print(f"Total prompts: {len(prompts)} | Already recorded: {len(recorded)}")
    print("Controls at prompt: [Enter] record | [s] skip | [q] save & quit")
    print("=" * 72)

    for idx, item in enumerate(prompts, start=1):
        utt_id = item["id"]
        intent = item["intent"]
        text = item["text"]
        wav_path = wav_dir / f"{utt_id}.wav"

        if utt_id in recorded:
            print(f"[{idx:02d}/{len(prompts)}] {utt_id} already exists — skipping (delete wav to re-record).")
            continue

        while True:
            print(f"\n[{idx:02d}/{len(prompts)}] ({intent}) {utt_id}")
            print(f"  READ ALOUD: \"{text}\"")
            cmd = input("  Press [Enter] when ready to record (or 's' to skip, 'q' to quit): ").strip().lower()
            if cmd == "q":
                rows = [recorded[p["id"]] for p in prompts if p["id"] in recorded]
                n_tr, n_va = write_splits(data_dir, rows, val_ratio=val_ratio, seed=seed)
                print(f"\nSaved {len(rows)} clips ({n_tr} train / {n_va} val) to {data_dir}")
                return
            if cmd == "s":
                print(f"  Skipped {utt_id}.")
                break

            audio = _record_until_enter(sample_rate=SAMPLE_RATE, device=device)
            duration = round(float(audio.size) / SAMPLE_RATE, 2)
            if duration < 0.4:
                print(f"  Clip too short ({duration}s). Let's retry.")
                continue

            sf.write(str(wav_path), audio, SAMPLE_RATE, subtype="PCM_16")
            rel_path = wav_path.relative_to(REPO_ROOT).as_posix()
            print(f"  Captured {duration:.2f}s -> {rel_path}")

            action = input("  Keep this take? [Enter = yes / r = re-record / q = save & quit]: ").strip().lower()
            if action == "r":
                continue

            recorded[utt_id] = {
                "id": utt_id,
                "intent": intent,
                "audio_path": rel_path,
                "text": text,
                "duration_sec": f"{duration:.2f}",
            }
            # Persist incrementally so progress is never lost
            rows = [recorded[p["id"]] for p in prompts if p["id"] in recorded]
            write_splits(data_dir, rows, val_ratio=val_ratio, seed=seed)

            if action == "q":
                n_tr, n_va = write_splits(data_dir, rows, val_ratio=val_ratio, seed=seed)
                print(f"\nSaved {len(rows)} clips ({n_tr} train / {n_va} val) to {data_dir}")
                return
            break

    rows = [recorded[p["id"]] for p in prompts if p["id"] in recorded]
    n_tr, n_va = write_splits(data_dir, rows, val_ratio=val_ratio, seed=seed)
    print("\n" + "=" * 72)
    print(f"Recording complete! Total clips: {len(rows)} | Train: {n_tr} | Val: {n_va}")
    print(f"Metadata written to: {data_dir / 'metadata.csv'}")
    print("=" * 72)


def main() -> None:
    parser = argparse.ArgumentParser(description="Luxor Hinglish Voice Dataset Generator & Recorder")
    parser.add_argument(
        "--generate-only",
        action="store_true",
        help="Regenerate voice_research/prompts.json from web/src/data/catalog.json without recording.",
    )
    parser.add_argument(
        "--resplit-only",
        action="store_true",
        help="Recompute train.csv and val.csv from existing voice_research/dataset/metadata.csv.",
    )
    parser.add_argument("--prompts", type=Path, default=DEFAULT_PROMPTS_PATH)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--device", type=str, default=None, help="Optional sounddevice input device index or name.")
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    device: int | str | None = args.device
    if isinstance(device, str) and device.isdigit():
        device = int(device)

    if args.generate_only:
        prompts = generate_prompts_from_catalog(CATALOG_PATH, args.prompts)
        print(f"Generated {len(prompts)} catalog-grounded prompts -> {args.prompts}")
        return

    if args.resplit_only:
        existing = load_existing_metadata(args.data_dir)
        rows = list(existing.values())
        n_tr, n_va = write_splits(args.data_dir, rows, val_ratio=args.val_ratio, seed=args.seed)
        print(f"Resplit {len(rows)} clips -> {n_tr} train / {n_va} val in {args.data_dir}")
        return

    run_cli(
        prompts_path=args.prompts,
        data_dir=args.data_dir,
        device=device,
        val_ratio=args.val_ratio,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
