import { BookOpen, CheckCircle2, Clock, Cpu, FileSearch, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import type { ActionEvent, CitationSource, PendingAction, RagUnderstanding } from "../types";

interface Props {
  understanding: RagUnderstanding | null;
  sources: CitationSource[];
  ragMs: number | null;
  actions: ActionEvent[];
  pendingActions: PendingAction[];
  onConfirmPending: (pendingId: string) => void;
  onCancelPending: (pendingId: string) => void;
}

export function CitationPanel({
  understanding,
  sources,
  ragMs,
  actions,
  pendingActions,
  onConfirmPending,
  onCancelPending,
}: Props) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
      <section className="card">
        <div className="card-header">
          <h2 className="card-title">
            <FileSearch size={17} color="#38bdf8" />
            Grounded Understanding & Sources
          </h2>
          {ragMs !== null && <span className="pill info mono">RAG {ragMs} ms</span>}
        </div>

        {understanding ? (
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
        )}

        <div className="table-list">
          {sources.length === 0 ? (
            <div className="evidence-item">
              <div className="small-muted">
                <BookOpen size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
                Waiting for cross-lingual retrieval across OEM SOPs, CMMS Tickets, Engineering Wikis, and Shift Chats.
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
                    <span className="pill" style={{ padding: "1px 7px", fontSize: "0.68rem" }}>
                      {src.language}
                    </span>
                  </div>
                  <span className="small-muted mono">score {src.relevance_score}</span>
                </div>
                <div style={{ fontSize: "0.81rem", fontWeight: 600 }}>{src.title}</div>
                <div style={{ fontSize: "0.76rem", color: "#cbd5e1", lineHeight: 1.45 }}>{src.excerpt}</div>
              </div>
            ))
          )}
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">
            <Sparkles size={17} color="#10b981" />
            Confirm &rarr; Execute &rarr; Verify Stream
          </h2>
          <div style={{ display: "flex", gap: 6 }}>
            {pendingActions.length > 0 && (
              <span className="pill warn mono">{pendingActions.length} awaiting confirm</span>
            )}
            <span className="pill ok">{actions.length} verified</span>
          </div>
        </div>

        {pendingActions.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {pendingActions.map((pa) => (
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
                    PENDING {pa.pending_id} &bull; {pa.tool_name}
                  </span>
                  <span className="pill warn mono">
                    <Clock size={11} /> {pa.remaining_sec}s TTL
                  </span>
                </div>
                <div style={{ fontSize: "0.82rem", color: "#fef3c7", fontWeight: 600 }}>
                  {pa.read_back_summary}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    className="btn btn-emerald"
                    onClick={() => onConfirmPending(pa.pending_id)}
                  >
                    <ShieldCheck size={14} /> Confirm &amp; Execute
                  </button>
                  <button
                    className="btn btn-danger"
                    onClick={() => onCancelPending(pa.pending_id)}
                  >
                    <XCircle size={14} /> Cancel
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        <div className="table-list" style={{ maxHeight: 205 }}>
          {actions.length === 0 ? (
            <div className="small-muted">
              Mutating actions stage as Pending Confirmation first, then commit via CMMS/ERP and display a post-write GET Verification Receipt here.
            </div>
          ) : (
            actions.map((act) => (
              <div key={act.id} className="row-card highlight" style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
                  <CheckCircle2 size={15} color="#10b981" style={{ marginTop: 2, flexShrink: 0 }} />
                  <div>
                    <div style={{ fontWeight: 600 }}>{act.summary}</div>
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
                  </div>
                </div>
                <span className="small-muted mono">{act.timestamp}</span>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
