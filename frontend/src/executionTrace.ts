import { shallowRef } from "vue";
import type { AskResponse, CentralAgentResponse, AgentMemoryResult, ToolUseResult } from "./types";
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
  }),
);
type Run = {
  id: string;
  time: string;
  name: string;
  ms: number;
  http: number;
  status: string;
  sections: Record<string, string[]>;
};
export const runs = shallowRef<Run[]>([]);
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
  const name = paths.get(input);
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
          o.executor + " · " + o.run_id,
          o.stop_reason + " · 模型請求 " + o.model_requests + " · 重試 " + (o.retries ?? 0),
          ...o.nodes.map((n) => n.name + " · " + n.status + " · " + n.elapsed_ms + " ms"),
        ];
      if (r)
        sections.RAG = [
          (r.index_version ?? "索引未提供") + " · Top-" + r.top_k,
          "證據覆蓋 " + r.covered + " / " + r.total,
          ...Object.entries(r.aspect_evidence ?? {}).map(
            ([key, ids]) => key + " · " + (ids.join(", ") || "缺證據"),
          ),
          ...(r.missing_aspects ?? []).map((a) => "缺少 " + a),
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
          "版本 " + (data.version ?? "—"),
        ];
      }
      if (Array.isArray(data.assignments) && input === "/api/agent/team") {
        sections["Multi-Agent"] = [
          (data.trace?.orchestration ?? "中央分工") + " · " + data.run_id,
          ...data.assignments.map(
            (a) =>
              "↳ " +
              a.agent_id +
              " · " +
              a.status +
              " · " +
              a.elapsed_ms +
              " ms · 模型 " +
              a.model_requests +
              " 次",
          ),
        ];
        if (data.trace?.approved_interests_read)
          sections.Memory = [
            "讀取已批准興趣 · " + (data.trace.approved_interest_count ?? "—") + " 筆",
            "送至 Gemini：" + (data.trace.approved_interests_sent_to_gemini ? "是" : "否"),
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
