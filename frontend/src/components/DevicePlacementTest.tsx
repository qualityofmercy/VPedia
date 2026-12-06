import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Mic, MicOff, Radio, RotateCcw, ShieldAlert, Volume2, Waves } from "lucide-react";

interface Props {
  noisyMicFilter: boolean;
  onToggleFilter: () => void;
  connected: boolean;
  idleCountdownSec: number;
  onRunIdleFtrTest: () => void;
}

type TestPhase = "idle" | "measuring_noise" | "measuring_voice" | "done";

interface PlacementResult {
  noiseDb: number;
  voicePeakDb: number;
  snrDb: number;
  rumbleRatioPct: number;
  speechClarityPct: number;
  verdict: "EXCELLENT" | "ACCEPTABLE" | "POOR";
  recommendation: string;
}

export function DevicePlacementTest({
  noisyMicFilter,
  onToggleFilter,
  connected,
  idleCountdownSec,
  onRunIdleFtrTest,
}: Props) {
  const [phase, setPhase] = useState<TestPhase>("idle");
  const [countdown, setCountdown] = useState(0);
  const [liveDb, setLiveDb] = useState(-60);
  const [liveSpeechPct, setLiveSpeechPct] = useState(0);
  const [liveRumblePct, setLiveRumblePct] = useState(0);
  const [noiseFloorDb, setNoiseFloorDb] = useState<number | null>(null);
  const [result, setResult] = useState<PlacementResult | null>(null);
  const [micError, setMicError] = useState<string | null>(null);
  const [distanceNote, setDistanceNote] = useState("1.5m from machine (mounted on stand)");

  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const rafRef = useRef<number | null>(null);
  const samplesRef = useRef<{ db: number; speech: number; rumble: number }[]>([]);

  const stopMeter = () => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (ctxRef.current && ctxRef.current.state !== "closed") {
      void ctxRef.current.close();
    }
    ctxRef.current = null;
    analyserRef.current = null;
  };

  useEffect(() => {
    return () => stopMeter();
  }, []);

  const startLiveAnalyser = async () => {
    setMicError(null);
    stopMeter();
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: noisyMicFilter,
        autoGainControl: false, // Disable AGC during placement calibration so real SNR is measured honestly
      },
    });
    streamRef.current = stream;
    const ctx = new AudioContext();
    ctxRef.current = ctx;

    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    analyser.smoothingTimeConstant = 0.7;
    analyserRef.current = analyser;

    if (noisyMicFilter) {
      const hp = ctx.createBiquadFilter();
      hp.type = "highpass";
      hp.frequency.value = 120;
      const boost = ctx.createBiquadFilter();
      boost.type = "peaking";
      boost.frequency.value = 2200;
      boost.Q.value = 1.1;
      boost.gain.value = 4.0;
      source.connect(hp);
      hp.connect(boost);
      boost.connect(analyser);
    } else {
      source.connect(analyser);
    }

    const timeData = new Float32Array(analyser.fftSize);
    const freqData = new Uint8Array(analyser.frequencyBinCount);
    const binHz = ctx.sampleRate / analyser.fftSize;

    const tick = () => {
      if (!analyserRef.current) return;
      analyserRef.current.getFloatTimeDomainData(timeData);
      analyserRef.current.getByteFrequencyData(freqData);

      let sumSq = 0;
      for (let i = 0; i < timeData.length; i++) sumSq += timeData[i] * timeData[i];
      const rms = Math.sqrt(sumSq / timeData.length);
      const db = Math.max(-65, Math.min(0, Math.round(20 * Math.log10(Math.max(rms, 0.0005)))));

      let rumbleSum = 0;
      let speechSum = 0;
      let totalSum = 0;
      for (let i = 1; i < freqData.length; i++) {
        const hz = i * binHz;
        const val = freqData[i];
        totalSum += val;
        if (hz <= 140) rumbleSum += val;
        if (hz >= 300 && hz <= 3400) speechSum += val;
      }

      const rumblePct = totalSum > 10 ? Math.round((rumbleSum / totalSum) * 100) : 0;
      const speechPct = totalSum > 10 ? Math.round((speechSum / totalSum) * 100) : 0;

      setLiveDb(db);
      setLiveRumblePct(rumblePct);
      setLiveSpeechPct(speechPct);
      samplesRef.current.push({ db, speech: speechPct, rumble: rumblePct });

      rafRef.current = requestAnimationFrame(tick);
    };
    tick();
  };

  const runWindow = async (targetPhase: "measuring_noise" | "measuring_voice", onComplete: () => void) => {
    try {
      samplesRef.current = [];
      await startLiveAnalyser();
      setPhase(targetPhase);
      setCountdown(5);
      const timer = window.setInterval(() => {
        setCountdown((c) => {
          if (c <= 1) {
            window.clearInterval(timer);
            stopMeter();
            onComplete();
            return 0;
          }
          return c - 1;
        });
      }, 1000);
    } catch (err) {
      setMicError(`Microphone permission needed: ${err instanceof Error ? err.message : String(err)}`);
      setPhase("idle");
    }
  };

  const handleMeasureNoise = () => {
    setResult(null);
    void runWindow("measuring_noise", () => {
      const arr = samplesRef.current;
      const avgDb = arr.length > 0 ? Math.round(arr.reduce((s, x) => s + x.db, 0) / arr.length) : -48;
      setNoiseFloorDb(avgDb);
      setPhase("idle");
    });
  };

  const handleMeasureVoice = () => {
    void runWindow("measuring_voice", () => {
      const arr = samplesRef.current;
      const sortedDb = [...arr].map((x) => x.db).sort((a, b) => b - a);
      const topSlice = sortedDb.slice(0, Math.max(1, Math.floor(sortedDb.length * 0.2)));
      const voicePeakDb =
        topSlice.length > 0 ? Math.round(topSlice.reduce((s, v) => s + v, 0) / topSlice.length) : -28;
      const avgSpeech =
        arr.length > 0 ? Math.round(arr.reduce((s, x) => s + x.speech, 0) / arr.length) : 55;
      const avgRumble =
        arr.length > 0 ? Math.round(arr.reduce((s, x) => s + x.rumble, 0) / arr.length) : 12;

      const baseNoise = noiseFloorDb ?? -45;
      const snrDb = Math.max(0, voicePeakDb - baseNoise);

      let verdict: PlacementResult["verdict"] = "POOR";
      let recommendation =
        "Machine noise is overpowering your voice at this distance. Move the phone 0.5–1m closer, shield it from direct air exhaust, or use a Bluetooth PPE neckband.";
      if (snrDb >= 12) {
        verdict = "EXCELLENT";
        recommendation =
          "Great placement! Your voice cleanly cuts through machine noise from this standing position — hands-free voice & barge-in will work reliably.";
      } else if (snrDb >= 6) {
        verdict = "ACCEPTABLE";
        recommendation =
          "Usable with PPE DSP + VAD ON. Angle the phone microphone toward your standing spot and avoid pointing it directly at compressor/spindle exhaust.";
      }

      setResult({
        noiseDb: baseNoise,
        voicePeakDb,
        snrDb,
        rumbleRatioPct: avgRumble,
        speechClarityPct: avgSpeech,
        verdict,
        recommendation,
      });
      setPhase("done");
    });
  };

  const meterPct = Math.max(0, Math.min(100, Math.round(((liveDb + 65) / 65) * 100)));
  const noiseLevelLabel =
    liveDb <= -42 ? "Quiet" : liveDb <= -24 ? "Moderate Noise" : "Loud Machine Noise";
  const verdictHeadline =
    result?.verdict === "EXCELLENT"
      ? "GOOD SPOT — Ready to Talk"
      : result?.verdict === "ACCEPTABLE"
      ? "OKAY — Angle Phone Toward You"
      : "TOO NOISY — Move Phone Closer";

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Waves size={18} color="#38bdf8" />
          Check Phone Spot &amp; Mic
        </h2>
        <span className={`pill ${noisyMicFilter ? "ok" : "warn"}`}>
          Noise Filter: {noisyMicFilter ? "ON" : "OFF"}
        </span>
      </div>

      <p className="small-muted" style={{ margin: 0, lineHeight: 1.5 }}>
        Mount or place your phone where you want it, stand at your work spot, and run this quick 2-step check to make
        sure FloorOps can hear you clearly over machine sound.
      </p>

      {micError && (
        <div className="row-card" style={{ borderColor: "rgba(244,63,94,0.55)", color: "#fda4af" }}>
          <ShieldAlert size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
          {micError}
        </div>
      )}

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <input
          type="text"
          className="mobile-input"
          value={distanceNote}
          onChange={(e) => setDistanceNote(e.target.value)}
          placeholder="Where is the phone? (e.g., 1.5m on stand)"
          style={{ flex: 1, minWidth: 200 }}
        />
        <button
          className="btn mobile-touch-btn"
          onClick={onToggleFilter}
          disabled={phase !== "idle" && phase !== "done"}
        >
          <Volume2 size={16} /> {noisyMicFilter ? "Noise Filter: ON" : "Noise Filter: OFF"}
        </button>
      </div>

      {/* Live Sound Level Bar */}
      <div className="row-card" style={{ background: "#09111f" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
          <span className="small-muted">
            {phase === "measuring_noise"
              ? `Listening to machine sound... stay silent (${countdown}s)`
              : phase === "measuring_voice"
              ? `Speak from your work spot now! (${countdown}s)`
              : "Live Mic Level"}
          </span>
          <span style={{ fontSize: "0.82rem", fontWeight: 700, color: "#38bdf8" }}>
            {noiseLevelLabel}
          </span>
        </div>
        <div className="meter-bar" style={{ height: 10 }}>
          <div className="meter-fill" style={{ width: `${meterPct}%` }} />
        </div>
      </div>

      {/* Two-Step Glove-Friendly Controls */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
        <button
          className={`btn mobile-big-btn ${noiseFloorDb !== null ? "btn-emerald" : "btn-primary"}`}
          disabled={phase === "measuring_noise" || phase === "measuring_voice"}
          onClick={handleMeasureNoise}
        >
          <MicOff size={18} />
          <div style={{ textAlign: "left" }}>
            <div>1. Measure Machine Noise (5s)</div>
            <div className="small-muted" style={{ color: "inherit", opacity: 0.85 }}>
              {noiseFloorDb !== null ? "Machine noise recorded ✓" : "Stay silent beside machine"}
            </div>
          </div>
        </button>

        <button
          className="btn mobile-big-btn btn-amber"
          disabled={phase === "measuring_noise" || phase === "measuring_voice"}
          onClick={handleMeasureVoice}
        >
          <Mic size={18} />
          <div style={{ textAlign: "left" }}>
            <div>2. Speak From Work Spot (5s)</div>
            <div className="small-muted" style={{ color: "inherit", opacity: 0.85 }}>
              Say: "Line 3 CNC ALM-402 check karo"
            </div>
          </div>
        </button>
      </div>

      {/* Placement Verdict */}
      {result && (
        <div
          className="row-card"
          style={{
            borderColor:
              result.verdict === "EXCELLENT"
                ? "rgba(16,185,129,0.65)"
                : result.verdict === "ACCEPTABLE"
                ? "rgba(245,158,11,0.65)"
                : "rgba(244,63,94,0.65)",
            background:
              result.verdict === "EXCELLENT"
                ? "rgba(16,185,129,0.12)"
                : result.verdict === "ACCEPTABLE"
                ? "rgba(245,158,11,0.12)"
                : "rgba(244,63,94,0.12)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <CheckCircle2
                size={20}
                color={
                  result.verdict === "EXCELLENT"
                    ? "#10b981"
                    : result.verdict === "ACCEPTABLE"
                    ? "#f59e0b"
                    : "#f43f5e"
                }
              />
              <strong style={{ fontSize: "0.96rem" }}>{verdictHeadline}</strong>
            </div>
            <button
              className="btn"
              style={{ padding: "6px 10px", fontSize: "0.75rem" }}
              onClick={() => {
                setResult(null);
                setNoiseFloorDb(null);
                setPhase("idle");
              }}
            >
              <RotateCcw size={13} /> Retest
            </button>
          </div>

          <p style={{ margin: "8px 0 4px", fontSize: "0.84rem", lineHeight: 1.45 }}>{result.recommendation}</p>
        </div>
      )}

      {/* Collapsible Technical Details (for supervisors / engineers) */}
      <details className="row-card" style={{ cursor: "pointer" }}>
        <summary className="small-muted" style={{ fontWeight: 600 }}>
          Technical Audio Details &amp; False-Trigger Test
        </summary>
        <div style={{ marginTop: 10, display: "flex", flexDirection: "column", gap: 10 }}>
          <div className="chips">
            <span className="pill mono">Live: {liveDb} dBFS</span>
            <span className="pill mono">Rumble (&lt;140 Hz): {liveRumblePct}%</span>
            <span className="pill mono">Speech Band: {liveSpeechPct}%</span>
            {result && (
              <>
                <span className="pill info mono">SNR +{result.snrDb} dB</span>
                <span className="pill mono">Floor: {result.noiseDb} dBFS</span>
                <span className="pill ok mono">Voice Peak: {result.voicePeakDb} dBFS</span>
              </>
            )}
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 10,
              flexWrap: "wrap",
            }}
          >
            <div>
              <strong style={{ fontSize: "0.8rem" }}>
                <Radio size={13} style={{ verticalAlign: "middle", marginRight: 5 }} />
                15s Idle-Noise False-Trigger Check
              </strong>
              <div className="small-muted">
                {connected
                  ? "Verify ambient machine noise causes 0 false interrupts on the live session."
                  : "Start Voice on the Voice tab first to run this check."}
              </div>
            </div>
            <button
              className="btn btn-amber"
              disabled={!connected || idleCountdownSec > 0}
              onClick={onRunIdleFtrTest}
            >
              {idleCountdownSec > 0 ? `Testing (${idleCountdownSec}s)...` : "Run 15s Test"}
            </button>
          </div>
        </div>
      </details>
    </section>
  );
}
