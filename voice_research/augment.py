"""
Lightweight PyTorch audio augmentation utilities for low-resource ASR fine-tuning.

Designed to run purely on PyTorch tensors (no external SoX/FFmpeg runtime required),
keeping CPU overhead minimal on Windows laptops while helping Whisper LoRA generalize
from a 50-utterance Hinglish / Indian-English dataset.
"""

from __future__ import annotations

import math
import random
from typing import Tuple

import torch
import torch.nn.functional as F


def add_light_noise(
    waveform: torch.Tensor,
    snr_db_range: Tuple[float, float] = (18.0, 32.0),
) -> torch.Tensor:
    """Mix light Gaussian room noise into a 1D float32 waveform at a random SNR (dB)."""
    if waveform.numel() == 0:
        return waveform
    rms_signal = torch.sqrt(torch.mean(waveform ** 2) + 1e-9)
    snr_db = random.uniform(*snr_db_range)
    rms_noise = rms_signal / (10.0 ** (snr_db / 20.0))
    noise = torch.randn_like(waveform) * rms_noise
    return torch.clamp(waveform + noise, -1.0, 1.0)


def speed_perturb(
    waveform: torch.Tensor,
    rate_range: Tuple[float, float] = (0.93, 1.07),
) -> torch.Tensor:
    """
    Apply slight speed perturbation via linear resampling.
    rate > 1.0 speeds up (shorter tensor); rate < 1.0 slows down (longer tensor).
    """
    if waveform.numel() < 160:
        return waveform
    rate = random.uniform(*rate_range)
    if abs(rate - 1.0) < 0.005:
        return waveform
    new_len = max(160, int(round(waveform.numel() / rate)))
    x = waveform.view(1, 1, -1)
    perturbed = F.interpolate(x, size=new_len, mode="linear", align_corners=False)
    return perturbed.view(-1)


def random_gain(
    waveform: torch.Tensor,
    db_range: Tuple[float, float] = (-3.0, 3.0),
) -> torch.Tensor:
    """Apply subtle volume jitter (+/- dB) to simulate mic distance variation."""
    gain_db = random.uniform(*db_range)
    scale = math.pow(10.0, gain_db / 20.0)
    return torch.clamp(waveform * scale, -1.0, 1.0)


class LuxorAudioAugmenter:
    """Composable lightweight PyTorch waveform augmenter for Whisper LoRA training."""

    def __init__(
        self,
        prob: float = 0.75,
        noise_prob: float = 0.65,
        speed_prob: float = 0.60,
        gain_prob: float = 0.50,
        snr_db_range: Tuple[float, float] = (18.0, 32.0),
        speed_range: Tuple[float, float] = (0.93, 1.07),
        gain_db_range: Tuple[float, float] = (-3.0, 3.0),
    ) -> None:
        self.prob = prob
        self.noise_prob = noise_prob
        self.speed_prob = speed_prob
        self.gain_prob = gain_prob
        self.snr_db_range = snr_db_range
        self.speed_range = speed_range
        self.gain_db_range = gain_db_range

    def __call__(self, waveform: torch.Tensor) -> torch.Tensor:
        if random.random() > self.prob:
            return waveform
        out = waveform.clone()
        if random.random() < self.speed_prob:
            out = speed_perturb(out, self.speed_range)
        if random.random() < self.noise_prob:
            out = add_light_noise(out, self.snr_db_range)
        if random.random() < self.gain_prob:
            out = random_gain(out, self.gain_db_range)
        return out
