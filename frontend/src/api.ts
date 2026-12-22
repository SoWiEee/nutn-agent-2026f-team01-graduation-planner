import { beginTrace } from "./executionTrace";
import type {
  RecordEditor,
  RecordImportPreview,
  UserPreferences,
  PlanningPreferences,
  GraduationGapsResponse,
  AskExecutor,
  AskResponse,
  AgentRouteResponse,
  CentralAgentResponse,
  CourseComparisonResponse,
  InterestMatchesResponse,
  MetaResponse,
  PlanningSupplement,
  PlanningWorkflowResponse,
  SemesterPlanResponse,
  SemesterPlanOptions,
  SavedSemesterPlan,
  SavedSemesterPlanSummary,
  PlanComparisonResponse,
  SourcesResponse,
  StudentRecordsResponse,
  ToolCallResponse,
  ToolCallFailure,
  AgentMemoryResult,
  AdvisorChatResponse,
  IStuImportState,
  StudyTask,
  StudentBenchmarkReport,
  GeminiBenchmarkReport,
  SafetyEvalReport,
  PlanSaveProposal,
} from "./types";

export function getStudentBenchmark(signal: AbortSignal) {
  return request<StudentBenchmarkReport>("/api/dev/student-benchmark", {
    cache: "no-store",
    signal,
  });
}

export function getGeminiBenchmark(signal: AbortSignal) {
  return request<GeminiBenchmarkReport>("/api/dev/gemini-benchmark", {
    cache: "no-store",
    signal,
  });
}

export function getSafetyEval(signal: AbortSignal) {
  return request<SafetyEvalReport>("/api/dev/safety-eval", { cache: "no-store", signal });
}

export function listStudyTasks() {
  return request<{ tasks: StudyTask[] }>("/api/study-tasks", { cache: "no-store" });
}

export function getStudyTask(id: string) {
  return request<StudyTask>(`/api/study-tasks/${encodeURIComponent(id)}`, { cache: "no-store" });
}

export function createStudyTask(
  payload: Pick<StudyTask, "kind" | "title" | "goal" | "selected_course_ids" | "proposed_priority">,
) {
  return request<StudyTask>("/api/study-tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteStudyTask(id: string, revision: number) {
  return request<void>(`/api/study-tasks/${encodeURIComponent(id)}`, {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expected_revision: revision }),
  });
}

export function transitionStudyTask(
  id: string,
  payload:
    | { expected_revision: number; operation: "confirm" }
    | { expected_revision: number; operation: "add_action" | "review"; text: string },
) {
  return request<StudyTask>(`/api/study-tasks/${encodeURIComponent(id)}/transition`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export class ApiError extends Error {
  readonly code: string;
  readonly payload: unknown;

  constructor(message: string, code: string, payload: unknown) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.payload = payload;
  }
}

export async function request<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const trace = beginTrace(input, init);
  const response = await fetch(input, trace?.init ?? init).catch((err: unknown) => {
    trace?.finish(null, {});
    throw err;
  });
  const data = await response.json().catch(() => ({}));
  try {
    trace?.finish(response, data);
  } catch {
    /* Diagnostics cannot interrupt the original request. */
  }
  if (!response.ok) {
    const error = data?.error;
    const message =
      typeof error === "object" && error !== null && "message" in error
        ? String(error.message)
        : typeof error === "string"
          ? error
          : "請求失敗";
    const code =
      typeof error === "object" && error !== null && "code" in error
        ? String(error.code)
        : "REQUEST_FAILED";
    throw new ApiError(message, code, data);
  }
  return data as T;
}

export function getMeta() {
  return request<MetaResponse>("/api/meta");
}

export function getTools() {
  return request<{
    result?: {
      tools?: { name: string; description: string; inputSchema: Record<string, unknown> }[];
    };
  }>("/api/tools", { cache: "no-store" });
}

export function getSources() {
  return request<SourcesResponse>("/api/sources");
}

export function getStudentRecords() {
  return request<StudentRecordsResponse>("/api/student-records", { cache: "no-store" });
}

export function startIStuImport() {
  return request<IStuImportState>("/api/student-records/istu/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
}

export function getIStuImport(id: string) {
  return request<IStuImportState>(`/api/student-records/istu/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
}

export function cancelIStuImport(id: string) {
  return request<IStuImportState>(`/api/student-records/istu/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

export function submitIStuVerification(id: string, code: string, challengeRevision: number) {
  return request<IStuImportState>(`/api/student-records/istu/${encodeURIComponent(id)}/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, challenge_revision: challengeRevision }),
  });
}

export function refreshIStuCaptcha(id: string) {
  return request<IStuImportState>(`/api/student-records/istu/${encodeURIComponent(id)}/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
}

export function compareCourses(courseIds: string[]) {
  return request<CourseComparisonResponse>("/api/course-comparison", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ course_ids: courseIds }),
  });
}

export function findInterestMatches(
  query: string,
  mode: "offline" | "gemini_enterprise" = "offline",
  geminiEnabled = false,
  signal?: AbortSignal,
) {
  return request<InterestMatchesResponse>("/api/interest-matches", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, mode, gemini_enabled: geminiEnabled }),
    signal,
  });
}

export function chatWithAdvisor(
  message: string,
  sessionId: string | undefined,
  geminiEnabled: boolean,
  signal?: AbortSignal,
) {
  return request<AdvisorChatResponse>("/api/advisor/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      gemini_enabled: geminiEnabled,
      ...(sessionId ? { session_id: sessionId } : {}),
    }),
    signal,
  });
}

export function buildSemesterPlan(options: {
  max_credits: number;
  term_count: number;
  start_term?: string;
  selected_course_ids?: string[];
  priority_policy?: "required_first" | "selected_first";
}) {
  return request<SemesterPlanResponse>("/api/semester-plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options),
  });
}

export function listSemesterPlans() {
  return request<{ plans: SavedSemesterPlanSummary[] }>("/api/semester-plans", {
    cache: "no-store",
  });
}

export function getSemesterPlan(id: string) {
  return request<SavedSemesterPlan>(`/api/semester-plans/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
}

export function compareSemesterPlans(planAId: string, planBId: string) {
  return request<PlanComparisonResponse>("/api/semester-plans/compare", {
    method: "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ plan_a_id: planAId, plan_b_id: planBId }),
  });
}

export function createSemesterPlan(payload: {
  id: string;
  title: string;
  learning_goal?: string;
  options: SemesterPlanOptions;
  basis_version: string;
  assignments: Record<string, string | null>;
}) {
  return request<SavedSemesterPlan>("/api/semester-plans", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateSemesterPlan(
  id: string,
  payload: {
    expected_revision: number;
    title: string;
    learning_goal?: string;
    basis_version: string;
    assignments: Record<string, string | null>;
  },
) {
  return request<SavedSemesterPlan>(`/api/semester-plans/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function deleteSemesterPlan(id: string) {
  const response = await fetch(`/api/semester-plans/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(
      typeof data.error === "string" ? data.error : "刪除未完成，請重新載入後重試。",
      "DELETE_FAILED",
      data,
    );
  }
}

export function askQuestion(
  question: string,
  mode: string,
  courseId: string,
  executor: AskExecutor = "langgraph",
  geminiEnabled = false,
) {
  return request<AskResponse>("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      mode,
      course_id: courseId,
      executor,
      gemini_enabled: geminiEnabled,
    }),
  });
}

// The open course lets "這門課…" route without naming it; the signal lets the student cancel.
export type AgentRequestOptions = { currentCourse?: string | null; signal?: AbortSignal };

export function routeAgentRequest(
  question: string,
  context = "",
  { currentCourse, signal }: AgentRequestOptions = {},
) {
  return request<AgentRouteResponse>("/api/agent/route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      ...(context ? { context } : {}),
      ...(currentCourse ? { current_course: currentCourse } : {}),
    }),
    signal,
  });
}

export function coordinateAgentTeam(
  message: string,
  sessionId: string | undefined,
  context: string,
  geminiEnabled: boolean,
  { currentCourse, signal }: AgentRequestOptions = {},
) {
  return request<CentralAgentResponse>("/api/agent/team", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      context,
      gemini_enabled: geminiEnabled,
      ...(sessionId ? { session_id: sessionId } : {}),
      ...(currentCourse ? { current_course: currentCourse } : {}),
    }),
    signal,
  });
}

export function planningWorkflow(
  payload:
    | { question: string; executor?: AskExecutor }
    | { session_id: string; supplements: PlanningSupplement },
) {
  return request<PlanningWorkflowResponse>("/api/planning-workflow", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(
      "question" in payload
        ? { question: payload.question, executor: payload.executor ?? "manual" }
        : payload,
    ),
  });
}

// The Save click confirms these exact arguments: the host returns their digest, then only that write runs.
export async function savePlanDraft(argumentsValue: {
  request_id: string;
  course_id: string;
  semester: string;
  plan_note: string;
}) {
  const post = (confirmation: object) =>
    request<ToolCallResponse>("/api/tool-use", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tool: "save_plan_draft",
        arguments: argumentsValue,
        ...confirmation,
      }),
    });
  let digest: unknown;
  try {
    await post({});
  } catch (cause) {
    if (!(cause instanceof ApiError) || cause.code !== "CONFIRMATION_REQUIRED") throw cause;
    digest = (cause.payload as ToolCallFailure | null)?.error?.details?.arguments_digest;
  }
  if (typeof digest !== "string")
    throw new ApiError("無法取得這次保存的確認碼。", "CONFIRMATION_REQUIRED", null);
  return post({ confirmed: true, confirmation_digest: digest });
}

function privateWrite<T>(url: string, method: string, data: unknown) {
  return request<T>(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}
export function getRecordEditor() {
  return request<RecordEditor>("/api/student-records/editor", { cache: "no-store" });
}
export function previewRecordImport(sourceJson: string) {
  return request<RecordImportPreview>("/api/student-records/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: sourceJson,
  });
}
export function replaceRecordImport(
  sourceJson: string,
  previewDigest: string,
  expectedVersion: number,
) {
  return privateWrite<RecordEditor>("/api/student-records", "PUT", {
    source_json: sourceJson,
    preview_digest: previewDigest,
    expected_version: expectedVersion,
  });
}
export function setRecordStatus(recordId: string, status: EditableStatus, expectedVersion: number) {
  return privateWrite<RecordEditor>("/api/student-records/status", "PATCH", {
    record_id: recordId,
    status,
    expected_version: expectedVersion,
  });
}
type EditableStatus = import("./types").EditableStudentRecord["status"];
export function setRecordCategory(
  recordId: string,
  category: import("./types").RecordCategory | null,
  expectedVersion: number,
) {
  return privateWrite<RecordEditor>("/api/student-records/category", "PATCH", {
    record_id: recordId,
    category,
    expected_version: expectedVersion,
  });
}
export function clearStudentRecords(expectedVersion: number) {
  return privateWrite<RecordEditor>("/api/student-records", "DELETE", {
    expected_version: expectedVersion,
  });
}
export function getPreferences() {
  return request<UserPreferences>("/api/preferences", { cache: "no-store" });
}
export function savePreferences(values: PlanningPreferences, expectedVersion: number) {
  return privateWrite<UserPreferences>("/api/preferences", "PUT", {
    values,
    expected_version: expectedVersion,
  });
}
export function clearPreferences(expectedVersion: number) {
  return privateWrite<UserPreferences>("/api/preferences", "DELETE", {
    expected_version: expectedVersion,
  });
}
export function getAgentMemory() {
  return request<AgentMemoryResult>("/api/agent/memory", { cache: "no-store" });
}
export function proposeAgentMemory(
  message: string,
  sessionId: string | undefined,
  geminiEnabled: boolean,
) {
  return privateWrite<AgentMemoryResult>("/api/agent/memory", "POST", {
    message,
    gemini_enabled: geminiEnabled,
    ...(sessionId ? { session_id: sessionId } : {}),
  });
}
export function proposePlanSave(
  message: string,
  plan: { title: string; term_count: number; course_count: number; update: boolean },
  geminiEnabled: boolean,
) {
  return privateWrite<PlanSaveProposal>("/api/agent/plan-save", "POST", {
    message,
    plan,
    gemini_enabled: geminiEnabled,
  });
}
export function decideAgentMemoryProposal(proposalId: string, approved: boolean) {
  return privateWrite<AgentMemoryResult>("/api/agent/memory/decide", "POST", {
    proposal_id: proposalId,
    approved,
  });
}
export function getGraduationGaps(entryYear = 112) {
  return request<GraduationGapsResponse>(`/api/graduation-gaps?entry_year=${entryYear}`, {
    cache: "no-store",
  });
}

export function getSemesterPlanDiff(id: string) {
  return request<import("./types").SemesterPlanDiff>(
    `/api/semester-plans/${encodeURIComponent(id)}/diff`,
    { cache: "no-store" },
  );
}
