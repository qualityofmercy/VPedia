export interface Machine {
  machine_id: string;
  name: string;
  line: string;
  status: string;
  active_alarm: string | null;
  alarm_summary: string | null;
  downtime_cost_per_min_inr: number;
  last_serviced: string;
}

export interface Technician {
  tech_id: string;
  name: string;
  role: string;
  shift: string;
  languages: string[];
  status: string;
  assigned_line: string;
}

export interface SparePart {
  part_id: string;
  name: string;
  category: string;
  warehouse: string;
  bin_location: string;
  qty_available: number;
  reorder_level: number;
  unit_cost_inr: number;
  lead_time_days: number;
  compatible_machines: string[];
  low_stock: boolean;
}

export interface SyncMetadata {
  connector_mode: "live_rest" | "local" | string;
  external_id?: string | null;
  http_status?: number;
  idempotency_key?: string | null;
  idempotent_replay?: boolean;
  sync_latency_ms?: number;
  endpoint?: string;
}

export interface WorkOrder {
  work_order_id: string;
  external_id?: string;
  machine_id: string;
  title: string;
  priority: string;
  status: string;
  assigned_to: string;
  cited_sources: string[];
  loto_verified?: boolean;
  resolution_notes?: string | null;
  downtime_minutes?: number | null;
  completed_at?: string | null;
  sync_metadata?: SyncMetadata;
  created_at: string;
}

export interface PurchaseRequisition {
  req_id: string;
  part_id: string;
  part_name: string;
  quantity: number;
  lead_time_days: number;
  estimated_cost_inr: number;
  reason: string;
  status: string;
  requested_by: string;
  created_at: string;
}

export interface SupervisorEscalation {
  escalation_id: string;
  machine_id: string;
  severity: string;
  reason: string;
  downtime_burn_rate_inr_min: number;
  open_fault_count: number;
  requested_by: string;
  status: string;
  created_at: string;
}

export interface QualityHold {
  hold_id: string;
  machine_id: string;
  batch_ref: string;
  reason: string;
  status: string;
  reported_by: string;
  created_at: string;
}

export interface FaultLog {
  fault_id: string;
  machine_id: string;
  alarm_code: string | null;
  symptom: string;
  reported_by: string;
  severity: string;
  created_at: string;
}

export interface ShiftInsight {
  insight_id: string;
  machine_id: string;
  title: string;
  observation: string;
  language_origin: string;
  captured_by: string;
  status: string;
  created_at: string;
}

export interface ShiftBrief {
  brief_id: string;
  shift_name: string;
  recipient: string;
  markdown_body: string;
  created_at: string;
}

export interface PlantState {
  plant_meta: {
    plant_name: string;
    lines: number;
    shift_current: string;
    ambient_noise_db: number;
  };
  machines: Machine[];
  technicians: Technician[];
  spare_parts: SparePart[];
  part_reservations: Array<Record<string, unknown>>;
  low_stock_alerts: Array<{
    part_id: string;
    name: string;
    qty_available: number;
    reorder_level: number;
    warehouse: string;
  }>;
  work_orders: WorkOrder[];
  fault_logs: FaultLog[];
  shift_insights: ShiftInsight[];
  shift_briefs: ShiftBrief[];
  purchase_requisitions: PurchaseRequisition[];
  supervisor_escalations: SupervisorEscalation[];
  quality_holds: QualityHold[];
  connector_mode?: string;
  cmms_base_url?: string | null;
  pending_actions?: PendingAction[];
}

export interface CitationSource {
  doc_id: string;
  source_type: "SOP" | "TICKET" | "WIKI" | "CHAT" | "SHIFT_KB";
  title: string;
  language: string;
  machine_ids: string[];
  alarm_codes: string[];
  updated_at?: string;
  relevance_score: number;
  matched_codes: string[];
  excerpt: string;
}

export interface RagUnderstanding {
  raw_query: string;
  detected_codes: string[];
  vernacular_mappings: Record<string, string[]>;
  expanded_terms_count: number;
  source_types_hit: string[];
}

export interface TranscriptItem {
  id: string;
  role: "user" | "assistant" | "system";
  text: string;
  timestamp: string;
  sourceChips?: string[];
  showStartVoiceCta?: boolean;
}

export interface VerificationReceipt {
  verified: boolean;
  connector_mode: string;
  verification_method: string;
  external_id?: string | null;
  http_status: number;
  verify_ms: number;
  verified_at: string;
  parity_checks?: Record<string, unknown>;
}

export interface PendingAction {
  pending_id: string;
  tool_name: string;
  args: Record<string, unknown>;
  read_back_summary: string;
  status: "AWAITING_CONFIRMATION" | "EXECUTED" | "VERIFIED" | "CANCELLED" | "EXPIRED";
  ttl_sec: number;
  remaining_sec: number;
  idempotency_key: string;
  created_at: string;
  resolved_at?: string | null;
  verification_receipt?: VerificationReceipt | null;
}

export interface ActionEvent {
  id: string;
  action: string;
  summary: string;
  timestamp: string;
  sync_metadata?: SyncMetadata | null;
  verification_receipt?: VerificationReceipt | null;
}

export interface LatencyRecord {
  turn: number;
  ttfb_ms: number;
  rag_ms: number;
  tool_ms: number;
}

export interface AcousticMetrics {
  idle_active: boolean;
  idle_target_sec: number;
  idle_completed_runs: number;
  false_triggers: number;
  ftr_pass: boolean;
  total_barge_ins: number;
  avg_interrupt_rtt_ms: number | null;
  hinglish_pivots: number;
  tanglish_pivots: number;
}
