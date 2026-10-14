export interface Course {
  course_id: string;
  title: string;
  title_en: string;
  course_code: string;
  credits: number;
  category: string;
  term: string;
  url: string;
}

export interface MetaResponse {
  courses: Course[];
  examples: string[];
}

export interface SourcesResponse {
  public_sources: {
    source_id: string;
    title: string;
    url: string;
    term: string;
    status: string;
    scope: string;
    verified_at: string | null;
  }[];
  graduation_rules: {
    status: string;
    cohort: number | string | null;
    verified_at: string | null;
    sources: { title: string; url: string; version: string }[];
    missing: string[];
  };
  offering_history: {
    status: string;
    covered_terms?: string[];
    verified_at?: string | null;
    needed?: string[];
  };
  planned_term_offerings: {
    status: string;
    term?: string;
    verified_at?: string | null;
    needed?: string[];
  };
  course_mapping: {
    course_id: string;
    title: string;
    offering_code: string;
    term: string;
    curriculum_code: string | null;
    status: string;
  }[];
  private_record: {
    status: "not_imported" | "imported" | "invalid";
    imported_at: string | null;
    record_count: number;
    mapped_count: number;
    unmatched_count: number;
    source: "iSTU_user_export" | "iSTU_student_page";
    storage: "local_only";
  };
}

export interface StudentRecordsResponse {
  status: "not_imported" | "imported" | "invalid";
  captured_at: string | null;
  records: { term: string; title: string; credits: number }[];
  storage: "local_only";
}

export interface Citation {
  source_id?: string;
  title?: string;
  locator: string;
  url: string;
  chunk_id?: string;
  source_version?: string;
}

export interface ToolTrace {
  model_proposal?: unknown;
  host_validation?: unknown;
  tool_result?: unknown;
  function_response?: unknown;
  stop_code?: string | null;
  retries?: number;
  max_retries?: number;
}

export interface ToolUseResult {
  status: string;
  tool: string;
  trace?: ToolTrace;
  error?: { code?: string; message?: string };
}

export interface ToolCallError {
  code: string;
  message: string;
  retryable?: boolean;
  result_unknown?: boolean;
  details?: Record<string, unknown>;
}

export interface PlanDraftResult {
  tool: "save_plan_draft";
  draft_id: string;
  request_id: string;
  status: "saved";
  persisted: true;
  registration_submitted: false;
  course_id: string;
  semester: string;
  plan_note: string;
  replayed: boolean;
}

export interface ToolCallResponse {
  status: "tool_executed";
  tool: string;
  trace: ToolTrace;
  result: PlanDraftResult;
}

export interface ToolCallFailure {
  status: "tool_failed";
  tool: string;
  trace: ToolTrace;
  error: ToolCallError;
}

export type AskExecutor = "manual" | "langgraph";

export interface Orchestration {
  executor: AskExecutor;
  run_id: string;
  framework_version: string | null;
  elapsed_ms: number;
  nodes: { name: string; status: string; elapsed_ms: number }[];
  stop_reason: string;
  model_requests: number;
  retries: number;
}

export interface PlanningSupplement {
  entry_year?: number;
  course_id?: string;
  completed_course_ids?: string[];
  max_credits?: number;
}

export interface PlanningWorkflowResponse {
  status: "needs_input" | "completed" | "unsupported" | "source_unavailable";
  session_id: string | null;
  intent: "course" | "rules" | "plan" | null;
  message: string;
  questions: {
    field: keyof PlanningSupplement;
    label: string;
    kind: "year" | "course" | "courses" | "credits";
    options?: { value: string; label: string }[];
  }[];
  result: {
    courses?: {
      course_id: string;
      title: string;
      credits: number;
      reason: string;
      source: { title: string; url: string; version: string; locator?: string };
    }[];
    total_credits?: number;
    credit_limit?: number;
    summary?: string[];
    warnings: string[];
    sources: { title: string; url: string; version: string; locator?: string }[];
    rule_status?: string;
  } | null;
  orchestration: Orchestration & { pause_count: number; resume_count: number };
}

export interface AskResponse {
  status: string;
  orchestration: Orchestration;
  reason?: string;
  answer?: string | null;
  retrieval?: {
    algorithm?: string;
    top_k?: number;
    index_version?: string;
    latency_ms?: number;
    required_aspects?: string[];
    aspect_evidence?: Record<string, string[]>;
    candidates?: RetrievalCandidate[];
    selected_context?: string[];
    citations?: Citation[];
    covered: number;
    total: number;
    missing_aspects: string[];
  } | null;
  generation?: {
    mode: string;
    provider?: string | null;
    model?: string | null;
    llm_actually_called: boolean;
    usage?: {
      input_tokens?: number;
      output_tokens?: number;
      total_tokens?: number;
    } | null;
    provider_call_state?: string | null;
    fact_coverage?: string;
    citation_validation?: string | null;
    answer_completion?: string | null;
    unsupported_numeric_claims?: string[];
  } | null;
  tool_use?: ToolUseResult | null;
}

export interface RetrievalCandidate {
  chunk_id: string;
  bm25_score: number;
  tfidf_cosine_score: number;
  rrf_score: number;
  bm25_rank?: number;
  tfidf_rank?: number;
  source_id?: string;
  locator: string;
  text: string;
  supported_aspects: string[];
  selected: boolean;
}
