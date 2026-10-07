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

export interface AskResponse {
  status: string;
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
