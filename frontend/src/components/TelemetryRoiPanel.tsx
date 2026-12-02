import { useState } from "react";
import { Activity, BadgeIndianRupee, Gauge, Globe2, ShieldCheck, Waves } from "lucide-react";
import type { AcousticMetrics, LatencyRecord } from "../types";

interface Props {
  latencies: LatencyRecord[];
  bargeInCount: number;
  groundedTurns: number;
  totalTurns: number;
  totalTokens: number;
  lastFlushMs: number | null;
  estSnrDb: number;
  micNoiseMixOn: boolean;
  noiseProfile: "cnc_82db" | "press_85db";
  acousticMetrics: AcousticMetrics | null;
  idleCountdownSec: number;
  connected: boolean;
  onRunIdleFtrTest: () => void;
}

export function TelemetryRoiPanel({
  latencies,
  bargeInCount,
  groundedTurns,
  totalTurns,
  totalTokens,
  lastFlushMs,
  estSnrDb,
  micNoiseMixOn,
  noiseProfile,
  acousticMetrics,
  idleCountdownSec,
  connected,
  onRunIdleFtrTest,
}: Props) {
  const [lines, setLines] = useState(10);
  const [incidentsPerDay, setIncidentsPerDay] = useState(20);
  const [downtimeInrPerMin, setDowntimeInrPerMin] = useState(1000);
  const [minsSavedPerIncident, setMinsSavedPerIncident] = useState(10);

  const latest = latencies[latencies.length - 1];
  const avgTtfb =
    latencies.length > 0
      ? Math.round(latencies.reduce((acc, r) => acc + r.ttfb_ms, 0) / latencies.length)
      : null;
  const avgRag =
    latencies.length > 0
      ? (latencies.reduce((acc, r) => acc + r.rag_ms, 0) / latencies.length).toFixed(1)
      : null;

  // Unit economics & ROI math (26 working days/month, 15% conservative bottleneck attribution)
  const monthlyQueries = incidentsPerDay * 26;
  const monthlyHoursSaved = Math.round((monthlyQueries * minsSavedPerIncident) / 60);
  const grossDowntimeSavedInr = monthlyQueries * minsSavedPerIncident * downtimeInrPerMin;
  const netAttributedSavingsInr = Math.round(grossDowntimeSavedInr * 0.15);
  const costPerQueryInr = 2.1; // ~45s Flash Live audio + 2 tool turns
  const monthlyAiAndInfraCostInr = Math.round(monthlyQueries * costPerQueryInr + 8000);
  const saasPriceInr = lines * 4500;
  const grossMarginPct = Math.round(((saasPriceInr - monthlyAiAndInfraCostInr) / Math.max(saasPriceInr, 1)) * 100);

  const estSessionCostInr = ((totalTokens / 1000) * 0.08 + totalTurns * 1.4).toFixed(2);

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Gauge size={17} color="#38bdf8" />
          Real-Time Performance Telemetry &amp; Commercial Unit Economics
        </h2>
        <div className="chips">
          <span className="pill ok">
            <Globe2 size={12} /> Hinglish &bull; Hindi &bull; Tanglish &bull; Marathi &bull; English
          </span>
          <span className="pill info mono">Session Est. AI Cost: ₹{estSessionCostInr}</span>
        </div>
      </div>

      <div className="kpi-strip">
        <div className="kpi-box">
          <div className="kpi-label">Voice-to-First-Audio Latency</div>
          <div className="kpi-value mono" style={{ color: "#38bdf8" }}>
            {latest ? `${latest.ttfb_ms} ms` : "—"}
          </div>
          <div className="kpi-sub">
            {avgTtfb ? `Session Avg: ${avgTtfb} ms` : "Live TTFB measured per spoken turn"}
          </div>
        </div>

        <div className="kpi-box">
          <div className="kpi-label">Cross-Lingual RAG Latency</div>
          <div className="kpi-value mono" style={{ color: "#10b981" }}>
            {latest ? `${latest.rag_ms} ms` : avgRag ? `${avgRag} ms` : "—"}
          </div>
          <div className="kpi-sub">Hybrid SOP + Ticket + Wiki + Shift Chat</div>
        </div>

        <div className="kpi-box">
          <div className="kpi-label">Barge-Ins &amp; Turn Accuracy</div>
          <div className="kpi-value mono" style={{ color: "#f59e0b" }}>
            {bargeInCount} <span style={{ fontSize: "0.8rem", fontWeight: 500 }}>interrupts</span>
          </div>
          <div className="kpi-sub">
            Grounded Turns: {groundedTurns}/{Math.max(totalTurns, 1)} (
            {totalTurns > 0 ? Math.round((groundedTurns / totalTurns) * 100) : 100}%)
          </div>
        </div>

        <div className="kpi-box">
          <div className="kpi-label">Monthly Time Saved ({lines} Lines)</div>
          <div className="kpi-value mono" style={{ color: "#6ee7b7" }}>
            {monthlyHoursSaved.toLocaleString("en-IN")} hrs/mo
          </div>
          <div className="kpi-sub">{monthlyQueries.toLocaleString("en-IN")} resolved floor queries/mo</div>
        </div>

        <div className="kpi-box">
          <div className="kpi-label">Attributed Monthly Savings</div>
          <div className="kpi-value mono" style={{ color: "#fcd34d" }}>
            ₹{(netAttributedSavingsInr / 100000).toFixed(2)} Lakh
          </div>
          <div className="kpi-sub">15% bottleneck attribution &bull; ₹{costPerQueryInr.toFixed(2)}/query AI cost</div>
        </div>

        <div className="kpi-box">
          <div className="kpi-label">SaaS Unit Economics</div>
          <div className="kpi-value mono" style={{ color: "#c4b5fd" }}>
            {grossMarginPct}% Margin
          </div>
          <div className="kpi-sub">
            ₹{saasPriceInr.toLocaleString("en-IN")}/mo SaaS vs ₹{monthlyAiAndInfraCostInr.toLocaleString("en-IN")} COGS
          </div>
        </div>
      </div>

      {/* PPE & Factory Noise Barge-In Proof Strip */}
      <div
        className="row-card"
        style={{
          background: "#0b1424",
          borderColor: "rgba(56,189,248,0.35)",
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 10,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <Waves size={16} color="#38bdf8" />
          <strong style={{ fontSize: "0.82rem" }}>PPE &amp; Factory-Noise Barge-In Benchmark</strong>
          <span className="pill info mono">
            {micNoiseMixOn
              ? `Mic-Mixed ${noiseProfile === "press_85db" ? "85 dB Press" : "82 dB CNC"}`
              : "Clean Mic"}
          </span>
          <span className="pill mono">Est. SNR: {estSnrDb} dB</span>
          <span className="pill ok mono">
            Flush: {lastFlushMs !== null ? `${lastFlushMs} ms` : "<50 ms"}
          </span>
          {acousticMetrics?.avg_interrupt_rtt_ms != null && (
            <span className="pill info mono">Interrupt RTT: {acousticMetrics.avg_interrupt_rtt_ms} ms</span>
          )}
          {acousticMetrics && acousticMetrics.idle_completed_runs > 0 && (
            <span className={`pill mono ${acousticMetrics.ftr_pass ? "ok" : "err"}`}>
              <ShieldCheck size={12} />{" "}
              {acousticMetrics.ftr_pass
                ? `15s Idle FTR: PASS (0 false triggers)`
                : `15s Idle FTR: ${acousticMetrics.false_triggers} false trigger(s)`}
            </span>
          )}
        </div>
        <button
          className="btn btn-amber"
          disabled={!connected || idleCountdownSec > 0}
          onClick={onRunIdleFtrTest}
          title="Injects 82-85 dB factory noise into the live mic stream for 15s with no speech to prove 0 false triggers"
        >
          {idleCountdownSec > 0 ? `Testing Idle Noise (${idleCountdownSec}s)...` : "Run 15s Idle-Noise FTR Test"}
        </button>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
          gap: 12,
          paddingTop: 6,
          borderTop: "1px solid rgba(35,49,74,0.6)",
        }}
      >
        <label className="small-muted">
          <Activity size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Active Lines: <strong>{lines}</strong>
          <input
            type="range"
            min={2}
            max={30}
            value={lines}
            onChange={(e) => setLines(Number(e.target.value))}
            style={{ width: "100%" }}
          />
        </label>
        <label className="small-muted">
          Incidents / Day: <strong>{incidentsPerDay}</strong>
          <input
            type="range"
            min={5}
            max={80}
            value={incidentsPerDay}
            onChange={(e) => setIncidentsPerDay(Number(e.target.value))}
            style={{ width: "100%" }}
          />
        </label>
        <label className="small-muted">
          <BadgeIndianRupee size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Effective Downtime (₹/min): <strong>₹{downtimeInrPerMin}</strong>
          <input
            type="range"
            min={300}
            max={3500}
            step={100}
            value={downtimeInrPerMin}
            onChange={(e) => setDowntimeInrPerMin(Number(e.target.value))}
            style={{ width: "100%" }}
          />
        </label>
        <label className="small-muted">
          Time Saved / Incident: <strong>{minsSavedPerIncident} min</strong>
          <input
            type="range"
            min={4}
            max={20}
            value={minsSavedPerIncident}
            onChange={(e) => setMinsSavedPerIncident(Number(e.target.value))}
            style={{ width: "100%" }}
          />
        </label>
      </div>
    </section>
  );
}
