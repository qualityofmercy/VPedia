"""Automated acoustic & PPE barge-in benchmark tests (TS-VOICE-06)."""

from __future__ import annotations

from google.genai import types

from app.acoustic_metrics import (
    AcousticBenchmarkTracker,
    apply_highpass_120hz,
    generate_factory_noise_pcm16,
    rms_db,
)
from app.enterprise_db import EnterpriseDB
from app.gemini_live import GeminiLiveBridge
from app.knowledge_base import CrossLingualKnowledgeBase
from app.tools import ToolRouter


def test_ts_voice_06_factory_noise_highpass_attenuation_and_speech_preservation() -> None:
    # 1. Pure 82 dB CNC & 85 dB Press motor rumble (<120 Hz) should be attenuated significantly
    cnc_raw = generate_factory_noise_pcm16(duration_sec=0.5, profile="cnc_82db", include_speech_tone=False)
    cnc_filtered = apply_highpass_120hz(cnc_raw)
    cnc_attenuation_db = rms_db(cnc_raw) - rms_db(cnc_filtered)
    assert cnc_attenuation_db >= 2.5

    press_raw = generate_factory_noise_pcm16(duration_sec=0.5, profile="press_85db", include_speech_tone=False)
    press_filtered = apply_highpass_120hz(press_raw)
    press_attenuation_db = rms_db(press_raw) - rms_db(press_filtered)
    assert press_attenuation_db >= 2.5

    # 2. Speech-band energy (1.8 kHz) mixed with CNC noise should retain significantly more energy than noise alone
    speech_mixed = generate_factory_noise_pcm16(duration_sec=0.5, profile="cnc_82db", include_speech_tone=True)
    speech_filtered = apply_highpass_120hz(speech_mixed)
    assert rms_db(speech_filtered) > rms_db(cnc_filtered) + 1.5


def test_ts_voice_06_ftr_and_hinglish_tanglish_barge_in_tracker() -> None:
    tracker = AcousticBenchmarkTracker()

    # Clean 15s idle factory noise run -> 0 false triggers -> PASS
    tracker.start_idle_window(duration_sec=15.0)
    snap_end = tracker.end_idle_window()
    assert snap_end["idle_active"] is False
    assert snap_end["idle_completed_runs"] == 1
    assert snap_end["false_triggers"] == 0
    assert snap_end["ftr_pass"] is True

    # Hinglish & Tanglish barge-in pivots recorded with measured RTT
    tracker.mark_barge_in_probe("hinglish")
    s1 = tracker.record_barge_in(rtt_ms=34.5)
    assert s1["total_barge_ins"] == 1
    assert s1["hinglish_pivots"] == 1

    tracker.mark_barge_in_probe("tanglish")
    s2 = tracker.record_barge_in(rtt_ms=41.5)
    assert s2["total_barge_ins"] == 2
    assert s2["tanglish_pivots"] == 1
    assert s2["avg_interrupt_rtt_ms"] == 38.0

    # False trigger during active idle window fails FTR
    tracker.start_idle_window(duration_sec=15.0)
    s_fail = tracker.record_false_trigger("transcript_during_idle_noise")
    assert s_fail["false_triggers"] == 1
    assert s_fail["ftr_pass"] is False


def test_ts_voice_06_noisy_mode_gemini_vad_configuration(tmp_path) -> None:
    db = EnterpriseDB(db_path=tmp_path / "vad_test.db")
    kb = CrossLingualKnowledgeBase(db)
    bridge = GeminiLiveBridge(db, ToolRouter(db, kb))

    cfg_noisy = bridge._build_config(noisy_mode=True)
    aad = cfg_noisy.realtime_input_config.automatic_activity_detection
    assert aad.start_of_speech_sensitivity == types.StartSensitivity.START_SENSITIVITY_LOW
    assert aad.silence_duration_ms == 550
    assert cfg_noisy.realtime_input_config.activity_handling == types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS
