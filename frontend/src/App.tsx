import { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  AudioLines,
  Camera,
  ClipboardCheck,
  Clock,
  Copy,
  LayoutDashboard,
  Mic,
  MicOff,
  Radio,
  RotateCcw,
  Send,
  Share2,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Volume2,
  VolumeX,
  Waves,
  Wrench,
  XCircle,
} from "lucide-react";
import {
  type FactoryNoiseProfile,
  MicCaptureManager,
  PcmPlayerQueue,
  PlantNoiseSimulator,
} from "./audio/audioPipeline";
import { CitationPanel } from "./components/CitationPanel";
import { DevicePlacementTest } from "./components/DevicePlacementTest";
import { EnterpriseBoard } from "./components/EnterpriseBoard";
import { MyStatusPanel } from "./components/MyStatusPanel";
import { TelemetryRoiPanel } from "./components/TelemetryRoiPanel";
import { getWorkerStrings, UI_LANG_OPTIONS, type UiLang } from "./i18n";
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

function friendlyToolLabel(tool: string | null): string {
  if (!tool) return "Thinking & checking manuals...";
  const map: Record<string, string> = {
    search_enterprise_knowledge: "Checking SOP manuals & past tickets...",
    check_spare_inventory: "Checking spare parts & store racks...",
    check_technician_availability: "Checking shift technician availability...",
    create_work_order: "Preparing work order for confirmation...",
    complete_work_order: "Preparing work order closure...",
    reserve_spare_part: "Preparing spare part reservation...",
    create_purchase_requisition: "Preparing purchase requisition...",
    log_fault_event: "Preparing fault log...",
    escalate_to_supervisor: "Preparing supervisor escalation...",
    log_quality_hold: "Preparing quality hold...",
    triage_plant_priorities: "Checking plant priority queue...",
    capture_shift_insight: "Saving shift tip for next shift...",
    generate_shareable_handover: "Generating shift handover brief...",
    confirm_pending_action: "Executing & verifying in CMMS...",
    cancel_pending_action: "Cancelling pending action...",
  };
  return map[tool] ?? `Running ${tool}...`;
}

export default function App() {
  const [viewMode, setViewMode] = useState<"mobile" | "dashboard">(() =>
    typeof window !== "undefined" && window.innerWidth < 900 ? "mobile" : "dashboard"
  );
  const [mobileTab, setMobileTab] = useState<"voice" | "actions" | "status" | "test_device">("voice");
  const [selectedTech, setSelectedTech] = useState<string>("Ramesh Verma");
  const [uiLang, setUiLang] = useState<UiLang>(() => {
    if (typeof window === "undefined") return "en";
    const saved = window.localStorage.getItem("vpedia_ui_lang") as UiLang | null;
    return saved && ["en", "hinglish", "hi", "ta", "mr"].includes(saved) ? saved : "en";
  });
  const s = getWorkerStrings(uiLang);

  const handleChangeUiLang = (next: UiLang) => {
    setUiLang(next);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("vpedia_ui_lang", next);
    }
  };
  const [health, setHealth] = useState<{
    gemini_configured: boolean;
    model: string;
    cmms_mode?: string;
    cmms_base_url?: string | null;
  } | null>(null);
  const [plantState, setPlantState] = useState<PlantState | null>(null);
  const [connected, setConnected] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [reconnectAttempt, setReconnectAttempt] = useState(0);
  const [micActive, setMicActive] = useState(false);
  const [micDenied, setMicDenied] = useState(false);
  const [pttMode, setPttMode] = useState(false);
  const [pttPressed, setPttPressed] = useState(false);
  const [agentSpeaking, setAgentSpeaking] = useState(false);
  const [agentThinking, setAgentThinking] = useState(false);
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
  const [briefCopied, setBriefCopied] = useState(false);
  const [briefSpeaking, setBriefSpeaking] = useState(false);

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
  const wakeLockRef = useRef<WakeLockSentinel | null>(null);
  const manualDisconnectRef = useRef(false);
  const reconnectAttemptsRef = useRef(0);
  const reconnectTimerRef = useRef<number | null>(null);
  const pttModeRef = useRef(false);
  const pttPressedRef = useRef(false);

  const togglePttMode = (next: boolean) => {
    setPttMode(next);
    pttModeRef.current = next;
    setPttPressed(false);
    pttPressedRef.current = false;
  };

  const handlePttStart = () => {
    if (!connected || !pttModeRef.current) return;
    playerRef.current?.flush();
    pttPressedRef.current = true;
    setPttPressed(true);
  };

  const handlePttEnd = () => {
    if (!pttPressedRef.current) return;
    pttPressedRef.current = false;
    setPttPressed(false);
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      setAgentThinking(true);
      wsRef.current.send(JSON.stringify({ type: "audio_stream_end" }));
    }
  };

  const acquireWakeLock = async () => {
    try {
      if (typeof navigator !== "undefined" && "wakeLock" in navigator && !wakeLockRef.current) {
        wakeLockRef.current = await navigator.wakeLock.request("screen");
        wakeLockRef.current.addEventListener("release", () => {
          wakeLockRef.current = null;
        });
      }
    } catch {
      // Ignore unsupported or battery-saver wake lock rejection
    }
  };

  const releaseWakeLock = () => {
    if (wakeLockRef.current) {
      void wakeLockRef.current.release();
      wakeLockRef.current = null;
    }
  };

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
      manualDisconnectRef.current = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      releaseWakeLock();
      micRef.current?.stop();
      playerRef.current?.close();
      noiseRef.current?.stop();
      wsRef.current?.close();
    };
  }, []);

  useEffect(() => {
    const onVisChange = () => {
      if (document.visibilityState === "visible" && connected) {
        void acquireWakeLock();
      }
    };
    document.addEventListener("visibilitychange", onVisChange);
    return () => document.removeEventListener("visibilitychange", onVisChange);
  }, [connected]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [transcripts, agentThinking, pendingActions.length]);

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

  const appendTranscript = (
    role: TranscriptItem["role"],
    text: string,
    mergeIfSameRole = false,
    extra?: Pick<TranscriptItem, "sourceChips" | "showStartVoiceCta">
  ) => {
    setTranscripts((prev) => {
      if (mergeIfSameRole && prev.length > 0 && prev[prev.length - 1].role === role) {
        const updated = [...prev];
        updated[updated.length - 1] = {
          ...updated[updated.length - 1],
          text: `${updated[updated.length - 1].text} ${text}`.replace(/\s+/g, " ").trim(),
          ...(extra ?? {}),
        };
        return updated;
      }
      return [...prev, { id: `${Date.now()}-${Math.random()}`, role, text, timestamp: nowTime(), ...(extra ?? {}) }];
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

  const connectAndStartMic = async (isRetry = false) => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (!isRetry) {
      manualDisconnectRef.current = false;
      reconnectAttemptsRef.current = 0;
      setReconnectAttempt(0);
    }
    setErrorMsg(null);
    setMicDenied(false);
    playerRef.current?.unlock();
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const params = new URLSearchParams({ noisy_mode: String(noisyMicFilter), ui_lang: uiLang });
    if (selectedTech && selectedTech !== "ALL") {
      params.set("tech_name", selectedTech);
    }
    const wsUrl = `${proto}://${window.location.host}/ws/voice?${params.toString()}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = async () => {
      setConnected(true);
      setReconnecting(false);
      reconnectAttemptsRef.current = 0;
      setReconnectAttempt(0);
      void acquireWakeLock();
      appendTranscript(
        "system",
        isRetry
          ? "Reconnected to FloorOps Voice."
          : `Connected to FloorOps Voice (${noisyMicFilter ? "Noise Filter ON" : "Standard Mic"}).`
      );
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
            if (ws.readyState === WebSocket.OPEN && (!pttModeRef.current || pttPressedRef.current)) {
              ws.send(pcm);
            }
          },
        });
        setMicActive(true);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        manualDisconnectRef.current = true;
        setMicDenied(true);
        setErrorMsg(`Microphone blocked (${msg}). Allow microphone access and tap Retry.`);
        ws.close();
      }
    };

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        setAgentThinking(false);
        playerRef.current?.enqueuePcm24k(event.data);
        return;
      }
      const msg = JSON.parse(String(event.data));
      if (msg.type === "session_ready") {
        playerRef.current?.playEarcon("listening");
        appendTranscript("system", "Voice ready — speak in Hinglish, Hindi, Marathi, Tanglish, or English.");
      } else if (msg.type === "interrupted") {
        const flushMs = playerRef.current?.flush() ?? 0;
        setAgentThinking(false);
        playerRef.current?.playEarcon("interrupted");
        setLastFlushMs(flushMs);
        setBargeInCount((c) => c + 1);
        if (msg.acoustic_metrics) setAcousticMetrics(msg.acoustic_metrics);
        setInterruptedFlash(true);
        setTimeout(() => setInterruptedFlash(false), 1200);
        appendTranscript("system", `Interrupted — listening to you.`);
      } else if (msg.type === "acoustic_metrics") {
        setAcousticMetrics(msg.metrics);
      } else if (msg.type === "transcript") {
        if (msg.role === "user") {
          setAgentThinking(true);
        } else if (msg.role === "assistant") {
          setAgentThinking(false);
        }
        appendTranscript(msg.role, msg.text, true);
      } else if (msg.type === "tool_start") {
        setAgentThinking(true);
        setActiveTool(msg.tool);
      } else if (msg.type === "citations") {
        setActiveTool(null);
        setUnderstanding(msg.understanding);
        setCitations(msg.sources || []);
        setLastRagMs(msg.rag_ms ?? null);
        setGroundedTurns((g) => g + 1);
      } else if (msg.type === "pending_action") {
        setActiveTool(null);
        playerRef.current?.playEarcon("confirm");
        const pa: PendingAction = msg.pending_action;
        setPendingActions((prev) => [pa, ...prev.filter((p) => p.pending_id !== pa.pending_id)]);
        appendTranscript("system", `Awaiting Confirmation (${pa.pending_id}): ${pa.read_back_summary}`);
      } else if (msg.type === "pending_action_resolved") {
        const pa: PendingAction = msg.pending_action;
        setPendingActions((prev) => prev.filter((p) => p.pending_id !== pa.pending_id));
      } else if (msg.type === "action_executed") {
        setActiveTool(null);
        playerRef.current?.playEarcon("verified");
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
        setAgentThinking(false);
        setActiveTool(null);
      } else if (msg.type === "error") {
        setAgentThinking(false);
        setErrorMsg(msg.message);
        appendTranscript("system", `Error: ${msg.message}`);
      }
    };

    ws.onclose = () => {
      setConnected(false);
      setMicActive(false);
      setAgentThinking(false);
      setActiveTool(null);
      micRef.current?.stop();
      playerRef.current?.flush();
      releaseWakeLock();

      if (!manualDisconnectRef.current && reconnectAttemptsRef.current < 4) {
        const nextAttempt = reconnectAttemptsRef.current + 1;
        reconnectAttemptsRef.current = nextAttempt;
        setReconnectAttempt(nextAttempt);
        setReconnecting(true);
        const delayMs = Math.min(1000 * 2 ** (nextAttempt - 1), 8000);
        reconnectTimerRef.current = window.setTimeout(() => {
          void connectAndStartMic(true);
        }, delayMs);
      } else if (!manualDisconnectRef.current) {
        setReconnecting(false);
        setErrorMsg("Voice connection dropped. Tap Start Hands-Free Voice to reconnect.");
      }
    };
  };

  const disconnectSession = () => {
    manualDisconnectRef.current = true;
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    setReconnecting(false);
    setReconnectAttempt(0);
    reconnectAttemptsRef.current = 0;
    releaseWakeLock();
    micRef.current?.stop();
    setMicActive(false);
    setAgentThinking(false);
    setActiveTool(null);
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
      setAgentThinking(true);
      wsRef.current.send(JSON.stringify({ type: "text", text: clean }));
      setTextInput("");
    } else {
      void runLocalRagPreview(clean);
    }
  };

  const runLocalRagPreview = async (query: string) => {
    const t0 = performance.now();
    appendTranscript("user", query);
    setTextInput("");
    setAgentThinking(true);
    try {
      const res = await fetch("/api/rag/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      });
      if (res.ok) {
        const data = await res.json();
        const docs: CitationSource[] = data.results || [];
        setUnderstanding(data.understanding);
        setCitations(docs);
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
        const topDoc = docs[0];
        if (topDoc) {
          const secondDoc = docs[1];
          const bodyLines = [
            `${topDoc.doc_id} — ${topDoc.title}`,
            topDoc.excerpt,
            ...(secondDoc ? [`Related (${secondDoc.doc_id}): ${secondDoc.excerpt.slice(0, 160)}${secondDoc.excerpt.length > 160 ? "..." : ""}`] : []),
          ];
          appendTranscript("assistant", bodyLines.join("\n\n"), false, {
            sourceChips: docs.map((d) => d.doc_id),
            showStartVoiceCta: true,
          });
        } else {
          appendTranscript(
            "assistant",
            "No matching SOP or ticket found. Try mentioning the machine or alarm code (e.g., Line 3 ALM-402, Line 2 HYD-118, or Line 1 belt), or start Voice to describe the issue hands-free.",
            false,
            { showStartVoiceCta: true }
          );
        }
      } else {
        setErrorMsg("Could not search plant manuals right now. Please try again.");
      }
    } catch {
      setErrorMsg("Unable to reach the plant server. Check network connection and retry.");
    } finally {
      setAgentThinking(false);
    }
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
          setAgentThinking(true);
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
      playerRef.current?.playEarcon("verified");
      appendTranscript("system", `Confirmed & verified ${pendingId} via tap.`);
    }
  };

  const handleConfirmAllPending = async () => {
    const ids = pendingActions.map((p) => p.pending_id);
    for (const id of ids) {
      await handleConfirmPending(id);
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
        playerRef.current?.playEarcon("verified");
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

  const latestBrief = plantState?.shift_briefs?.[0] ?? null;

  const handleCopyBrief = async () => {
    if (!latestBrief) return;
    try {
      await navigator.clipboard.writeText(latestBrief.markdown_body);
      setBriefCopied(true);
      setTimeout(() => setBriefCopied(false), 1800);
    } catch {
      setErrorMsg("Could not copy handover brief to clipboard.");
    }
  };

  const handleShareBrief = async () => {
    if (!latestBrief) return;
    const shareText = latestBrief.markdown_body;
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      try {
        await navigator.share({
          title: `Shift Handover Brief (${latestBrief.brief_id})`,
          text: shareText,
        });
        return;
      } catch {
        // User cancelled native share sheet
        return;
      }
    }
    const waUrl = `https://wa.me/?text=${encodeURIComponent(shareText)}`;
    window.open(waUrl, "_blank", "noopener,noreferrer");
  };

  const handleToggleReadBrief = () => {
    if (!latestBrief || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    if (briefSpeaking) {
      window.speechSynthesis.cancel();
      setBriefSpeaking(false);
      return;
    }
    window.speechSynthesis.cancel();
    const cleanText = latestBrief.markdown_body.replace(/[#*`_>-]+/g, " ").replace(/\s+/g, " ").trim();
    const utter = new SpeechSynthesisUtterance(cleanText);
    utter.lang = uiLang === "hi" || uiLang === "hinglish" ? "en-IN" : uiLang === "ta" ? "ta-IN" : uiLang === "mr" ? "mr-IN" : "en-IN";
    utter.onend = () => setBriefSpeaking(false);
    utter.onerror = () => setBriefSpeaking(false);
    setBriefSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  const activeTechObj = plantState?.technicians.find((t) => t.name === selectedTech) ?? null;

  const techLineFilter = activeTechObj ? activeTechObj.assigned_line.toLowerCase() : "";
  const techMachines = activeTechObj
    ? (plantState?.machines ?? []).filter((m) => m.line.toLowerCase().includes(techLineFilter))
    : plantState?.machines ?? [];
  const techMachineIds = new Set(techMachines.map((m) => m.machine_id));
  const techOpenWos = (plantState?.work_orders ?? []).filter(
    (w) => w.status !== "COMPLETED" && (!activeTechObj || w.assigned_to === activeTechObj.name || techMachineIds.has(w.machine_id))
  );

  const activeAlarmCount =
    techMachines.filter((m) => m.status === "ALARM" || m.status === "ESCALATED").length +
    techOpenWos.length;

  const handleAskVoiceFromStatus = (prompt: string) => {
    setMobileTab("voice");
    sendLiveText(prompt);
  };

  if (viewMode === "mobile") {
    return (
      <div className="mobile-shell">
        <header className="mobile-topbar">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <div className="brand-logo" style={{ width: 32, height: 32, fontSize: "0.82rem" }}>
              VP
            </div>
            <div>
              <div style={{ fontWeight: 800, fontSize: "0.92rem", lineHeight: 1.1 }}>VPedia FloorOps</div>
              <button
                type="button"
                onClick={() => setMobileTab("status")}
                className="small-muted"
                style={{
                  fontSize: "0.7rem",
                  background: "none",
                  border: "none",
                  padding: 0,
                  cursor: "pointer",
                  textAlign: "left",
                }}
                title="Switch active floor technician"
              >
                {activeTechObj
                  ? `${activeTechObj.name} • ${activeTechObj.assigned_line}`
                  : "All Plant Lines (Supervisor)"}
              </button>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <select
              aria-label="UI Language"
              value={uiLang}
              onChange={(e) => handleChangeUiLang(e.target.value as UiLang)}
              style={{ minHeight: 40, padding: "4px 8px", fontSize: "0.75rem", width: "auto" }}
            >
              {UI_LANG_OPTIONS.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.label}
                </option>
              ))}
            </select>
            <span className={`pill ${connected ? "ok" : ""}`} style={{ padding: "4px 8px", fontSize: "0.7rem" }}>
              {connected ? (micActive ? "LIVE" : "ON") : "OFF"}
            </span>
            <button
              className="btn"
              style={{ minHeight: 40, padding: "6px 10px", fontSize: "0.76rem" }}
              onClick={() => setViewMode("dashboard")}
              title="Switch to Large-Screen Dashboard View"
            >
              <LayoutDashboard size={15} />
            </button>
          </div>
        </header>

        {reconnecting && (
          <div
            className="row-card"
            style={{
              borderColor: "rgba(245,158,11,0.65)",
              background: "rgba(245,158,11,0.14)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
            }}
          >
            <span style={{ fontWeight: 600, color: "#fde68a", fontSize: "0.84rem" }}>
              Connection dropped — Reconnecting ({reconnectAttempt}/4)...
            </span>
            <button type="button" className="btn" style={{ minHeight: 38 }} onClick={disconnectSession}>
              Cancel
            </button>
          </div>
        )}

        {micDenied && (
          <div
            className="row-card"
            style={{
              borderColor: "rgba(244,63,94,0.65)",
              background: "rgba(244,63,94,0.14)",
              display: "flex",
              flexDirection: "column",
              gap: 8,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700, color: "#fda4af" }}>
              <ShieldAlert size={18} /> Microphone Access Needed
            </div>
            <div style={{ fontSize: "0.82rem", color: "#fecdd3", lineHeight: 1.45 }}>
              1. Tap the lock or site-settings icon in your browser bar and set <strong>Microphone</strong> to{" "}
              <strong>Allow</strong>.
              <br />
              2. Tap <strong>Retry Microphone</strong> below (you can still type or snap a photo anytime).
            </div>
            <button
              type="button"
              className="btn btn-primary mobile-touch-btn"
              onClick={() => void connectAndStartMic(false)}
            >
              <Mic size={16} /> Retry Microphone
            </button>
          </div>
        )}

        {errorMsg && !micDenied && (
          <div
            className="row-card"
            style={{
              borderColor: "rgba(244,63,94,0.55)",
              background: "rgba(244,63,94,0.12)",
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            <ShieldAlert size={16} color="#fda4af" />
            <span>{errorMsg}</span>
          </div>
        )}

        {mobileTab === "voice" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {/* Hero Glove-Friendly Voice Controls */}
            <section className="card">
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div
                  className={`orb ${
                    interruptedFlash
                      ? "interrupted"
                      : agentSpeaking
                      ? "speaking"
                      : agentThinking
                      ? "thinking"
                      : micActive
                      ? "listening"
                      : ""
                  }`}
                >
                  {micActive ? <Mic size={28} color="#10b981" /> : <MicOff size={24} color="#64748b" />}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontWeight: 700, fontSize: "0.95rem" }}>
                    {interruptedFlash
                      ? s.listeningToYou
                      : agentSpeaking
                      ? s.speakingInterrupt
                      : agentThinking
                      ? friendlyToolLabel(activeTool)
                      : micActive
                      ? s.listeningHandsFree
                      : s.tapToStart}
                  </div>
                  <div className="small-muted" style={{ marginTop: 2 }}>
                    {activeTool
                      ? friendlyToolLabel(activeTool)
                      : `${s.noiseFilter}: ${noisyMicFilter ? "ON" : "OFF"}`}
                  </div>
                  <div className="meter-bar" style={{ marginTop: 8 }}>
                    <div className="meter-fill" style={{ width: `${micRms}%` }} />
                  </div>
                </div>
              </div>

              {/* Hands-Free vs Push-to-Talk Mode Switch (for >90 dB impulse noise zones) */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
                <button
                  type="button"
                  className={`btn ${!pttMode ? "btn-emerald" : ""}`}
                  style={{ minHeight: 40, justifyContent: "center", fontSize: "0.78rem" }}
                  onClick={() => togglePttMode(false)}
                >
                  Hands-Free
                </button>
                <button
                  type="button"
                  className={`btn ${pttMode ? "btn-amber" : ""}`}
                  style={{ minHeight: 40, justifyContent: "center", fontSize: "0.78rem" }}
                  onClick={() => togglePttMode(true)}
                >
                  Push-to-Talk (&gt;90 dB)
                </button>
              </div>

              {!connected ? (
                <button className="btn btn-primary hero-mic-btn" onClick={() => void connectAndStartMic(false)}>
                  <Mic size={20} /> {s.startVoice}
                </button>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {pttMode && (
                    <button
                      type="button"
                      className={`btn hero-mic-btn ${pttPressed ? "btn-emerald" : "btn-primary"}`}
                      style={{ minHeight: 68, touchAction: "none", userSelect: "none" }}
                      onPointerDown={handlePttStart}
                      onPointerUp={handlePttEnd}
                      onPointerLeave={handlePttEnd}
                      onPointerCancel={handlePttEnd}
                    >
                      <Mic size={22} /> {pttPressed ? "Release to Send..." : "Hold to Talk"}
                    </button>
                  )}
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <button className="btn btn-danger mobile-big-btn" onClick={disconnectSession}>
                      <MicOff size={18} /> {s.stopVoice}
                    </button>
                    <button
                      className="btn btn-amber mobile-big-btn"
                      onClick={() => {
                        const flushMs = playerRef.current?.flush() ?? 0;
                        setLastFlushMs(flushMs);
                        setBargeInCount((c) => c + 1);
                      }}
                    >
                      <VolumeX size={18} /> {s.stopTalking}
                    </button>
                  </div>
                </div>
              )}

              {/* Inline Pending Confirmations (immediate glove-friendly tap!) */}
              {pendingActions.length > 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {pendingActions.length >= 2 && (
                    <button
                      className="btn btn-emerald mobile-big-btn"
                      style={{ width: "100%" }}
                      onClick={handleConfirmAllPending}
                    >
                      <ShieldCheck size={17} /> {s.confirmBtn} All ({pendingActions.length})
                    </button>
                  )}
                  {pendingActions.map((pa) => {
                    const needsLotoWarning = pa.tool_name === "create_work_order" && !pa.args?.loto_verified;
                    return (
                      <div
                        key={pa.pending_id}
                        className="row-card"
                        style={{
                          borderColor: "rgba(245,158,11,0.7)",
                          background: "rgba(245,158,11,0.14)",
                          display: "flex",
                          flexDirection: "column",
                          gap: 8,
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <span className="mono" style={{ fontWeight: 700, color: "#fcd34d" }}>
                            {s.confirmAction}
                          </span>
                          <span className="pill warn mono">
                            <Clock size={11} /> {pa.remaining_sec}s
                          </span>
                        </div>
                        <div style={{ fontSize: "0.86rem", fontWeight: 600, color: "#fef3c7" }}>
                          {pa.read_back_summary}
                        </div>
                        {needsLotoWarning && (
                          <div
                            style={{
                              display: "flex",
                              alignItems: "center",
                              gap: 7,
                              padding: "7px 10px",
                              borderRadius: 8,
                              background: "rgba(245,158,11,0.22)",
                              border: "1px solid rgba(251,191,36,0.65)",
                              color: "#fde68a",
                              fontSize: "0.78rem",
                              fontWeight: 600,
                            }}
                          >
                            <AlertTriangle size={15} color="#fbbf24" style={{ flexShrink: 0 }} />
                            <span>LOTO Safety: Confirm zero-energy lockout (SOP-LOTO-001) before servicing.</span>
                          </div>
                        )}
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                          <button
                            className="btn btn-emerald mobile-big-btn"
                            onClick={() => handleConfirmPending(pa.pending_id)}
                          >
                            <ShieldCheck size={16} /> {s.confirmBtn}
                          </button>
                          <button
                            className="btn btn-danger mobile-big-btn"
                            onClick={() => handleCancelPending(pa.pending_id)}
                          >
                            <XCircle size={16} /> {s.cancelBtn}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Live Transcript & Quick Input */}
            <section className="card">
              <div className="card-header">
                <h2 className="card-title">{s.conversationTitle}</h2>
                {citations.length > 0 && (
                  <button
                    type="button"
                    className="pill info"
                    style={{ cursor: "pointer", minHeight: 34, padding: "4px 10px" }}
                    onClick={() => setMobileTab("actions")}
                    title="View cited manuals & past tickets"
                  >
                    {citations.length} {s.manualsCount} &rarr;
                  </button>
                )}
              </div>

              <div className="mobile-transcript-box">
                {transcripts.length === 0 && !agentThinking ? (
                  <div className="small-muted">
                    Speak in Hinglish, Hindi, Marathi, Tanglish, or English—or tap a quick prompt below.
                  </div>
                ) : (
                  transcripts.map((t) => (
                    <div key={t.id} className={`bubble ${t.role}`}>
                      <div className="bubble-role">
                        {t.role === "user" ? "You" : t.role === "assistant" ? "VPedia FloorOps" : "Activity"} &bull;{" "}
                        {t.timestamp}
                      </div>
                      <div style={{ whiteSpace: "pre-line" }}>{t.text}</div>
                      {t.sourceChips && t.sourceChips.length > 0 && (
                        <div className="chips" style={{ marginTop: 8 }}>
                          {t.sourceChips.map((docId) => (
                            <button
                              type="button"
                              key={docId}
                              className="pill info mono"
                              style={{ fontSize: "0.7rem", padding: "4px 9px", cursor: "pointer" }}
                              onClick={() => setMobileTab("actions")}
                            >
                              {docId}
                            </button>
                          ))}
                        </div>
                      )}
                      {t.showStartVoiceCta && !connected && (
                        <button
                          type="button"
                          className="btn btn-primary"
                          style={{ marginTop: 10, width: "100%", minHeight: 48, justifyContent: "center" }}
                          onClick={() => void connectAndStartMic(false)}
                        >
                          <Mic size={16} /> {s.startVoiceCta}
                        </button>
                      )}
                    </div>
                  ))
                )}
                {agentThinking && (
                  <div className="thinking-bubble" role="status" aria-live="polite">
                    <span className="thinking-dots">
                      <span />
                      <span />
                      <span />
                    </span>
                    <span>{friendlyToolLabel(activeTool)}</span>
                  </div>
                )}
                <div ref={transcriptEndRef} />
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  sendLiveText(textInput);
                }}
                style={{ display: "flex", gap: 8, alignItems: "stretch" }}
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
                  className="btn mobile-touch-btn"
                  aria-label="Snap fault photo"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Camera size={18} />
                  <span>{s.snapBtn}</span>
                </button>
                <input
                  type="text"
                  className="mobile-input"
                  value={textInput}
                  onChange={(e) => setTextInput(e.target.value)}
                  placeholder={s.inputPlaceholder}
                  style={{ flex: 1, minWidth: 0 }}
                />
                <button
                  type="submit"
                  className="btn btn-primary mobile-touch-btn"
                  aria-label="Send message"
                >
                  <Send size={17} />
                  <span>{s.sendBtn}</span>
                </button>
              </form>

              {snapshotPreview && (
                <div className="row-card" style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <img
                    src={snapshotPreview}
                    alt="Fault snapshot"
                    style={{ width: 56, height: 42, objectFit: "cover", borderRadius: 6 }}
                  />
                  <span className="small-muted" style={{ flex: 1 }}>
                    Snapshot {connected ? "sent to FloorOps" : "ready to send"}
                  </span>
                  <button
                    className="btn mobile-touch-btn"
                    style={{ minHeight: 44 }}
                    onClick={() => setSnapshotPreview(null)}
                  >
                    Clear
                  </button>
                </div>
              )}

              <div className="chips">
                {SAMPLE_PROMPTS.slice(0, 5).map((p) => (
                  <button key={p.label} className="mobile-chip-btn" onClick={() => sendLiveText(p.text)}>
                    {p.label}
                  </button>
                ))}
              </div>
            </section>
          </div>
        )}

        {mobileTab === "actions" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <CitationPanel
              mode="worker"
              strings={s}
              understanding={understanding}
              sources={citations}
              ragMs={lastRagMs}
              actions={actions}
              pendingActions={pendingActions}
              onConfirmPending={handleConfirmPending}
              onConfirmAllPending={handleConfirmAllPending}
              onCancelPending={handleCancelPending}
            />
            <section className="card">
              <div className="card-header">
                <h2 className="card-title">{s.shiftHandover}</h2>
                {latestBrief && <span className="pill ok mono">{latestBrief.brief_id}</span>}
              </div>
              <button className="btn btn-emerald mobile-big-btn" style={{ width: "100%" }} onClick={handleGenerateHandover}>
                {s.createHandoverBtn}
              </button>
              {latestBrief && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div
                    className="row-card"
                    style={{
                      background: "#09111f",
                      whiteSpace: "pre-wrap",
                      fontSize: "0.82rem",
                      lineHeight: 1.5,
                      color: "#e2e8f0",
                    }}
                  >
                    {latestBrief.markdown_body}
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                    <button type="button" className="btn mobile-touch-btn" onClick={handleCopyBrief}>
                      <Copy size={16} />
                      <span>{briefCopied ? "Copied ✓" : "Copy"}</span>
                    </button>
                    <button type="button" className="btn btn-primary mobile-touch-btn" onClick={handleShareBrief}>
                      <Share2 size={16} />
                      <span>Share</span>
                    </button>
                    <button
                      type="button"
                      className={`btn mobile-touch-btn ${briefSpeaking ? "btn-amber" : ""}`}
                      onClick={handleToggleReadBrief}
                    >
                      {briefSpeaking ? <VolumeX size={16} /> : <Volume2 size={16} />}
                      <span>{briefSpeaking ? "Stop" : "Read"}</span>
                    </button>
                  </div>
                </div>
              )}
            </section>
          </div>
        )}

        {mobileTab === "status" && (
          <MyStatusPanel
            state={plantState}
            selectedTech={selectedTech}
            onSelectTech={setSelectedTech}
            onAskVoice={handleAskVoiceFromStatus}
          />
        )}

        {mobileTab === "test_device" && (
          <DevicePlacementTest
            noisyMicFilter={noisyMicFilter}
            onToggleFilter={() => setNoisyMicFilter((v) => !v)}
            connected={connected}
            idleCountdownSec={idleCountdownSec}
            onRunIdleFtrTest={handleRunIdleFtrTest}
          />
        )}

        {/* Fixed 4-Tab Mobile Bottom Navigation */}
        <nav className="mobile-bottom-nav" aria-label="FloorOps Mobile Navigation">
          <button
            className={`mobile-tab-btn ${mobileTab === "voice" ? "active" : ""}`}
            onClick={() => setMobileTab("voice")}
          >
            <Mic size={20} />
            <span>{s.tabVoice}</span>
          </button>
          <button
            className={`mobile-tab-btn ${mobileTab === "actions" ? "active" : ""}`}
            onClick={() => setMobileTab("actions")}
          >
            <ClipboardCheck size={20} />
            <span>{s.tabActions}</span>
            {pendingActions.length > 0 && <span className="nav-badge">{pendingActions.length}</span>}
          </button>
          <button
            className={`mobile-tab-btn ${mobileTab === "status" ? "active" : ""}`}
            onClick={() => setMobileTab("status")}
          >
            <Activity size={20} />
            <span>{s.tabStatus}</span>
            {activeAlarmCount > 0 && <span className="nav-badge err">{activeAlarmCount}</span>}
          </button>
          <button
            className={`mobile-tab-btn ${mobileTab === "test_device" ? "active" : ""}`}
            onClick={() => setMobileTab("test_device")}
          >
            <Waves size={20} />
            <span>{s.tabTestDevice}</span>
          </button>
        </nav>
      </div>
    );
  }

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
          <button
            className="btn btn-primary"
            onClick={() => setViewMode("mobile")}
            title="Switch to Mobile Technician View (4 Tabs + Device Placement Test)"
          >
            <Smartphone size={14} /> Mobile View
          </button>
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
                  : agentThinking
                  ? "thinking"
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
                    : agentThinking
                    ? friendlyToolLabel(activeTool)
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
                  <button className="btn btn-primary" onClick={() => void connectAndStartMic(false)}>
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
            {transcripts.length === 0 && !agentThinking ? (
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
                  <div style={{ whiteSpace: "pre-line" }}>{t.text}</div>
                  {t.sourceChips && t.sourceChips.length > 0 && (
                    <div className="chips" style={{ marginTop: 6 }}>
                      {t.sourceChips.map((docId) => (
                        <span key={docId} className="pill info mono" style={{ fontSize: "0.68rem", padding: "2px 7px" }}>
                          {docId}
                        </span>
                      ))}
                    </div>
                  )}
                  {t.showStartVoiceCta && !connected && (
                    <button
                      type="button"
                      className="btn btn-primary"
                      style={{ marginTop: 8 }}
                      onClick={() => void connectAndStartMic(false)}
                    >
                      <Mic size={14} /> Start Voice for Spoken Steps &amp; Actions
                    </button>
                  )}
                </div>
              ))
            )}
            {agentThinking && (
              <div className="thinking-bubble" role="status" aria-live="polite">
                <span className="thinking-dots">
                  <span />
                  <span />
                  <span />
                </span>
                <span>{friendlyToolLabel(activeTool)}</span>
              </div>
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
                  ? "Type a Hinglish or English question into the live session..."
                  : "Ask a machine question (searches SOPs immediately) or start Voice..."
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
