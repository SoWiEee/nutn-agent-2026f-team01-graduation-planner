import type {
  AskExecutor,
  AskResponse,
  CourseComparisonResponse,
  InterestMatchesResponse,
  MetaResponse,
  PlanningSupplement,
  PlanningWorkflowResponse,
  SemesterPlanResponse,
  SourcesResponse,
  StudentRecordsResponse,
  ToolCallResponse,
} from "./types";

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

async function request<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  const data = await response.json().catch(() => ({}));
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

export function getSources() {
  return request<SourcesResponse>("/api/sources");
}

export function getStudentRecords() {
  return request<StudentRecordsResponse>("/api/student-records", { cache: "no-store" });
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
) {
  return request<InterestMatchesResponse>("/api/interest-matches", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, mode }),
  });
}

export function buildSemesterPlan(options: {
  max_credits: number;
  term_count: number;
  start_term?: string;
}) {
  return request<SemesterPlanResponse>("/api/semester-plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options),
  });
}

export function askQuestion(
  question: string,
  mode: string,
  courseId: string,
  executor: AskExecutor = "manual",
) {
  return request<AskResponse>("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, mode, course_id: courseId, executor }),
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

export function savePlanDraft(argumentsValue: {
  request_id: string;
  course_id: string;
  semester: string;
  plan_note: string;
}) {
  return request<ToolCallResponse>("/api/tool-use", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      tool: "save_plan_draft",
      confirmed: true,
      arguments: argumentsValue,
    }),
  });
}
