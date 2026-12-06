import { AlertTriangle, BookOpen, CheckCircle2, Clock, Cpu, FileSearch, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import type { WorkerStrings } from "../i18n";
import type { ActionEvent, CitationSource, PendingAction, RagUnderstanding } from "../types";

interface Props {
  understanding: RagUnderstanding | null;
  sources: CitationSource[];
  ragMs: number | null;
  actions: ActionEvent[];
  pendingActions: PendingAction[];
  onConfirmPending: (pendingId: string) => void;
  onConfirmAllPending?: () => void;
  onCancelPending: (pendingId: string) => void;
  mode?: "worker" | "dashboard";
  strings?: WorkerStrings;
}

export function CitationPanel({
  understanding,
  sources,
  ragMs,
  actions,
  pendingActions,
  onConfirmPending,
  onConfirmAllPending,
  onCancelPending,
  mode = "dashboard",
  strings,
}: Props) {
  const isWorker = mode === "worker";

  const sourcesSection = (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <FileSearch size={17} color="#38bdf8" />
          {isWorker ? (strings?.manualsTitle ?? "Manuals & Past Tickets Used") : "Grounded Understanding & Sources"}
        </h2>
        {!isWorker && ragMs !== null && <span className="pill info mono">RAG {ragMs} ms</span>}
        {isWorker && sources.length > 0 && <span className="pill info">{sources.length} found</span>}
      </div>

      {!isWorker &&
        (understanding ? (
          <div className="row-card" style={{ background: "#0b1322" }}>
            <div className="small-muted" style={{ marginBottom: 6 }}>
              <Cpu size={13} style={{ verticalAlign: "middle", marginRight: 5 }} />
              Semantic &amp; Cross-Lingual Intent Normalization
            </div>
            <div style={{ fontSize: "0.79rem", marginBottom: 6 }}>
              <span className="small-muted">Query: </span>
              <span className="mono">{understanding.raw_query}</span>
            </div>
            <div className="chips">
              {understanding.detected_codes.map((code) => (
                <span key={code} className="pill info mono">
                  {code}
                </span>
              ))}
              {Object.entries(understanding.vernacular_mappings).map(([term, mapped]) => (
                <span key={term} className="pill ok mono">
                  {term} &rarr; {mapped.slice(0, 2).join(", ")}
                </span>
              ))}
              {understanding.source_types_hit.map((st) => (
                <span key={st} className={`source-badge src-${st}`}>
                  {st}
                </span>
              ))}
            </div>
          </div>
        ) : (
          <div className="small-muted">
            Speak or run a query to inspect how Hinglish/Tanglish speech maps to English technical concepts and enterprise sources.
          </div>
        ))}

      <div className={isWorker ? "mobile-transcript-box" : "table-list"}>
        {sources.length === 0 ? (
          <div className="evidence-item">
            <div className="small-muted">
              <BookOpen size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
              {isWorker
                ? "Ask a machine question on the Voice tab to see matching SOP manuals and past repair notes here."
                : "Waiting for cross-lingual retrieval across OEM SOPs, CMMS Tickets, Engineering Wikis, and Shift Chats."}
            </div>
          </div>
        ) : (
          sources.map((src) => (
            <div key={src.doc_id} className="evidence-item">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                  <span className={`source-badge src-${src.source_type}`}>{src.source_type}</span>
                  <span className="mono" style={{ fontSize: "0.78rem", fontWeight: 700 }}>
                    {src.doc_id}
                  </span>
                  {!isWorker && (
                    <span className="pill" style={{ padding: "1px 7px", fontSize: "0.68rem" }}>
                      {src.language}
                    </span>
                  )}
                </div>
                {!isWorker && <span className="small-muted mono">score {src.relevance_score}</span>}
              </div>
              <div style={{ fontSize: "0.83rem", fontWeight: 600 }}>{src.title}</div>
              <div style={{ fontSize: "0.79rem", color: "#cbd5e1", lineHeight: 1.48 }}>{src.excerpt}</div>
            </div>
          ))
        )}
      </div>
    </section>
  );

  const actionsSection = (
    <section className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Sparkles size={17} color="#10b981" />
          {isWorker ? (strings?.approvalsTitle ?? "My Approvals & Completed Jobs") : "Confirm \u2192 Execute \u2192 Verify Stream"}
        </h2>
        <div style={{ display: "flex", gap: 6 }}>
          {pendingActions.length > 0 && (
            <span className="pill warn mono">
              {pendingActions.length} {isWorker ? "to confirm" : "awaiting confirm"}
            </span>
          )}
          <span className="pill ok">
            {actions.length} {isWorker ? "done" : "verified"}
          </span>
        </div>
      </div>

      {pendingActions.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {pendingActions.length >= 2 && onConfirmAllPending && (
            <button
              className={`btn btn-emerald ${isWorker ? "mobile-big-btn" : ""}`}
              style={{ width: "100%", justifyContent: "center" }}
              onClick={onConfirmAllPending}
            >
              <ShieldCheck size={16} /> Confirm All ({pendingActions.length})
            </button>
          )}
          {pendingActions.map((pa) => {
            const needsLotoWarning = pa.tool_name === "create_work_order" && !pa.args?.loto_verified;
            return (
              <div
                key={pa.pending_id}
                className="row-card"
                style={{
                  borderColor: "rgba(245,158,11,0.65)",
                  background: "rgba(245,158,11,0.12)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span className="mono" style={{ fontWeight: 700, color: "#fcd34d" }}>
                    {isWorker ? (strings?.confirmAction ?? "Confirm Action") : `PENDING ${pa.pending_id} \u2022 ${pa.tool_name}`}
                  </span>
                  <span className="pill warn mono">
                    <Clock size={11} /> {pa.remaining_sec}s{isWorker ? " left" : " TTL"}
                  </span>
                </div>
                <div style={{ fontSize: "0.85rem", color: "#fef3c7", fontWeight: 600 }}>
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
                <div style={isWorker ? { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 } : { display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    className={`btn btn-emerald ${isWorker ? "mobile-big-btn" : ""}`}
                    onClick={() => onConfirmPending(pa.pending_id)}
                  >
                    <ShieldCheck size={15} /> {isWorker ? (strings?.confirmBtn ?? "Confirm") : "Confirm & Execute"}
                  </button>
                  <button
                    className={`btn btn-danger ${isWorker ? "mobile-big-btn" : ""}`}
                    onClick={() => onCancelPending(pa.pending_id)}
                  >
                    <XCircle size={15} /> {isWorker ? (strings?.cancelBtn ?? "Cancel") : "Cancel"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div className={isWorker ? "mobile-transcript-box" : "table-list"} style={isWorker ? undefined : { maxHeight: 205 }}>
        {actions.length === 0 ? (
          <div className="small-muted">
            {isWorker
              ? "When you ask FloorOps to create a work order or reserve a spare part, confirm it here and track completed jobs."
              : "Mutating actions stage as Pending Confirmation first, then commit via CMMS/ERP and display a post-write GET Verification Receipt here."}
          </div>
        ) : (
          actions.map((act) => (
            <div key={act.id} className="row-card highlight" style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
              <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
                <CheckCircle2 size={15} color="#10b981" style={{ marginTop: 2, flexShrink: 0 }} />
                <div>
                  <div style={{ fontWeight: 600 }}>{act.summary}</div>
                  {isWorker ? (
                    <div style={{ marginTop: 4, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                      <span className="pill ok" style={{ fontSize: "0.68rem", padding: "2px 8px" }}>
                        <ShieldCheck size={11} /> Saved &amp; Confirmed
                      </span>
                      {(act.verification_receipt?.external_id || act.sync_metadata?.external_id) && (
                        <span className="small-muted mono">
                          Ref: {act.verification_receipt?.external_id || act.sync_metadata?.external_id}
                        </span>
                      )}
                    </div>
                  ) : (
                    <>
                      <div className="small-muted mono">
                        {act.action}
                        {act.sync_metadata && (
                          <>
                            {" "}
                            &bull; {act.sync_metadata.connector_mode === "live_rest" ? "LIVE REST" : "LOCAL"}
                            {act.sync_metadata.external_id ? ` • ${act.sync_metadata.external_id}` : ""}
                            {act.sync_metadata.http_status ? ` • HTTP ${act.sync_metadata.http_status}` : ""}
                            {act.sync_metadata.sync_latency_ms !== undefined
                              ? ` • ${act.sync_metadata.sync_latency_ms} ms`
                              : ""}
                          </>
                        )}
                      </div>
                      {act.verification_receipt?.verified && (
                        <div style={{ marginTop: 4 }}>
                          <span className="pill ok mono" style={{ fontSize: "0.66rem", padding: "2px 7px" }}>
                            <ShieldCheck size={11} /> Verified in{" "}
                            {act.verification_receipt.connector_mode === "live_rest" ? "Live CMMS/ERP" : "Local Store"} (
                            HTTP {act.verification_receipt.http_status} &bull; {act.verification_receipt.verify_ms} ms)
                          </span>
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
              <span className="small-muted mono">{act.timestamp}</span>
            </div>
          ))
        )}
      </div>
    </section>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
      {isWorker ? (
        <>
          {actionsSection}
          {sourcesSection}
        </>
      ) : (
        <>
          {sourcesSection}
          {actionsSection}
        </>
      )}
    </div>
  );
}
