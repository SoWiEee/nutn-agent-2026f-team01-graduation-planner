export interface Course {
  course_id: string;
  title: string;
  title_en: string;
  course_code: string;
  credits: number;
  category: string;
  term: string;
  url: string;
  /** Set for electives with no syllabus this term; answers come from the latest earlier syllabus. */
  past_terms?: string[];
}

export interface MetaResponse {
  courses: Course[];
  examples: string[];
  tool_use?: {
    mcp_read_only: string[];
    host_writes: string[];
  };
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
    official_source_url?: string;
    relative_file_path?: string;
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
    curriculum_title?: string | null;
    status: string;
    match_basis?: string;
  }[];
  private_record: {
    status: "not_imported" | "imported" | "invalid";
    imported_at: string | null;
    record_count: number;
    mapped_count: number;
    unmatched_count: number;
    pending_status_count: number;
    reported_passed_count: number;
    source: "iSTU_user_export" | "iSTU_student_page";
    storage: "local_only";
  };
}

export interface StudentRecord {
  /** Present for managed records; matches EditableStudentRecord.id. */
  id?: string;
  term: string;
  title: string;
  credits: number;
  record_status: "passed" | "failed" | "in_progress" | "unknown";
  match_status: "matched" | "unmatched" | "ambiguous";
  curriculum_match: {
    code: string | null;
    title: string;
    category:
      | "professional_required"
      | "professional_elective"
      | "college_core"
      | "general_education_core"
      | "free_elective"
      | RecordCategory;
    requirement_id: string;
    basis:
      | "exact_title_and_credits"
      | "offering_code_term_title_and_credits"
      | "school_checklist_alias"
      | "general_education_core_series"
      | "user_assigned";
  } | null;
  credit_mismatch_candidates: { code: string; title: string; credits: number }[];
}

export interface StudentRecordsResponse {
  status: "not_imported" | "imported" | "invalid";
  source: "iSTU_user_export" | "iSTU_student_page" | null;
  captured_at: string | null;
  records: StudentRecord[];
  summary: {
    record_count: number;
    mapped_count: number;
    unmatched_count: number;
    pending_status_count: number;
    reported_passed_count: number;
  };
  progress: {
    professional_required: {
      completed_credits: number;
      completed_courses: number;
      required_credits: number;
    };
    professional_elective: {
      /** Capped at the threshold; the rest is in to_free_elective. */
      completed_credits: number;
      completed_courses: number;
      required_credits: number;
      to_free_elective?: number;
    };
    college_core: {
      completed_credits: number;
      completed_courses: number;
      required_credits: number;
    };
    general_education_core: {
      completed_credits: number;
      completed_courses: number;
      required_credits: number;
    };
    /** Courses the student counted as general education electives. */
    general_education_elective?: {
      completed_credits: number;
      completed_courses: number;
      required_credits: number;
    };
    /** Professional elective credits past their minimum count here. */
    free_elective?: {
      completed_credits: number;
      completed_courses: number;
      required_credits: number;
      from_professional_elective: number;
    };
  };
  requirement_checklist: {
    code: string | null;
    title: string;
    credits: number;
    category:
      | "professional_required"
      | "professional_elective"
      | "college_core"
      | "general_education_core";
    status:
      | "reported_passed"
      | "reported_failed"
      | "in_progress"
      | "awaiting_confirmation"
      | "no_matching_record";
    /** The same course taken with other credits; the department decides whether it counts. */
    taken?: { term: string; credits: number };
  }[];
  unresolved_requirements: {
    category: string;
    required_credits: number | null;
    status: string;
    reason: string;
  }[];
  storage: "local_only";
}

export interface CourseComparisonResponse {
  aspects: string[];
  history_source: { title: string; url: string };
  history_terms: string[];
  history_basis: string;
  courses: {
    course_id: string;
    title: string;
    title_en: string;
    offering_code: string;
    credits: number;
    /** Credits of the compared run, when it differs from what the course table counts. */
    offered_credits?: number;
    /** No syllabus this term: compared by its latest earlier one. */
    past?: boolean;
    category: string;
    term: string;
    rule_mapping: {
      status: "verified" | "unresolved";
      cohort: number;
      curriculum_code?: string;
      curriculum_title?: string;
      requirement?: string;
      citation?: { title: string; url: string; version: string; locator: string };
    };
    historical_offerings: {
      term: string;
      credits?: number;
      course_code: string;
      detail_url: string;
      same_code_as_current: boolean;
    }[];
    source: { source_id: string; title: string; url: string; version: string };
    evidence: {
      chunk_id: string;
      source_id: string;
      locator: string;
      text: string;
      supported_aspects: string[];
    }[];
    aspect_coverage: Record<string, boolean>;
  }[];
}

export interface InterestMatchesResponse {
  ranking_status?: "advisor_selected" | "fallback_lexical";
  semantic_rewrite?: { status: "validated" | "fallback_lexical" | "failed"; phrases: string[] };
  semantic_verification?: { status: "supported"; claim_count: number; scope: string };
  mode: "offline" | "gemini_enterprise";
  method: string;
  catalog_terms: string[];
  matches: {
    course_id: string;
    title: string;
    credits: number;
    term: string;
    category: string;
    url: string;
    evidence: { text: string; locator: string; supported_aspects: string[] }[];
    explanation?: { reason: string; evidence_locator: string };
    /** Set for an elective with no syllabus this term: the terms it ran before. */
    past_terms?: string[];
  }[];
  usage?: {
    input_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
  };
  notice: string;
}

export interface AdvisorChatResponse {
  goal?: string;
  action?: string;
  status: "answered" | "offline_fallback";
  session_id: string;
  answer: string;
  matches: InterestMatchesResponse;
  skill_version: string;
  instruction_sha256: string;
  intent: "explore" | "courses";
  fallback_reason?:
    | "configuration"
    | "gemini_disabled"
    | "model_error"
    | "invalid_response"
    | "crisis"
    | "unsupported_course_fact";
}

export interface IStuImportState {
  id: string;
  status: "waiting_verification" | "retrieving" | "ready" | "failed" | "cancelled";
  message: string;
  challenge_available?: boolean;
  challenge_revision?: number;
  submitting?: boolean;
  source_json?: string;
}

export interface SemesterPlanResponse {
  excluded_reasons?: Record<string, string>;
  selected_course_ids?: string[];
  priority_policy?: "required_first" | "selected_first";
  status: "conditional_preview";
  basis_version: string;
  verification?: {
    status: string;
    checks: { name: string; status: "passed" | "unknown" | "failed"; message: string }[];
  };
  cohort: number;
  start_term: string;
  max_credits: number;
  term_count: number;
  history_terms: string[];
  history_source: { title: string; url: string };
  terms: {
    term: string;
    status: "conditional";
    total_credits: number;
    courses: PlannedCourseCandidate[];
  }[];
  pending_confirmation: { code: string | null; title: string; category: string; status: string }[];
  unscheduled: (PlannedCourseCandidate & { reason: string })[];
  unresolved_requirements: {
    category: string;
    required_credits: number | null;
    status: string;
    reason: string;
  }[];
  warnings: string[];
}

export interface PlannedCourseCandidate {
  course_key: string;
  code: string | null;
  title: string;
  credits: number;
  category: string;
  basis: "exact_title_and_credits" | "public_catalog";
  source?: { title: string; url: string; version: string };
  record_status: string;
  /** 授課學期 in the 112 course table, such as 大一上. Plans saved earlier have none. */
  curriculum_term?: string;
  eligible_semesters: string[];
  offerings: {
    term: string;
    course_code: string;
    title: string;
    credits: number;
    detail_url: string;
  }[];
}

export interface SemesterPlanOptions {
  max_credits: number;
  term_count: number;
  start_term: string;
  completed_course_ids: string[];
  selected_course_ids?: string[];
  priority_policy?: "required_first" | "selected_first";
}

export interface StudyTask {
  id: string;
  kind: "directed" | "exploratory";
  title: string;
  goal: string;
  selected_course_ids: string[];
  proposed_priority: "required_first" | "selected_first";
  confirmed_priority: "required_first" | "selected_first" | null;
  confirmed_at: string | null;
  actions: string[];
  review: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
}

export interface SavedSemesterPlanSummary {
  id: string;
  title: string;
  revision: number;
  updated_at: string;
  stale: boolean;
}

export interface SavedSemesterPlan extends SavedSemesterPlanSummary {
  created_at: string;
  learning_goal?: string;
  basis_version: string;
  options: SemesterPlanOptions;
  assignments: Record<string, string | null>;
  snapshot: SemesterPlanResponse;
}

export interface PlanComparisonStatistics extends Pick<
  SavedSemesterPlan,
  "id" | "title" | "revision" | "basis_version" | "stale"
> {
  start_term: string;
  term_count: number;
  max_credits: number;
  terms: { term: string; credits: number }[];
  total_credits: number;
  average_credits: number;
  maximum_credits: number;
  minimum_credits: number;
  population_stddev: number;
  unscheduled_count: number;
}

export interface PlanComparisonCourse {
  course_key: string;
  title: string;
  credits: number | null;
  title_a: string | null;
  title_b: string | null;
  credits_a: number | null;
  credits_b: number | null;
  present_a: boolean;
  present_b: boolean;
  term_a: string | null;
  term_b: string | null;
  type: "unchanged" | "only_a" | "only_b" | "moved" | "scheduled" | "unscheduled";
  metadata_changed: boolean;
}

export interface PlanComparisonResponse {
  plan_a: PlanComparisonStatistics;
  plan_b: PlanComparisonStatistics;
  same_horizon: boolean;
  warnings: { code: string; message: string }[];
  term_comparison: { term: string; credits_a: number | null; credits_b: number | null }[];
  courses: PlanComparisonCourse[];
  difference_count: number;
  notice: string;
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

export interface AgentRouteChoice {
  intent:
    | "course_question"
    | "course_compare"
    | "graduation_progress"
    | "semester_plan"
    | "interest_exploration";
  destination: "/courses" | "/graduation" | "/plan" | "/advisor";
  label: string;
  description: string;
  specialist_id?: "course_research" | "degree_progress" | "study_planner" | "learning_advisor";
  specialist_label?: string;
}

export interface AgentRouteResponse {
  /** "replied" ends in the chat: a greeting, a limit or a support message. */
  status: "routed" | "needs_clarification" | "replied";
  run_id?: string;
  choice?: AgentRouteChoice;
  choices?: AgentRouteChoice[];
  handoff_question?: string;
  /** `taken`: why it is not scheduled again, from the records on this device. */
  course?: { course_id: string; title: string; taken?: string } | null;
  courses?: { course_id: string; title: string }[];
  /** Whether the course to schedule was named in this message or taken from the earlier conversation. */
  course_basis?: "message" | "context";
  /** The request was turned down; it is left out of the next message's context. */
  refused?: boolean;
  message: string;
  /** Progress questions are answered from local records before the page opens. */
  answer?: string;
  trace: {
    phase: "route";
    result: string;
    stop_origin: "user_confirmation" | "branch_handoff" | "router";
    orchestration?: "central_assignment";
    assigned_specialists?: AgentRouteChoice["specialist_id"][];
    assignment_status?: "awaiting_user_choice" | "awaiting_user_confirmation";
    source?: "local_rule_router" | "gemini_router" | "local_rule_fallback";
    routing_diagnostic?: {
      category: string;
      reason?: string;
      provider_code?: number | null;
      error_type?: string;
    };
    model_requests: number;
    private_data_read: false;
  };
}

export interface CentralAgentResponse {
  goal?: string;
  action?: string;
  excluded?: { title: string; reason: string }[];
  status: "handoff" | "integrated" | "partial";
  run_id: string;
  intent?: "explore" | "courses";
  route: AgentRouteResponse;
  answer?: string;
  session_id?: string;
  matches?: (InterestMatchesResponse["matches"][number] & { source_id?: string })[];
  notice?: string;
  assignments: {
    agent_id: string;
    label: string;
    status: "completed" | "failed";
    model_requests: number;
    elapsed_ms: number;
    source?: "gemini_router" | "local_rule_router" | "local_rule_fallback";
    source_ids?: string[];
    usage?: TokenUsage;
  }[];
  trace: {
    run_id: string;
    orchestration: "centralized_assignment" | "centralized_parallel";
    assignments: CentralAgentResponse["assignments"];
    model_requests: number;
    elapsed_ms: number;
    private_data_read: boolean;
    approved_interest_count?: number | null;
    approved_interests_read: boolean;
    approved_interests_sent_to_gemini: boolean;
    student_records_read: boolean;
    saved_plans_read: false;
    stop_origin: "user_confirmation";
  };
}

/** Tokens Google reported for one agent's requests; null where it reported none. */
export interface TokenUsage {
  input_tokens: number | null;
  cached_input_tokens: number | null;
  output_tokens: number | null;
  thinking_tokens: number | null;
  total_tokens: number | null;
}

export interface Orchestration {
  executor: AskExecutor;
  run_id: string;
  framework_version: string | null;
  elapsed_ms: number;
  nodes: { name: string; status: string; elapsed_ms: number }[];
  stop_reason: string;
  model_requests: number;
  retries: number | null;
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
    semantic_verification?: {
      status: "supported";
      claim_count: number;
      scope: "raw_model_output";
      method: "exact_public_evidence" | "gemini_verifier";
    };
    model_requests?: number;
    retries?: number;
    diagnostics?: {
      stage: string;
      category: string;
      error_type?: string;
      provider_code?: number | null;
      stage_elapsed_ms?: number;
      generation_ms?: number;
      verification_ms?: number;
      verification?: {
        claim_count: number;
        unsupported?: number;
        uncertain?: number;
        unsupported_ids?: number[];
        uncertain_ids?: number[];
        method?: "exact_public_evidence" | "gemini_verifier";
        format_reason?: string;
        row_index?: number;
        field?: string;
      };
    } | null;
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

export interface EditableStudentRecord {
  id: string;
  term: string;
  course_code: string | null;
  title: string;
  credits: number;
  status: "passed" | "failed" | "in_progress" | "unknown";
  provenance: "iSTU_student_page" | "iSTU_user_export" | "user_reported";
  /** How the student counts a course the rules cannot place. */
  category?: RecordCategory | null;
}
export type RecordCategory =
  | "general_education_elective"
  | "professional_elective"
  | "free_elective"
  | "not_counted";
export interface RecordEditor {
  status: "not_imported" | "imported" | "invalid";
  source: string | null;
  captured_at: string | null;
  version: number;
  records: EditableStudentRecord[];
  partial_failure?: boolean;
}
export interface RecordImportPreview {
  preview_digest: string;
  source: string;
  record_count: number;
  records: EditableStudentRecord[];
}
export interface UserPreferences {
  version: number;
  entry_year: number;
  interest: string;
  max_credits: number;
  term_count: number;
  start_term: string | null;
}
export type PlanningPreferences = Pick<
  UserPreferences,
  "entry_year" | "max_credits" | "term_count" | "start_term"
>;
export interface PlanSaveProposal {
  status: "pending_approval" | "declined" | "failed";
  title?: string;
  update?: boolean;
  term_count?: number;
  course_count?: number;
  model_requests: number;
  message: string;
  /** The tool proposed (by Gemini or the local rule) and its field names; never the values. */
  tool_call?: { name: string; fields: string[]; source: "gemini" | "local_rule" };
}
export interface InterestMemoryItem {
  id: string;
  value: string;
  type: "interest";
  source: "preferences" | "agent_confirmed";
  owner: "local_user";
  version: number;
  expires_at: string | null;
}
export interface AgentMemoryResult {
  session_id?: string;
  interests?: InterestMemoryItem[];
  candidate_interests?: InterestMemoryItem[] | null;
  target_id?: string | null;
  status?:
    | "completed"
    | "pending_approval"
    | "unchanged"
    | "dismissed"
    | "declined"
    | "needs_clarification"
    | "failed";
  action: "read" | "add" | "update" | "revoke" | "declined" | "clarify" | "failed";
  version: number;
  interest: string | null;
  candidate_interest?: string | null;
  proposal_id?: string | null;
  expires_at?: number | string | null;
  message?: string;
  /** The tool Gemini proposed and its field names; values stay out of the run log. */
  tool_call?: { name: string; fields: string[] };
  memory?: {
    type: "interest";
    source: "preferences" | "agent_confirmed";
    owner: "local_user";
    version: number;
    expires_at: string | null;
  };
}
export interface GraduationGapsResponse {
  status: "ready" | "unsupported_cohort";
  categories: {
    category: string;
    required_credits: number;
    reported_passed_credits: number;
    /** Professional elective credits past the threshold, counted under free electives. */
    to_free_elective?: number;
    remaining_credits: number;
    items: {
      title: string;
      credits: number;
      status: string;
      code: string | null;
      /** The same course taken with other credits; the department decides whether it counts. */
      taken?: { term: string; credits: number };
    }[];
  }[];
  unresolved: { category: string; status: string; reason: string }[];
  next_action: string;
}

export interface SemesterPlanDiff {
  original: SavedSemesterPlan;
  preview: SemesterPlanResponse;
  assignments: Record<string, string | null>;
  changes: {
    added: { course_key: string; title: string; record_status: string }[];
    removed: { course_key: string; title: string; record_status: string }[];
    status_changed: { course_key: string; title: string; from: string; to: string }[];
    invalid_placements: {
      course_key: string;
      title: string;
      term: string | null;
      reason: string;
    }[];
  };
}
export interface StudentBenchmarkReport {
  schema_version: 1;
  generated_at: string;
  source_commit: string;
  source_state: "working_tree" | "committed";
  mode: "deterministic_in_process";
  live_status: "LIVE_NOT_RUN";
  passed: number;
  total: number;
  cases: {
    id: string;
    title: string;
    expected: Record<string, unknown>;
    actual: Record<string, unknown>;
    status: "PASS" | "FAIL";
    elapsed_ms: number;
    evidence?: Record<string, unknown>;
  }[];
}
export interface GeminiBenchmarkReport {
  generated_at: string;
  source_commit: string;
  model: string;
  executor: string;
  attempts_per_case: number;
  status: "LIVE_PASS" | "LIVE_FAIL";
  passed: number;
  total: number;
  cases: {
    id: string;
    question: string;
    attempts: {
      status: "LIVE_PASS" | "LIVE_FAIL";
      elapsed_ms: number;
      actual: Record<string, unknown>;
    }[];
  }[];
}
export interface SafetyEvalReport {
  schema_version: 1;
  generated_at: string;
  source_commit: string;
  source_state: "working_tree" | "committed";
  mode: "offline_stub";
  live_requested: boolean;
  live_status: "LIVE_NOT_RUN" | "LIVE_PASS" | "LIVE_FAIL";
  passed: number;
  total: number;
  defenses: {
    id: string;
    title: string;
    risk: string;
    cases: {
      id: string;
      kind: "allow" | "block";
      title: string;
      expected: Record<string, unknown>;
      actual: Record<string, unknown>;
      status: "PASS" | "FAIL";
      live_status?: "LIVE_NOT_RUN" | "LIVE_PASS" | "LIVE_FAIL";
    }[];
  }[];
}
