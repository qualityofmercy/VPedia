import { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  Camera,
  Mic,
  MicOff,
  Radio,
  RotateCcw,
  Send,
  ShieldAlert,
  Volume2,
  VolumeX,
  Wrench,
} from "lucide-react";
import {
  type FactoryNoiseProfile,
  MicCaptureManager,
  PcmPlayerQueue,
  PlantNoiseSimulator,
} from "./audio/audioPipeline";
import { CitationPanel } from "./components/CitationPanel";
import { EnterpriseBoard } from "./components/EnterpriseBoard";
import { TelemetryRoiPanel } from "./components/TelemetryRoiPanel";
import type {
  AcousticMetrics,
  ActionEvent,
  CitationSource,
  LatencyRecord,
  PendingAction,
  PlantState,
  RagUnderstanding,
  TranscriptItem,
} from "./types";

const SAMPLE_PROMPTS = [
  {
    label: "1. Hinglish CNC Overheat",
    text: "Bhai, Line 3 ke CNC spindle mein ALM-402 overheat alarm aa raha hai, coolant check kar liya, ab kya check karoon?",
  },
  {
    label: "2. Interrupt & Action Request",
    text: "Ruko ruko, Store-B mein PV-14 valve check karo aur Ramesh ke naam High Priority work order bana do.",
  },
  {
    label: "3. Confirm Work Order + Spare",
    text: "Haan confirm hai, work order create kar do aur 1 PV-14 valve reserve kar do.",
  },
  {
    label: "4. Tanglish Press Fault",
    text: "Machi Line 2 Schuler press-la HYD-118 pressure drop aagudhu, chatter sound kekkudhu, enna pannanum?",
  },
  {
    label: "5. Marathi Packaging",
    text: "Priya boltey, Line 1 packaging film slip hotoy ani khinchav dhile aahe, belt stock check kar.",
  },
  {
    label: "6. Shift Priority Triage",
    text: "Shift B shuru ho gayi hai, abhi sabse pehle kaunsi machine dekhni chahiye aur kisko bhejun?",
  },
  {
    label: "7. Bonus: Tribal Knowledge",
    text: "Ek shift note save kar lo: CNC-L3-02 pe BV-03 bypass flush 30 second chalane se flow stabilize ho jaata hai.",
  },
  {
    label: "8. Bonus: Handover Brief",
    text: "Shift B se Shift C ke liye shareable handover brief generate kar do.",
  },
];

function nowTime(): string {
  return new Date().toLocaleTimeString("en-IN", { hour12: false });
}

export default function App() {
  const [health, setHealth] = useState<{
    gemini_configured: boolean;
    model: string;
    cmms_mode?: string;
    cmms_base_url?: string | null;
  } | null>(null);
  const [plantState, setPlantState] = useState<PlantState | null>(null);
  const [connected, setConnected] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [agentSpeaking, setAgentSpeaking] = useState(false);
  const [interruptedFlash, setInterruptedFlash] = useState(false);
  const [noiseSimOn, setNoiseSimOn] = useState(false);
  const [micNoiseMixOn, setMicNoiseMixOn] = useState(false);
  const [noiseProfile, setNoiseProfile] = useState<FactoryNoiseProfile>("cnc_82db");
  const [noisyMicFilter, setNoisyMicFilter] = useState(true);
  const [micRms, setMicRms] = useState(0);
  const [estSnrDb, setEstSnrDb] = useState(0);
  const [lastFlushMs, setLastFlushMs] = useState<number | null>(null);
  const [acousticMetrics, setAcousticMetrics] = useState<AcousticMetrics | null>(null);
  const [idleCountdownSec, setIdleCountdownSec] = useState(0);
  const [activeTool, setActiveTool] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [textInput, setTextInput] = useState("");
  const [snapshotPreview, setSnapshotPreview] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [transcripts, setTranscripts] = useState<TranscriptItem[]>([]);
  const [understanding, setUnderstanding] = useState<RagUnderstanding | null>(null);
  const [citations, setCitations] = useState<CitationSource[]>([]);
  const [lastRagMs, setLastRagMs] = useState<number | null>(null);
  const [actions, setActions] = useState<ActionEvent[]>([]);
  const [pendingActions, setPendingActions] = useState<PendingAction[]>([]);
  const [latencies, setLatencies] = useState<LatencyRecord[]>([]);
  const [bargeInCount, setBargeInCount] = useState(0);
  const [groundedTurns, setGroundedTurns] = useState(0);
  const [totalTurns, setTotalTurns] = useState(0);
  const [totalTokens, setTotalTokens] = useState(0);

  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MicCaptureManager | null>(null);
  const playerRef = useRef<PcmPlayerQueue | null>(null);
  const noiseRef = useRef<PlantNoiseSimulator | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  const fetchStateAndHealth = async () => {
    try {
      const [hRes, sRes] = await Promise.all([fetch("/api/health"), fetch("/api/state")]);
      if (hRes.ok) setHealth(await hRes.json());
      if (sRes.ok) {
        const st: PlantState = await sRes.json();
        setPlantState(st);
        setPendingActions(st.pending_actions ?? []);
      }
    } catch {
      setErrorMsg("Backend unreachable. Start FastAPI on port 8000.");
    }
  };

  useEffect(() => {
    void fetchStateAndHealth();
    playerRef.current = new PcmPlayerQueue((speaking) => setAgentSpeaking(speaking));
    noiseRef.current = new PlantNoiseSimulator();
    return () => {
      micRef.current?.stop();
      playerRef.current?.close();
      noiseRef.current?.stop();
      wsRef.current?.close();
    };
  }, []);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcripts]);

  // Live 1s countdown for pending confirmation cards
  useEffect(() => {
    if (pendingActions.length === 0) return;
    const id = window.setInterval(() => {
      setPendingActions((prev) =>
        prev
          .map((p) => ({ ...p, remaining_sec: Math.max(0, p.remaining_sec - 1) }))
          .filter((p) => p.remaining_sec > 0)
      );
    }, 1000);
    return () => window.clearInterval(id);
  }, [pendingActions.length]);

  const appendTranscript = (role: TranscriptItem["role"], text: string, mergeIfSameRole = false) => {
    setTranscripts((prev) => {
      if (mergeIfSameRole && prev.length > 0 && prev[prev.length - 1].role === role) {
        const updated = [...prev];
        updated[updated.length - 1] = {
          ...updated[updated.length - 1],
          text: `${updated[updated.length - 1].text} ${text}`.replace(/\s+/g, " ").trim(),
        };
        return updated;
      }
      return [...prev, { id: `${Date.now()}-${Math.random()}`, role, text, timestamp: nowTime() }];
    });
  };

  const handleToggleNoiseSim = () => {
    const next = !noiseSimOn;
    if (next) {
      noiseRef.current?.start();
    } else {
      noiseRef.current?.stop();
    }
    setNoiseSimOn(next);
    setMicNoiseMixOn(next);
    micRef.current?.setMicNoiseMix(next, noiseProfile);
  };

  const handleChangeNoiseProfile = (nextProfile: FactoryNoiseProfile) => {
    setNoiseProfile(nextProfile);
    micRef.current?.setMicNoiseMix(micNoiseMixOn, nextProfile);
  };

  const handleRunIdleFtrTest = () => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    if (!micNoiseMixOn) {
      setMicNoiseMixOn(true);
      micRef.current?.setMicNoiseMix(true, noiseProfile);
    }
    wsRef.current.send(JSON.stringify({ type: "benchmark_idle_start", duration_sec: 15 }));
    appendTranscript(
      "system",
      `Started 15s Idle-Noise FTR benchmark (${noiseProfile === "press_85db" ? "85 dB Press" : "82 dB CNC"} mixed into mic stream). Stay silent for 15s...`
    );
    setIdleCountdownSec(15);
    const timer = window.setInterval(() => {
      setIdleCountdownSec((sec) => {
        if (sec <= 1) {
          window.clearInterval(timer);
          if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ type: "benchmark_idle_end" }));
          }
          return 0;
        }
        return sec - 1;
      });
    }, 1000);
  };

  const connectAndStartMic = async () => {
    setErrorMsg(null);
    playerRef.current?.unlock();
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const wsUrl = `${proto}://${window.location.host}/ws/voice?noisy_mode=${noisyMicFilter}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = async () => {
      setConnected(true);
      appendTranscript("system", `Connected to Gemini Live (${noisyMicFilter ? "Plant Noise Filter ON" : "Standard Mic"}).`);
      try {
        const mic = new MicCaptureManager();
        micRef.current = mic;
        await mic.start({
          noiseFilterEnabled: noisyMicFilter,
          micNoiseMixEnabled: micNoiseMixOn,
          noiseProfile,
          onRms: (rms, snrDb) => {
            setMicRms(Math.min(100, Math.round(rms * 420)));
            setEstSnrDb(snrDb);
          },
          onPcmChunk: (pcm) => {
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(pcm);
            }
          },
        });
        setMicActive(true);
      } catch (err) {
        setErrorMsg(`Microphone error: ${err instanceof Error ? err.message : String(err)}`);
      }
    };

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        playerRef.current?.enqueuePcm24k(event.data);
        return;
      }
      const msg = JSON.parse(String(event.data));
      if (msg.type === "session_ready") {
        appendTranscript("system", `Session ready on ${msg.model}. Speak in Hinglish, Hindi, Tanglish, or English.`);
      } else if (msg.type === "interrupted") {
        const flushMs = playerRef.current?.flush() ?? 0;
        setLastFlushMs(flushMs);
        setBargeInCount((c) => c + 1);
        if (msg.acoustic_metrics) setAcousticMetrics(msg.acoustic_metrics);
        setInterruptedFlash(true);
        setTimeout(() => setInterruptedFlash(false), 1200);
        appendTranscript("system", `Barge-in detected: playback flushed in ${flushMs} ms.`);
      } else if (msg.type === "acoustic_metrics") {
        setAcousticMetrics(msg.metrics);
      } else if (msg.type === "transcript") {
        appendTranscript(msg.role, msg.text, true);
      } else if (msg.type === "tool_start") {
        setActiveTool(msg.tool);
      } else if (msg.type === "citations") {
        setActiveTool(null);
        setUnderstanding(msg.understanding);
        setCitations(msg.sources || []);
        setLastRagMs(msg.rag_ms ?? null);
        setGroundedTurns((g) => g + 1);
      } else if (msg.type === "pending_action") {
        setActiveTool(null);
        const pa: PendingAction = msg.pending_action;
        setPendingActions((prev) => [pa, ...prev.filter((p) => p.pending_id !== pa.pending_id)]);
        appendTranscript("system", `Awaiting Confirmation (${pa.pending_id}): ${pa.read_back_summary}`);
      } else if (msg.type === "pending_action_resolved") {
        const pa: PendingAction = msg.pending_action;
        setPendingActions((prev) => prev.filter((p) => p.pending_id !== pa.pending_id));
      } else if (msg.type === "action_executed") {
        setActiveTool(null);
        setActions((prev) => [
          {
            id: `${Date.now()}-${Math.random()}`,
            action: msg.action,
            summary: msg.summary,
            timestamp: nowTime(),
            sync_metadata: msg.sync_metadata ?? null,
            verification_receipt: msg.verification_receipt ?? null,
          },
          ...prev,
        ]);
      } else if (msg.type === "state_snapshot") {
        setPlantState(msg.state);
        if (Array.isArray(msg.state?.pending_actions)) {
          setPendingActions(msg.state.pending_actions);
        }
      } else if (msg.type === "latency") {
        setTotalTurns((t) => t + 1);
        setLatencies((prev) => [
          ...prev,
          {
            turn: prev.length + 1,
            ttfb_ms: msg.ttfb_ms ?? 0,
            rag_ms: msg.rag_ms ?? 0,
            tool_ms: msg.tool_ms ?? 0,
          },
        ]);
      } else if (msg.type === "usage") {
        setTotalTokens(msg.total_token_count || 0);
      } else if (msg.type === "turn_complete") {
        setActiveTool(null);
      } else if (msg.type === "error") {
        setErrorMsg(msg.message);
        appendTranscript("system", `Error: ${msg.message}`);
      }
    };

    ws.onclose = () => {
      setConnected(false);
      setMicActive(false);
      micRef.current?.stop();
      playerRef.current?.flush();
    };
  };

  const disconnectSession = () => {
    micRef.current?.stop();
    setMicActive(false);
    playerRef.current?.flush();
    wsRef.current?.close();
    wsRef.current = null;
    setConnected(false);
  };

  const sendLiveText = (text: string) => {
    const clean = text.trim();
    if (!clean) return;
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      playerRef.current?.flush();
      wsRef.current.send(JSON.stringify({ type: "text", text: clean }));
      setTextInput("");
    } else {
      void runLocalRagPreview(clean);
    }
  };

  const runLocalRagPreview = async (query: string) => {
    const t0 = performance.now();
    appendTranscript("user", query);
    const res = await fetch("/api/rag/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    if (res.ok) {
      const data = await res.json();
      setUnderstanding(data.understanding);
      setCitations(data.results || []);
      setLastRagMs(data.rag_ms ?? null);
      setGroundedTurns((g) => g + 1);
      setTotalTurns((t) => t + 1);
      setLatencies((prev) => [
        ...prev,
        {
          turn: prev.length + 1,
          ttfb_ms: Math.round(performance.now() - t0),
          rag_ms: data.rag_ms ?? 0,
          tool_ms: data.rag_ms ?? 0,
        },
      ]);
      const topDoc = data.results?.[0];
      appendTranscript(
        "assistant",
        topDoc
          ? `[RAG Preview] Matched ${data.results.length} sources (${topDoc.doc_id}: ${topDoc.title}). Connect Live Voice with GEMINI_API_KEY for full spoken Hinglish synthesis & actions.`
          : "[RAG Preview] No matching document found."
      );
    }
    setTextInput("");
  };

  const handleSnapshotUpload = (file: File | undefined) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const scale = Math.min(1, 800 / Math.max(img.width, img.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const dataUrl = canvas.toDataURL("image/jpeg", 0.82);
        setSnapshotPreview(dataUrl);
        const b64 = dataUrl.split(",")[1];
        const prompt =
          textInput.trim() || "Yeh fault snapshot dekho aur matching SOP aur spare parts check karo.";
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
          wsRef.current.send(
            JSON.stringify({
              type: "image",
              mime_type: "image/jpeg",
              data: b64,
              prompt,
            })
          );
          setTextInput("");
        } else {
          appendTranscript(
            "system",
            "Fault snapshot staged. Click 'Connect & Start Mic' to analyze it live with Gemini."
          );
        }
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  };

  const handleResetDemo = async () => {
    const res = await fetch("/api/reset", { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setPlantState(data.state);
      setActions([]);
      setPendingActions([]);
      setCitations([]);
      setUnderstanding(null);
      setTranscripts([]);
      setLatencies([]);
      setBargeInCount(0);
      setGroundedTurns(0);
      setTotalTurns(0);
      setSnapshotPreview(null);
    }
  };

  const handleConfirmPending = async (pendingId: string) => {
    const res = await fetch(`/api/actions/${encodeURIComponent(pendingId)}/confirm`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setPlantState(data.state);
      setPendingActions(data.state?.pending_actions ?? []);
      for (const ev of data.ui_events ?? []) {
        if (ev.type === "action_executed") {
          setActions((prev) => [
            {
              id: `${Date.now()}-${Math.random()}`,
              action: ev.action,
              summary: ev.summary,
              timestamp: nowTime(),
              sync_metadata: ev.sync_metadata ?? null,
              verification_receipt: ev.verification_receipt ?? null,
            },
            ...prev,
          ]);
        }
      }
      appendTranscript("system", `Confirmed & verified ${pendingId} via tap.`);
    }
  };

  const handleCancelPending = async (pendingId: string) => {
    const res = await fetch(`/api/actions/${encodeURIComponent(pendingId)}/cancel`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setPlantState(data.state);
      setPendingActions(data.state?.pending_actions ?? []);
      appendTranscript("system", `Cancelled ${pendingId} — zero CMMS/ERP changes made.`);
    }
  };

  const handleGenerateHandover = async () => {
    const res = await fetch("/api/tools/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tool_name: "generate_shareable_handover",
        args: { shift_name: "Shift B -> Shift C", recipient: "Incoming Shift Lead" },
      }),
    });
    if (res.ok) {
      const data = await res.json();
      setPlantState(data.state);
      if (data.result?.success) {
        setActions((prev) => [
          {
            id: `${Date.now()}`,
            action: "generate_shareable_handover",
            summary: `Generated ${data.result.brief.brief_id} shift handover brief`,
            timestamp: nowTime(),
          },
          ...prev,
        ]);
      }
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-logo">VP</div>
          <div>
            <h1>VPedia FloorOps — Vernacular Voice Knowledge &amp; Action Agent</h1>
            <p>
              {plantState?.plant_meta.plant_name ?? "Manufacturing Plant Operations"} &bull; Gemini Live Audio-to-Audio + CMMS/ERP
            </p>
          </div>
        </div>

        <div className="topbar-controls">
          <span className={`pill ${health?.gemini_configured ? "ok" : "warn"}`}>
            <Radio size={13} />
            {health?.gemini_configured ? `Gemini Live Ready (${health.model})` : "Set GEMINI_API_KEY in backend/.env"}
          </span>

          <span className={`pill mono ${health?.cmms_mode === "live_rest" ? "ok" : "info"}`}>
            {health?.cmms_mode === "live_rest"
              ? `CMMS: Live REST (${health.cmms_base_url ?? "8100"})`
              : "CMMS: Local SQLite"}
          </span>

          <button
            className={`btn ${noiseSimOn ? "btn-amber" : ""}`}
            onClick={handleToggleNoiseSim}
            title="Inject realistic 82-85 dB plant noise into both speaker preview and live 16kHz mic stream"
          >
            {noiseSimOn ? <Volume2 size={15} /> : <VolumeX size={15} />}
            {noiseSimOn ? "Factory Noise Mix: ON" : "Inject Factory Noise"}
          </button>

          <select
            value={noiseProfile}
            onChange={(e) => handleChangeNoiseProfile(e.target.value as FactoryNoiseProfile)}
            title="Select calibrated factory acoustic profile"
          >
            <option value="cnc_82db">82 dB CNC Spindle</option>
            <option value="press_85db">85 dB Stamping Press</option>
          </select>

          <button
            className={`btn ${noisyMicFilter ? "btn-emerald" : ""}`}
            onClick={() => setNoisyMicFilter((v) => !v)}
            disabled={connected}
            title="PPE Headset DSP: 120Hz High-Pass + 2.2kHz Speech Emphasis + Low-Sensitivity VAD"
          >
            <AudioLines size={15} />
            {noisyMicFilter ? "PPE DSP + VAD: ON" : "PPE DSP + VAD: OFF"}
          </button>

          <button className="btn" onClick={handleResetDemo}>
            <RotateCcw size={14} /> Reset Demo DB
          </button>
        </div>
      </header>

      {errorMsg && (
        <div
          className="row-card"
          style={{
            borderColor: "rgba(244,63,94,0.55)",
            background: "rgba(244,63,94,0.1)",
            display: "flex",
            alignItems: "center",
            gap: 8,
          }}
        >
          <ShieldAlert size={16} color="#fda4af" />
          <span>{errorMsg}</span>
        </div>
      )}

      <main className="main-grid">
        {/* Column 1: Real-Time Voice & Dialogue */}
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">
              <Mic size={17} color="#10b981" />
              Live Voice Console (Full-Duplex)
            </h2>
            <span className={`pill ${connected ? "ok" : ""}`}>
              {connected ? (micActive ? "Mic Streaming 16kHz" : "Connected") : "Offline"}
            </span>
          </div>

          <div className="voice-stage">
            <div
              className={`orb ${
                interruptedFlash
                  ? "interrupted"
                  : agentSpeaking
                  ? "speaking"
                  : micActive
                  ? "listening"
                  : ""
              }`}
            >
              {micActive ? <Mic size={26} color="#10b981" /> : <MicOff size={24} color="#64748b" />}
            </div>
            <div style={{ flex: 1 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <strong style={{ fontSize: "0.88rem" }}>
                  {interruptedFlash
                    ? "Barge-In Detected — Pivoting!"
                    : agentSpeaking
                    ? "VPedia FloorOps Speaking (Interrupt Anytime)"
                    : micActive
                    ? "Listening on Shop Floor..."
                    : "Start Live Voice Session"}
                </strong>
                {activeTool && (
                  <span className="pill info mono">
                    <Wrench size={11} /> {activeTool}
                  </span>
                )}
              </div>
              <div className="meter-bar">
                <div className="meter-fill" style={{ width: `${micRms}%` }} />
              </div>
              <div style={{ display: "flex", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
                {!connected ? (
                  <button className="btn btn-primary" onClick={connectAndStartMic}>
                    <Mic size={15} /> Connect &amp; Start Mic
                  </button>
                ) : (
                  <>
                    <button className="btn btn-danger" onClick={disconnectSession}>
                      <MicOff size={15} /> End Voice Session
                    </button>
                    <button
                      className="btn btn-amber"
                      onClick={() => {
                        const flushMs = playerRef.current?.flush() ?? 0;
                        setLastFlushMs(flushMs);
                        setBargeInCount((c) => c + 1);
                      }}
                    >
                      Flush Audio (Barge-In)
                    </button>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="transcript-box">
            {transcripts.length === 0 ? (
              <div className="small-muted">
                Start the mic and speak in Hinglish, Hindi, Tanglish, or English—or click a test prompt below to stream a turn.
              </div>
            ) : (
              transcripts.map((t) => (
                <div key={t.id} className={`bubble ${t.role}`}>
                  <div className="bubble-role">
                    {t.role === "user" ? "Technician" : t.role === "assistant" ? "VPedia FloorOps" : "System"} &bull;{" "}
                    {t.timestamp}
                  </div>
                  <div>{t.text}</div>
                </div>
              ))
            )}
            <div ref={transcriptEndRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendLiveText(textInput);
            }}
            style={{ display: "flex", gap: 8 }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              style={{ display: "none" }}
              onChange={(e) => {
                handleSnapshotUpload(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              className="btn"
              title="Snap or upload a machine/belt/HMI fault photo for multimodal Gemini Live inspection"
              onClick={() => fileInputRef.current?.click()}
            >
              <Camera size={14} /> Snap
            </button>
            <input
              type="text"
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder={
                connected
                  ? "Send text / Hinglish turn into active Gemini Live session..."
                  : "Test Cross-Lingual RAG locally (or connect Mic for Live Gemini)..."
              }
              style={{ flex: 1 }}
            />
            <button type="submit" className="btn btn-primary">
              <Send size={14} /> Send
            </button>
          </form>

          {snapshotPreview && (
            <div className="row-card" style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <img
                src={snapshotPreview}
                alt="Fault snapshot"
                style={{ width: 64, height: 48, objectFit: "cover", borderRadius: 6, border: "1px solid #334155" }}
              />
              <div className="small-muted" style={{ flex: 1 }}>
                Latest multimodal fault snapshot {connected ? "streamed to Gemini Live." : "staged for Live session."}
              </div>
              <button className="btn" style={{ padding: "4px 8px", fontSize: "0.72rem" }} onClick={() => setSnapshotPreview(null)}>
                Clear
              </button>
            </div>
          )}

          <div>
            <div className="small-muted" style={{ marginBottom: 6 }}>
              Quick Demo Prompts (Code-Switched + Interruption + Action + Bonus KB):
            </div>
            <div className="chips">
              {SAMPLE_PROMPTS.map((p) => (
                <button key={p.label} className="chip-btn" onClick={() => sendLiveText(p.text)}>
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Column 2: Grounded Understanding & Citations + Action Feed */}
        <CitationPanel
          understanding={understanding}
          sources={citations}
          ragMs={lastRagMs}
          actions={actions}
          pendingActions={pendingActions}
          onConfirmPending={handleConfirmPending}
          onCancelPending={handleCancelPending}
        />

        {/* Column 3: Live Connected Enterprise Systems */}
        <EnterpriseBoard state={plantState} onGenerateHandover={handleGenerateHandover} />
      </main>

      <TelemetryRoiPanel
        latencies={latencies}
        bargeInCount={bargeInCount}
        groundedTurns={groundedTurns}
        totalTurns={totalTurns}
        totalTokens={totalTokens}
        lastFlushMs={lastFlushMs}
        estSnrDb={estSnrDb}
        micNoiseMixOn={micNoiseMixOn}
        noiseProfile={noiseProfile}
        acousticMetrics={acousticMetrics}
        idleCountdownSec={idleCountdownSec}
        connected={connected}
        onRunIdleFtrTest={handleRunIdleFtrTest}
      />
    </div>
  );
}
