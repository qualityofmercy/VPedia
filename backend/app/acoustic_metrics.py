"""Acoustic resilience & barge-in benchmark tracker + 16kHz PCM16 factory-noise DSP verifier."""

from __future__ import annotations

import math
import struct
import time
from typing import Any


class AcousticBenchmarkTracker:
    """Tracks idle-noise False-Trigger Rate (FTR), barge-in RTT, and Hinglish/Tanglish pivots."""

    def __init__(self) -> None:
        self.idle_active: bool = False
        self.idle_started_at: float | None = None
        self.idle_target_sec: float = 15.0
        self.idle_completed_runs: int = 0
        self.false_triggers: int = 0
        self.false_trigger_reasons: list[str] = []
        self.total_barge_ins: int = 0
        self.interrupt_rtts_ms: list[float] = []
        self.hinglish_pivots: int = 0
        self.tanglish_pivots: int = 0
        self._last_probe_ts: float | None = None
        self._pending_probe_lang: str | None = None

    def start_idle_window(self, duration_sec: float = 15.0) -> dict[str, Any]:
        self.idle_active = True
        self.idle_started_at = time.perf_counter()
        self.idle_target_sec = max(1.0, float(duration_sec))
        self.false_triggers = 0
        self.false_trigger_reasons = []
        return self.snapshot()

    def end_idle_window(self) -> dict[str, Any]:
        if self.idle_active:
            self.idle_active = False
            self.idle_completed_runs += 1
        return self.snapshot()

    def record_false_trigger(self, reason: str) -> dict[str, Any]:
        if self.idle_active:
            self.false_triggers += 1
            self.false_trigger_reasons.append(reason)
        return self.snapshot()

    def mark_barge_in_probe(self, language: str | None = None) -> None:
        self._last_probe_ts = time.perf_counter()
        self._pending_probe_lang = (language or "").strip().lower() or None

    def record_barge_in(self, rtt_ms: float | None = None, language: str | None = None) -> dict[str, Any]:
        if self.idle_active:
            return self.record_false_trigger("unexpected_interrupt_during_idle_noise")
        self.total_barge_ins += 1
        measured_rtt = rtt_ms
        if measured_rtt is None and self._last_probe_ts is not None:
            measured_rtt = round((time.perf_counter() - self._last_probe_ts) * 1000, 1)
            self._last_probe_ts = None
        if measured_rtt is not None:
            self.interrupt_rtts_ms.append(round(float(measured_rtt), 1))

        lang = (language or self._pending_probe_lang or "").lower()
        self._pending_probe_lang = None
        if "hinglish" in lang or "hindi" in lang:
            self.hinglish_pivots += 1
        elif "tanglish" in lang or "tamil" in lang:
            self.tanglish_pivots += 1
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        avg_rtt = (
            round(sum(self.interrupt_rtts_ms) / len(self.interrupt_rtts_ms), 1)
            if self.interrupt_rtts_ms
            else None
        )
        ftr_pass = self.false_triggers == 0
        return {
            "idle_active": self.idle_active,
            "idle_target_sec": self.idle_target_sec,
            "idle_completed_runs": self.idle_completed_runs,
            "false_triggers": self.false_triggers,
            "ftr_pass": ftr_pass,
            "total_barge_ins": self.total_barge_ins,
            "avg_interrupt_rtt_ms": avg_rtt,
            "hinglish_pivots": self.hinglish_pivots,
            "tanglish_pivots": self.tanglish_pivots,
        }


def generate_factory_noise_pcm16(
    duration_sec: float = 1.0,
    sample_rate: int = 16000,
    profile: str = "cnc_82db",
    include_speech_tone: bool = False,
) -> bytes:
    """Synthesize deterministic 16kHz PCM16 plant-floor noise (motor rumble + optional speech-band tone)."""
    n_samples = int(duration_sec * sample_rate)
    samples: list[int] = []
    for i in range(n_samples):
        t = i / sample_rate
        # Strong low-frequency motor/compressor rumble (<120 Hz)
        rumble = 0.42 * math.sin(2.0 * math.pi * 60.0 * t) + 0.30 * math.sin(2.0 * math.pi * 95.0 * t)
        if profile == "press_85db":
            # Periodic hydraulic stamping thump every 0.5s
            thump = 0.25 * math.exp(-((t % 0.5) * 28.0)) * math.sin(2.0 * math.pi * 80.0 * t)
            val = rumble + thump
        else:
            val = rumble
        if include_speech_tone:
            # Representative 1.8 kHz speech formant energy
            val += 0.28 * math.sin(2.0 * math.pi * 1800.0 * t)
        clamped = max(-0.99, min(0.99, val))
        samples.append(int(clamped * 32767))
    return struct.pack(f"<{len(samples)}h", *samples)


def apply_highpass_120hz(pcm_bytes: bytes, sample_rate: int = 16000, cutoff_hz: float = 120.0) -> bytes:
    """First-order high-pass filter matching the browser 120Hz plant motor-rumble DSP stage."""
    n = len(pcm_bytes) // 2
    if n == 0:
        return b""
    samples = struct.unpack(f"<{n}h", pcm_bytes)
    rc = 1.0 / (2.0 * math.pi * cutoff_hz)
    dt = 1.0 / sample_rate
    alpha = rc / (rc + dt)
    out: list[int] = []
    prev_y = 0.0
    prev_x = float(samples[0])
    out.append(0)
    for i in range(1, n):
        x = float(samples[i])
        y = alpha * (prev_y + x - prev_x)
        prev_y = y
        prev_x = x
        out.append(max(-32768, min(32767, int(round(y)))))
    return struct.pack(f"<{len(out)}h", *out)


def rms_db(pcm_bytes: bytes) -> float:
    """Compute RMS level in dBFS for 16-bit PCM audio."""
    n = len(pcm_bytes) // 2
    if n == 0:
        return -120.0
    samples = struct.unpack(f"<{n}h", pcm_bytes)
    mean_sq = sum((s / 32768.0) ** 2 for s in samples) / n
    if mean_sq <= 1e-12:
        return -120.0
    return round(10.0 * math.log10(mean_sq), 2)
