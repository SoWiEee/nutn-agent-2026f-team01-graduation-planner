import { ref, shallowRef } from "vue";
import type {
  AskResponse,
  CentralAgentResponse,
  AgentMemoryResult,
  PlanSaveProposal,
  SemesterPlanResponse,
  TokenUsage,
  ToolUseResult,
} from "./types";
import { safeToolTrace } from "./toolTracePresentation";

const paths = new Map(
  Object.entries({
    "/api/ask": "課程問答",
    "/api/agent/team": "中央分工",
    "/api/agent/route": "需求分流",
    "/api/agent/memory": "偏好記憶",
    "/api/agent/memory/decide": "記憶決定",
    "/api/tool-use": "保存工具",
    "/api/planning-workflow": "規劃流程",
    "/api/advisor/chat": "方向探索",
    "/api/course-comparison": "課綱比較",
    "/api/semester-plan": "學期試排",
    "/api/agent/plan-edit": "調整提案",
    "/api/semester-plans": "保存計畫",
    "/api/agent/plan-save": "保存提案",
  }),
);
/** One agent or workflow node; drawn as a duration bar so the slow one stands out. */
export type Step = { id: string; label?: string; status: string; ms: number; requests?: number };
export type Run = {
  id: string;
  time: string;
  name: string;
  ms: number;
  http: number;
  status: string;
  sections: Record<string, string[]>;
  steps?: Step[];
};
const count = (value: number | null) => value?.toLocaleString("en-US") ?? "—";
const tokenLine = (label: string, usage: TokenUsage) =>
  `${label} Token：輸入 ${count(usage.input_tokens)}（快取 ${count(usage.cached_input_tokens)}）、` +
  `輸出 ${count(usage.output_tokens)}、思考 ${count(usage.thinking_tokens)}、總計 ${count(usage.total_tokens)}`;
export const runs = shallowRef<Run[]>([]);
/** The run the inspector should open on, set by a "view this run" button elsewhere. */
export const inspectedRun = ref("");
export const hasRun = (id?: string) => runs.value.some((run) => run.id === id);
let active = false;
let epoch = 0;
export function clearRuns() {
  epoch++;
  runs.value = [];
}
export function enableTracing(on: boolean) {
  active = on;
  if (!on) clearRuns();
}
type Payload = Partial<
  Pick<AskResponse, "orchestration" | "retrieval" | "tool_use" | "generation"> &
    Pick<CentralAgentResponse, "assignments" | "run_id"> &
    Pick<AgentMemoryResult, "action" | "version">
> & { status?: string; trace?: CentralAgentResponse["trace"]; error?: { code?: string } };
export function beginTrace(input: RequestInfo | URL, init?: RequestInit) {
  if (!active || typeof input !== "string") return;
  // Saving a new plan POSTs the collection; saving changes PUTs the plan itself.
  const planUpdate = /^\/api\/semester-plans\/[^/]+$/.test(input) && init?.method === "PUT";
  const name = planUpdate ? "保存計畫" : paths.get(input);
  if (!name || (input === "/api/semester-plans" && !init?.method)) return;
  const headers = new Headers(init?.headers);
  headers.set("X-Dev-Trace", "1");
  const started = performance.now(),
    session = epoch;
  return {
    init: { ...init, headers },
    finish(response: Response | null, body: unknown) {
      if (!active || epoch !== session) return;
      const data = (body ?? {}) as Payload;
      const id = response?.headers?.get("X-Run-Id") || crypto.randomUUID();
      const sections: Run["sections"] = {};
      const run: Run = {
        id,
        name,
        time: new Date().toISOString(),
        ms: Math.round(performance.now() - started),
        http: response?.status ?? 0,
        status: data.error?.code ?? data.status ?? (response?.ok ? "completed" : "failed"),
        sections,
      };
      const o = data.orchestration,
        r = data.retrieval;
      if (o)
        sections.Orchestration = [
          "執行器：" + o.executor,
          "停止原因：" + o.stop_reason,
          "模型請求：" + o.model_requests + " 次，重試 " + (o.retries ?? 0) + " 次",
        ];
      if (o) run.steps = o.nodes.map((n) => ({ id: n.name, status: n.status, ms: n.elapsed_ms }));
      if (r)
        sections.RAG = [
          "索引：" + (r.index_version ?? "未提供"),
          "取回：Top-" + r.top_k,
          "證據覆蓋：" + r.covered + " / " + r.total,
          ...Object.entries(r.aspect_evidence ?? {}).map(
            ([key, ids]) => key + "：" + (ids.join(", ") || "缺證據"),
          ),
          ...(r.missing_aspects ?? []).map((a) => "缺少證據：" + a),
        ];
      const proposedSave = input === "/api/agent/plan-save" ? (body as PlanSaveProposal) : null;
      if (proposedSave?.tool_call)
        sections["Tool Calling"] = [
          (proposedSave.tool_call.source === "gemini" ? "Gemini 提議 · " : "本機規則提議 · ") +
            proposedSave.tool_call.name,
          "參數欄位：" + (proposedSave.tool_call.fields.join(", ") || "—"),
          proposedSave.status === "pending_approval"
            ? "等待你按「保存」；提案本身不寫入"
            : "未提出保存 · " + proposedSave.status,
        ];
      const tool = input === "/api/tool-use" ? (body as ToolUseResult) : data.tool_use;
      if (tool?.trace) {
        const trace = tool.trace;
        const args = (trace.model_proposal as { arguments?: object } | undefined)?.arguments;
        sections["Tool Calling"] = [
          (input === "/api/tool-use" ? "使用者確認流程" : "Host 固定流程") + " · " + tool.tool,
          "參數欄位：" +
            Object.keys(args ?? {})
              .filter((k) => ["course_id", "semester", "plan_note", "request_id"].includes(k))
              .join(", "),
          safeToolTrace(trace),
          trace.function_response ? "工具回應已封裝 · 無模型選用紀錄" : "未取得工具回應",
        ];
      }
      if (input.startsWith("/api/agent/memory")) {
        const decision =
          input.endsWith("/decide") && typeof init?.body === "string"
            ? JSON.parse(init.body).approved
              ? "批准請求"
              : "拒絕請求"
            : init?.method === "POST"
              ? "提案"
              : "讀取";
        sections.Memory = [
          decision + " · " + (data.action ?? "—") + " · " + run.status,
          "版本：" + (data.version ?? "—"),
        ];
        const proposed = (body as AgentMemoryResult | null)?.tool_call;
        if (proposed)
          sections["Tool Calling"] = [
            "Gemini 提議 · " + proposed.name,
            "參數欄位：" + (proposed.fields.join(", ") || "—"),
            "Host 寫入前檢查通過 · 等待你批准，批准前不寫入",
          ];
        if (decision === "批准請求" && data.status === "completed")
          sections.Write = [
            "更新 · 本機偏好記憶 · 版本 " + (data.version ?? "—"),
            "觸發：你按下批准",
          ];
      }
      if (Array.isArray(data.assignments) && input === "/api/agent/team") {
        sections["Multi-Agent"] = [
          "分工方式：" + (data.trace?.orchestration ?? "中央分工"),
          "模型請求：" + data.assignments.reduce((n, a) => n + a.model_requests, 0) + " 次",
          ...data.assignments.flatMap((a) => (a.usage ? [tokenLine(a.label, a.usage)] : [])),
        ];
        run.steps = data.assignments.map((a) => ({
          id: a.agent_id,
          label: a.label,
          status: a.status,
          ms: a.elapsed_ms,
          requests: a.model_requests,
        }));
        if (data.trace?.student_records_read)
          sections["Multi-Agent"].push("修課紀錄：已在本機讀取");
        if (data.trace?.approved_interests_read)
          sections.Memory = [
            "讀取已批准興趣：" + (data.trace.approved_interest_count ?? "—") + " 筆",
            "送至 Gemini：" + (data.trace.approved_interests_sent_to_gemini ? "是" : "否"),
          ];
      }
      if (input === "/api/semester-plan" && response?.ok) {
        const {
          terms = [],
          unscheduled = [],
          verification,
        } = body as Partial<SemesterPlanResponse>;
        const checks = verification?.checks ?? [];
        const total = (status: string) => checks.filter((c) => c.status === status).length;
        sections.Planner = [
          "執行方式：本機規則，沒有模型請求",
          "修課紀錄：已在本機讀取",
          "試排：" +
            terms.length +
            " 學期 · " +
            terms.reduce((n, t) => n + t.courses.length, 0) +
            " 門課，另有 " +
            unscheduled.length +
            " 門未排入",
          "規則檢查：通過 " +
            total("passed") +
            " 項、待確認 " +
            total("unknown") +
            " 項、未通過 " +
            total("failed") +
            " 項",
          "只產生預覽，未寫入計畫",
        ];
      }
      if (name === "保存計畫" && response?.ok) {
        const plan = body as {
          revision?: number;
          snapshot?: { terms?: { courses: unknown[] }[] };
        };
        const terms = plan.snapshot?.terms ?? [];
        sections.Write = [
          (planUpdate ? "更新" : "新增") +
            " · 本機 semester_plans.json · 版本 " +
            (plan.revision ?? "—"),
          "寫入 " +
            terms.length +
            " 學期 · " +
            terms.reduce((n, t) => n + t.courses.length, 0) +
            " 門課",
          "觸發：你按下保存；寫入由你的按鈕執行，模型不會直接寫入（Chat 提出的保存提案另列為「保存提案」）",
          "未送出選課 · 未傳送至 Gemini",
        ];
      }
      const safety: string[] = [];
      const raw = response?.headers?.get("X-Safety-Decisions");
      if (raw)
        for (const e of JSON.parse(raw) as {
          surface: string;
          decision: string;
          reason_code: string;
          count?: number;
        }[])
          safety.push(
            [e.surface, e.decision, e.reason_code, e.count].filter((v) => v != null).join(" · "),
          );
      if (Array.isArray(r?.missing_aspects))
        safety.push("證據檢查 · " + (r.missing_aspects?.length ? "缺少必要證據" : "覆蓋必要面向"));
      if (data.generation?.semantic_verification)
        safety.push("語意核對 · " + data.generation.semantic_verification.status);
      if (data.status === "pending_approval") safety.push("等待使用者批准");
      if (safety.length) sections.Safety = safety;
      runs.value = [run, ...runs.value].slice(0, 30);
    },
  };
}
