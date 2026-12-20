export type Status =
  | "URGENT_PROFESSIONAL_INSPECTION" | "DUE" | "INSPECTION_REQUIRED" | "UPCOMING" | "INSUFFICIENT_INFORMATION" | "NOT_DUE";

export interface Citation {
  citation_id?: string | null; chunk_id?: string | null; fact_id?: string | null; table_id?: string | null;
  subsystem?: string | null; section?: string | null; printed_page?: string | null; pdf_page?: number | null;
  original_pdf_page?: number | null; document_version?: string | null; content_type?: string | null;
  source_document?: string | null; text: string; also_on_pages?: string[]; flags?: string[];
}
export interface Gap { code: string; text: string }
export interface NeedInfo { field: string; label: string; input: "date" | "number"; why: string; blocking: boolean }
export interface VehicleContext {
  registered: boolean; dashboard_enabled: boolean; manual_ready?: boolean; manual_pdfs?: string[]; vehicle_label?: string; initialized_at?: string;
  applicability?: { supported: boolean; manufacturer_ok: boolean; model_ok: boolean; variant_verified: boolean; model_year_verified: boolean; notes: string[] };
  manual?: { source_documents: string[]; document_versions: Record<string, string[]>; pages?: number };
  applicable_specifications?: { fact_id: string; parameter_key: string; component: string; parameter: string; value_text: string; unit?: string | null;
    printed_page: string; pdf_page: number; section: string; flags: string[]; used_by_rules: boolean }[];
  rules?: { established: number; not_established: number; list: { rule_id: string; component: string; established: boolean; requirement: string }[] };
  essential_information_missing?: string[]; warnings?: string[]; profile?: VehicleProfile;
}
export interface RegisterResponse { profile: VehicleProfile; context: VehicleContext }
export interface AskResponse {
  question: string; answer: string; answer_mode: "llm" | "extractive" | "rule_engine" | "troubleshooting"; sufficient_evidence: boolean;
  knowledge_gaps: Gap[]; safety_note?: string | null; citations: Citation[];
  llm: { used: boolean; provider: string; model: string; fallback_reason?: string | null };
  intent?: string; vehicle_summary?: string; vehicle_answer?: string | null; vehicle_assessment?: Recommendation[]; needs_information?: NeedInfo[];
  retrieval: { query_used: string; coverage: number; engine: Record<string, unknown>;
    hits: { rank: number; chunk_id: string; score: number; vector_rank: number | null; keyword_rank: number | null; boosts: string[] }[] };
}
export interface Measurements {
  front_disc_thickness_mm?: number | null; rear_disc_thickness_mm?: number | null;
  front_pad_lining_mm?: number | null; rear_pad_lining_mm?: number | null; handbrake_pad_lining_mm?: number | null;
  front_disc_runout_um?: number | null; rear_disc_runout_um?: number | null; handbrake_lever_clicks?: number | null;
}
export interface ServiceEntry { date?: string | null; mileage_km?: number | null; description: string }
export interface VehicleProfile {
  manufacturer: string; model: string; variant?: string | null; manufacturing_year?: number | null; vin?: string | null;
  mileage_km?: number | null; previous_owners?: number | null; driver_usage?: "single" | "multiple" | null;
  usage_type?: "private" | "commercial" | null; driving_conditions?: string | null;
  last_service_date?: string | null; last_service_mileage_km?: number | null; last_brake_fluid_date?: string | null;
  last_brake_pad_date?: string | null; last_brake_disc_date?: string | null; service_history: ServiceEntry[];
  symptoms?: string | null; measurements: Measurements;
}
export interface ProfileResponse { exists: boolean; profile?: VehicleProfile | null; updated_at?: string | null }
export interface Recommendation {
  rule_id: string; component: string; status: Status; priority: number; manufacturer_requirement: string;
  requirement_established: boolean; vehicle_information_considered: string[]; current_measurement?: string | null;
  history?: string | null; reason: string; recommended_action: string; missing_information: string[]; assumptions: string[];
  safety_note?: string | null; citations: Citation[]; basis: string;
}
export interface EvaluateResponse {
  evaluated_on: string; applicability: { supported: boolean; model_year_verified: boolean; notes: string[] };
  recommendations: Recommendation[]; summary: { overall_status: Status; counts: Record<string, number>; headline: string };
  personalised?: boolean; vehicle_summary?: string; needs_information?: NeedInfo[]; follow_up_questions?: NeedInfo[];
  context_notes: string[]; missing_information: string[]; narrative?: { text?: string | null; error?: string; provider?: string } | null;
}
export interface TroubleResponse {
  symptom_text: string; symptom_categories: { id: string; label: string }[];
  possible_causes: { symptom: string; statement: string; cause?: string | null; effect?: string | null; has_explicit_cause: boolean; citation: number }[];
  inspection_guidance: { symptom: string; text: string; citation: number; kind: string }[];
  related_references: { symptom: string; text: string; citation: number; kind: string }[];
  vehicle_summary?: string; vehicle_checks?: Recommendation[]; needs_information?: NeedInfo[];
  not_established_by_manual: { symptom: string; text: string }[]; safety_warnings: string[]; citations: Citation[]; disclaimer: string;
}
export interface Chunk {
  chunk_id: string; text: string; heading?: string; content_type: string; subsystem: string; section: string;
  printed_page: string; pdf_page: number; document_version?: string; source_document: string; flags?: string[]; table_id?: string;
}
export interface SearchResponse { query: string; engine: { vector_engine: string; embedding_backend: string; embedding_model: string }; results: { rank: number; score: number; vector_rank: number | null; keyword_rank: number | null; boosts: string[]; also_on_pages: string[]; chunk: Chunk }[] }
export interface TableRec {
  table_id: string; table_type: string; pdf_page: number; printed_page: string; subsystem: string; reliability: string; warnings: string[];
  rows: Record<string, unknown>[]; context_heading?: string | null; service_columns?: { miles: number; km: number; months: number }[];
}
export interface SystemStatus {
  ready: boolean;
  pdf: { files: string[]; processed: boolean; processed_at?: string; needs_processing: boolean; total_pages?: number; indexed_pages?: number; empty_pages?: number[]; pages_requiring_verification?: number[] };
  counts: Record<string, number | undefined>;
  faiss_index: { exists: boolean; engine?: string; vectors?: number; dimension?: number };
  sqlite_index: { path: string; chunks_indexed: number; fts5: boolean };
  embeddings: { requested_provider: string; requested_model: string; effective_backend?: string; effective_model?: string; fallback_reason?: string | null };
  reranker: { enabled: boolean; active: boolean; model: string; error?: string | null };
  llm: { provider: string; model?: string; configured: boolean; reachable: boolean; model_available: boolean; message?: string };
  knowledge_gaps: Gap[];
}
export interface EvalResult {
  id: string; category: string; type: string; question: string; expected_answer: string; actual_answer: string;
  expected_pages?: string[] | null; expected_section?: string | null; citation_correct: boolean; result: "PASS" | "FAIL"; checks: Record<string, boolean>;
}
export interface EvalRun { summary: { total: number; passed: number; failed: number; pass_rate: number; citation_correct: number; llm_used: string; embedding_backend?: string }; results: EvalResult[] }
export interface ExtractionReport {
  summary: Record<string, unknown>; warnings: string[]; knowledge_gaps: Gap[];
  pages_requiring_manual_verification: { pdf_page: number; printed_page: string; reasons: string[] }[];
}
