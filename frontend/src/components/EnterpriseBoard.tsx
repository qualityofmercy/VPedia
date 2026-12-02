import { useState } from "react";
import {
  AlertTriangle,
  Boxes,
  ClipboardList,
  Copy,
  Download,
  Factory,
  Lightbulb,
  Wrench,
} from "lucide-react";
import type { PlantState } from "../types";

interface Props {
  state: PlantState | null;
  onGenerateHandover: () => void;
}

type TabKey = "machines" | "work_orders" | "inventory" | "insights";

export function EnterpriseBoard({ state, onGenerateHandover }: Props) {
  const [tab, setTab] = useState<TabKey>("work_orders");
  const [copied, setCopied] = useState(false);

  if (!state) {
    return (
      <section className="card">
        <div className="small-muted">Loading enterprise systems...</div>
      </section>
    );
  }

  const latestBrief = state.shift_briefs[0];

  const handleCopyBrief = async () => {
    if (!latestBrief) return;
    await navigator.clipboard.writeText(latestBrief.markdown_body);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownloadBrief = () => {
    if (!latestBrief) return;
    const blob = new Blob([latestBrief.markdown_body], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${latestBrief.brief_id}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Factory size={17} color="#f59e0b" />
          Connected Enterprise Systems
        </h2>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <span className={`pill mono ${state.connector_mode === "live_rest" ? "ok" : "info"}`}>
            {state.connector_mode === "live_rest" ? "Live CMMS REST" : "Local SQLite"}
          </span>
          <span className="pill warn mono">{state.plant_meta.shift_current}</span>
        </div>
      </div>

      {(state.supervisor_escalations.length > 0 || state.quality_holds.length > 0) && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {state.supervisor_escalations.map((esc) => (
            <div
              key={esc.escalation_id}
              className="row-card"
              style={{ borderColor: "rgba(244,63,94,0.55)", background: "rgba(244,63,94,0.12)" }}
            >
              <strong style={{ color: "#fda4af" }}>
                ESCALATION {esc.escalation_id} &bull; {esc.machine_id} (₹{esc.downtime_burn_rate_inr_min}/min)
              </strong>
              <div className="small-muted" style={{ color: "#fecdd3", marginTop: 2 }}>
                {esc.reason}
              </div>
            </div>
          ))}
          {state.quality_holds.map((qh) => (
            <div
              key={qh.hold_id}
              className="row-card"
              style={{ borderColor: "rgba(245,158,11,0.55)", background: "rgba(245,158,11,0.12)" }}
            >
              <strong style={{ color: "#fcd34d" }}>
                QA HOLD {qh.hold_id} &bull; {qh.machine_id} ({qh.batch_ref})
              </strong>
              <div className="small-muted" style={{ color: "#fde68a", marginTop: 2 }}>
                {qh.reason}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="tabs">
        <button className={`tab ${tab === "work_orders" ? "active" : ""}`} onClick={() => setTab("work_orders")}>
          <ClipboardList size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />
          CMMS Orders ({state.work_orders.length})
        </button>
        <button className={`tab ${tab === "inventory" ? "active" : ""}`} onClick={() => setTab("inventory")}>
          <Boxes size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Spares ({state.spare_parts.length})
          {state.low_stock_alerts.length > 0 && ` • ${state.low_stock_alerts.length} Low`}
        </button>
        <button className={`tab ${tab === "machines" ? "active" : ""}`} onClick={() => setTab("machines")}>
          <Wrench size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Machines ({state.machines.length})
        </button>
        <button className={`tab ${tab === "insights" ? "active" : ""}`} onClick={() => setTab("insights")}>
          <Lightbulb size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Tribal KB &amp; Brief ({state.shift_insights.length})
        </button>
      </div>

      {tab === "work_orders" && (
        <div className="table-list">
          {state.work_orders.map((wo) => (
            <div key={wo.work_order_id} className="row-card">
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                <div>
                  <span className="mono" style={{ fontWeight: 700, color: "#7dd3fc" }}>
                    {wo.work_order_id}
                  </span>
                  {wo.external_id && (
                    <span className="small-muted mono" style={{ marginLeft: 6 }}>
                      ({wo.external_id})
                    </span>
                  )}
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  {wo.sync_metadata?.http_status && (
                    <span className="pill ok mono" style={{ fontSize: "0.66rem" }}>
                      HTTP {wo.sync_metadata.http_status} &bull; {wo.sync_metadata.sync_latency_ms}ms
                    </span>
                  )}
                  <span className={`pill ${wo.priority === "HIGH" || wo.priority === "CRITICAL" ? "err" : "info"}`}>
                    {wo.priority}
                  </span>
                  <span className={`pill ${wo.status === "COMPLETED" ? "ok" : "warn"}`}>{wo.status}</span>
                </div>
              </div>
              <div style={{ fontWeight: 600, marginTop: 4 }}>{wo.title}</div>
              <div className="small-muted" style={{ marginTop: 4 }}>
                Machine: <span className="mono">{wo.machine_id}</span> &bull; Assignee: <strong>{wo.assigned_to}</strong>
                {wo.loto_verified && (
                  <span className="pill ok" style={{ marginLeft: 6, padding: "1px 6px", fontSize: "0.66rem" }}>
                    LOTO Verified
                  </span>
                )}
                {wo.downtime_minutes != null && (
                  <span className="pill info mono" style={{ marginLeft: 6, padding: "1px 6px", fontSize: "0.66rem" }}>
                    MTTR {wo.downtime_minutes}m
                  </span>
                )}
              </div>
              {wo.resolution_notes && (
                <div className="small-muted" style={{ marginTop: 3, color: "#6ee7b7" }}>
                  Fix: {wo.resolution_notes}
                </div>
              )}
              {wo.cited_sources.length > 0 && (
                <div className="chips" style={{ marginTop: 6 }}>
                  {wo.cited_sources.map((s) => (
                    <span key={s} className="pill mono" style={{ fontSize: "0.68rem", padding: "2px 6px" }}>
                      {s}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "inventory" && (
        <div className="table-list">
          {state.spare_parts.map((part) => (
            <div key={part.part_id} className="row-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                <div>
                  <span className="mono" style={{ fontWeight: 700, color: "#7dd3fc" }}>
                    {part.part_id}
                  </span>{" "}
                  <span style={{ fontWeight: 600 }}>{part.name}</span>
                </div>
                <span className={`pill mono ${part.low_stock ? "err" : "ok"}`}>
                  Qty: {part.qty_available}
                  {part.low_stock ? " (REORDER)" : ""}
                </span>
              </div>
              <div className="small-muted" style={{ marginTop: 4 }}>
                {part.warehouse} &bull; {part.bin_location} &bull; ₹{part.unit_cost_inr.toLocaleString("en-IN")} &bull;
                Fits: {part.compatible_machines.join(", ")}
              </div>
            </div>
          ))}
          {state.purchase_requisitions.map((pr) => (
            <div key={pr.req_id} className="row-card" style={{ borderColor: "rgba(56,189,248,0.45)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className="mono" style={{ fontWeight: 700, color: "#7dd3fc" }}>
                  {pr.req_id} &bull; {pr.quantity}x {pr.part_id}
                </span>
                <span className="pill info">{pr.status}</span>
              </div>
              <div className="small-muted" style={{ marginTop: 3 }}>
                {pr.reason} &bull; Est. ₹{pr.estimated_cost_inr.toLocaleString("en-IN")} &bull; Lead: {pr.lead_time_days}d
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "machines" && (
        <div className="table-list">
          {state.machines.map((m) => (
            <div key={m.machine_id} className="row-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <span className="mono" style={{ fontWeight: 700, color: "#7dd3fc" }}>
                    {m.machine_id}
                  </span>{" "}
                  <strong>{m.name}</strong>
                </div>
                <span
                  className={`pill ${
                    m.status === "RUNNING" ? "ok" : m.status === "ALARM" ? "err" : "warn"
                  }`}
                >
                  {m.status}
                </span>
              </div>
              <div className="small-muted" style={{ marginTop: 4 }}>
                {m.line} &bull; Downtime Cost: <strong>₹{m.downtime_cost_per_min_inr}/min</strong>
              </div>
              {m.active_alarm && (
                <div style={{ marginTop: 5, fontSize: "0.76rem", color: "#fda4af", display: "flex", gap: 5 }}>
                  <AlertTriangle size={14} />
                  <span>
                    <strong className="mono">{m.active_alarm}</strong>: {m.alarm_summary}
                  </span>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "insights" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span className="small-muted">Live Tribal Knowledge &amp; Shareable Shift Handover</span>
            <button className="btn btn-emerald" onClick={onGenerateHandover}>
              Generate Handover Brief
            </button>
          </div>
          <div className="table-list" style={{ maxHeight: 190 }}>
            {state.shift_insights.map((ins) => (
              <div key={ins.insight_id} className="row-card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="mono" style={{ fontWeight: 700, color: "#fda4af" }}>
                    {ins.insight_id}
                  </span>
                  <span className="pill ok" style={{ fontSize: "0.68rem" }}>
                    {ins.language_origin} &bull; {ins.status}
                  </span>
                </div>
                <div style={{ fontWeight: 600, marginTop: 3 }}>{ins.title}</div>
                <div className="small-muted" style={{ marginTop: 3 }}>
                  {ins.observation}
                </div>
              </div>
            ))}
          </div>

          {latestBrief && (
            <div className="row-card" style={{ background: "#09101c" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                <strong className="mono" style={{ fontSize: "0.78rem" }}>
                  {latestBrief.brief_id} ({latestBrief.shift_name})
                </strong>
                <div style={{ display: "flex", gap: 6 }}>
                  <button className="btn" style={{ padding: "4px 8px", fontSize: "0.72rem" }} onClick={handleCopyBrief}>
                    <Copy size={12} /> {copied ? "Copied!" : "Copy"}
                  </button>
                  <button className="btn" style={{ padding: "4px 8px", fontSize: "0.72rem" }} onClick={handleDownloadBrief}>
                    <Download size={12} /> .md
                  </button>
                </div>
              </div>
              <pre
                style={{
                  margin: 0,
                  whiteSpace: "pre-wrap",
                  fontSize: "0.72rem",
                  color: "#cbd5e1",
                  maxHeight: 150,
                  overflowY: "auto",
                }}
              >
                {latestBrief.markdown_body}
              </pre>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
