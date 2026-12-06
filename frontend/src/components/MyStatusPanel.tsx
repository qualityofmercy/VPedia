import { AlertTriangle, Boxes, CheckCircle2, ClipboardList, Mic, ShieldAlert, UserCheck, Wrench } from "lucide-react";
import type { PlantState } from "../types";

interface Props {
  state: PlantState | null;
  selectedTech: string;
  onSelectTech: (techName: string) => void;
  onAskVoice?: (prompt: string) => void;
}

export function MyStatusPanel({ state, selectedTech, onSelectTech, onAskVoice }: Props) {
  if (!state) {
    return (
      <section className="card">
        <div className="small-muted">Loading assigned plant machinery...</div>
      </section>
    );
  }

  const activeTechObj = state.technicians.find((t) => t.name === selectedTech) ?? null;
  const lineFilter = activeTechObj ? activeTechObj.assigned_line.toLowerCase() : "";

  const myMachines = activeTechObj
    ? state.machines.filter((m) => m.line.toLowerCase().includes(lineFilter))
    : state.machines;
  const myMachineIds = new Set(myMachines.map((m) => m.machine_id));

  const myWorkOrders = activeTechObj
    ? state.work_orders.filter(
        (w) => w.assigned_to === activeTechObj.name || myMachineIds.has(w.machine_id)
      )
    : state.work_orders;

  const myEscalations = state.supervisor_escalations.filter(
    (e) => !activeTechObj || myMachineIds.has(e.machine_id)
  );
  const myQaHolds = state.quality_holds.filter((q) => !activeTechObj || myMachineIds.has(q.machine_id));

  const mySpares = activeTechObj
    ? state.spare_parts.filter((p) => p.compatible_machines.some((mid) => myMachineIds.has(mid)))
    : state.spare_parts;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {/* Operator Role Switcher */}
      <section className="card">
        <div className="card-header" style={{ flexWrap: "wrap" }}>
          <h2 className="card-title">
            <UserCheck size={17} color="#10b981" />
            My Floor Responsibility
          </h2>
          <span className="pill warn mono" style={{ whiteSpace: "nowrap" }}>
            {state.plant_meta.shift_current.split("(")[0].trim()}
          </span>
        </div>

        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <label className="small-muted" htmlFor="tech-select">
            Technician:
          </label>
          <select
            id="tech-select"
            value={selectedTech}
            onChange={(e) => onSelectTech(e.target.value)}
            style={{ flex: 1, minWidth: 200 }}
          >
            <option value="ALL">All Plant Lines (Supervisor View)</option>
            {state.technicians.map((t) => (
              <option key={t.tech_id} value={t.name}>
                {t.name} — {t.assigned_line} ({t.shift} • {t.status})
              </option>
            ))}
          </select>
        </div>

        {activeTechObj && (
          <div className="small-muted">
            Role: <strong>{activeTechObj.role}</strong> &bull; Languages: {activeTechObj.languages.join(", ")}
          </div>
        )}
      </section>

      {/* Active Escalations & QA Holds */}
      {(myEscalations.length > 0 || myQaHolds.length > 0) && (
        <section className="card" style={{ borderColor: "rgba(244,63,94,0.5)" }}>
          <div className="card-header">
            <h3 className="card-title">
              <ShieldAlert size={16} color="#f43f5e" />
              Urgent Alerts ({myEscalations.length + myQaHolds.length})
            </h3>
          </div>
          {myEscalations.map((esc) => (
            <div key={esc.escalation_id} className="row-card" style={{ borderColor: "rgba(244,63,94,0.55)" }}>
              <strong style={{ color: "#fda4af" }}>
                ESCALATION {esc.escalation_id} &bull; {esc.machine_id} (₹{esc.downtime_burn_rate_inr_min}/min)
              </strong>
              <div className="small-muted">{esc.reason}</div>
            </div>
          ))}
          {myQaHolds.map((qh) => (
            <div key={qh.hold_id} className="row-card" style={{ borderColor: "rgba(245,158,11,0.55)" }}>
              <strong style={{ color: "#fcd34d" }}>
                QA HOLD {qh.hold_id} &bull; {qh.machine_id} ({qh.batch_ref})
              </strong>
              <div className="small-muted">{qh.reason}</div>
            </div>
          ))}
        </section>
      )}

      {/* Assigned Machinery */}
      <section className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Wrench size={16} color="#38bdf8" />
            Directly Responsible Machinery ({myMachines.length})
          </h3>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {myMachines.map((m) => (
            <div key={m.machine_id} className="row-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <div style={{ minWidth: 0 }}>
                  <span className="mono" style={{ fontWeight: 700, color: "#7dd3fc" }}>
                    {m.machine_id}
                  </span>{" "}
                  <strong>{m.name}</strong>
                </div>
                <span
                  className={`pill ${
                    m.status === "RUNNING" ? "ok" : m.status === "ALARM" || m.status === "ESCALATED" ? "err" : "warn"
                  }`}
                  style={{ whiteSpace: "nowrap", flexShrink: 0 }}
                >
                  {m.status}
                </span>
              </div>
              <div className="small-muted" style={{ marginTop: 4 }}>
                {m.line} &bull; Last Serviced: {m.last_serviced}
              </div>
              {m.active_alarm && (
                <div style={{ marginTop: 6, fontSize: "0.82rem", color: "#fda4af", display: "flex", gap: 6 }}>
                  <AlertTriangle size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                  <span>
                    <strong className="mono">{m.active_alarm}</strong>: {m.alarm_summary}
                  </span>
                </div>
              )}
              {onAskVoice && (m.active_alarm || m.status !== "RUNNING") && (
                <button
                  type="button"
                  className="btn btn-primary mobile-touch-btn"
                  style={{ marginTop: 8, width: "100%" }}
                  onClick={() =>
                    onAskVoice(
                      `${m.machine_id} mein ${m.active_alarm ?? m.status} alarm aa raha hai, kya check karoon?`
                    )
                  }
                >
                  <Mic size={16} /> Troubleshoot by Voice
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Assigned Work Orders */}
      <section className="card">
        <div className="card-header">
          <h3 className="card-title">
            <ClipboardList size={16} color="#f59e0b" />
            Assigned Work Orders ({myWorkOrders.length})
          </h3>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {myWorkOrders.length === 0 ? (
            <div className="small-muted">No active work orders assigned.</div>
          ) : (
            myWorkOrders.map((wo) => (
              <div key={wo.work_order_id} className="row-card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                  <span className="mono" style={{ fontWeight: 700, color: "#7dd3fc" }}>
                    {wo.work_order_id}
                  </span>
                  <div style={{ display: "flex", gap: 5 }}>
                    <span className={`pill ${wo.priority === "HIGH" || wo.priority === "CRITICAL" ? "err" : "info"}`}>
                      {wo.priority}
                    </span>
                    <span className={`pill ${wo.status === "COMPLETED" ? "ok" : "warn"}`}>{wo.status}</span>
                  </div>
                </div>
                <div style={{ fontWeight: 600, marginTop: 4 }}>{wo.title}</div>
                <div className="small-muted" style={{ marginTop: 4 }}>
                  <span className="mono">{wo.machine_id}</span> &bull; {wo.assigned_to}
                  {wo.loto_verified && " • LOTO Verified"}
                </div>
                {onAskVoice && wo.status !== "COMPLETED" && (
                  <button
                    type="button"
                    className="btn btn-emerald mobile-touch-btn"
                    style={{ marginTop: 8, width: "100%" }}
                    onClick={() => onAskVoice(`Work order ${wo.work_order_id} complete mark kar do.`)}
                  >
                    <CheckCircle2 size={16} /> Mark Complete
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </section>

      {/* Compatible Spare Parts for My Line */}
      <section className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Boxes size={16} color="#a78bfa" />
            Line Spare Parts ({mySpares.length})
          </h3>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {mySpares.map((part) => (
            <div key={part.part_id} className="row-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <div style={{ minWidth: 0 }}>
                  <span className="mono" style={{ fontWeight: 700, color: "#7dd3fc" }}>
                    {part.part_id}
                  </span>{" "}
                  <span>{part.name}</span>
                </div>
                <span
                  className={`pill mono ${part.low_stock ? "err" : "ok"}`}
                  style={{ whiteSpace: "nowrap", flexShrink: 0 }}
                >
                  Qty: {part.qty_available}
                  {part.low_stock ? " LOW" : ""}
                </span>
              </div>
              <div className="small-muted" style={{ marginTop: 3 }}>
                {part.warehouse} &bull; <strong>{part.bin_location}</strong>
              </div>
              {onAskVoice && (
                <button
                  type="button"
                  className={`btn mobile-touch-btn ${part.qty_available > 0 ? "" : "btn-amber"}`}
                  style={{ marginTop: 8, width: "100%" }}
                  onClick={() =>
                    onAskVoice(
                      part.qty_available > 0
                        ? `1 ${part.part_id} spare part reserve kar do.`
                        : `${part.part_id} ka stock khatam hai, 2 units ka purchase requisition bana do.`
                    )
                  }
                >
                  <Boxes size={16} /> {part.qty_available > 0 ? "Reserve 1 Unit" : "Request Reorder"}
                </button>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
