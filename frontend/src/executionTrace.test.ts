import { it, expect, afterEach } from "vite-plus/test";
import { beginTrace, runs, clearRuns, enableTracing } from "./executionTrace";
import { presentStatus, share, traceLine } from "./runPresentation";
afterEach(() => enableTracing(false));
it("only captures opt-in requests and discards late results after clearing", () => {
  enableTracing(false);
  expect(beginTrace("/api/ask")).toBeUndefined();
  enableTracing(true);
  expect(beginTrace("/api/student-records")).toBeUndefined();
  const t = beginTrace("/api/ask");
  clearRuns();
  t?.finish(new Response(), {});
  expect(runs.value).toEqual([]);
});
it("keeps only safe metadata and correlates decisions to this response", () => {
  enableTracing(true);
  const headers = {
    "X-Run-Id": "run-a",
    "X-Safety-Decisions": JSON.stringify([
      { surface: "course_qa", reason_code: "pii_redacted", count: 1, decision: "allowed" },
    ]),
  };
  beginTrace("/api/ask")?.finish(new Response(null, { headers }), {
    answer: "secret",
    tool_use: {
      tool: "read_course_data",
      trace: {
        model_proposal: { name: "read_course_data", arguments: { course_id: "secret" } },
        function_response: { result: "secret" },
      },
    },
  });
  expect(runs.value[0]?.id).toBe("run-a");
  expect(JSON.stringify(runs.value)).not.toContain("secret");
  expect(runs.value[0]?.sections.Safety?.join()).toContain("pii_redacted");
  for (let i = 0; i < 30; i++)
    beginTrace("/api/agent/memory")?.finish(new Response(), {
      action: "read",
      version: i,
      interest: "secret",
    });
  expect(runs.value).toHaveLength(30);
  expect(JSON.stringify(runs.value)).not.toContain("secret");
  enableTracing(false);
  expect(runs.value).toHaveLength(0);
});
it("records a saved plan as a local write without its contents", () => {
  enableTracing(true);
  const plan = {
    revision: 2,
    title: "secret title",
    snapshot: { terms: [{ courses: [{ title: "secret" }] }, { courses: [] }] },
  };
  beginTrace("/api/semester-plans", { method: "POST" })?.finish(new Response(), {
    ...plan,
    revision: 1,
  });
  beginTrace("/api/semester-plans/plan-1", { method: "PUT" })?.finish(new Response(), plan);
  expect(beginTrace("/api/semester-plans/plan-1")).toBeUndefined();
  const [updated, created] = runs.value;
  expect(created?.sections.Write?.[0]).toContain("新增");
  expect(updated?.name).toBe("保存計畫");
  expect(updated?.sections.Write?.[0]).toContain("更新");
  expect(updated?.sections.Write?.[1]).toBe("寫入 2 學期 · 1 門課");
  expect(JSON.stringify(runs.value)).not.toContain("secret");
});
it("records what a trial plan checked without course names", () => {
  enableTracing(true);
  beginTrace("/api/semester-plan", { method: "POST" })?.finish(new Response(), {
    status: "conditional_preview",
    terms: [{ courses: [{ title: "secret" }] }, { courses: [] }],
    unscheduled: [{ title: "secret" }],
    verification: { checks: [{ status: "passed" }, { status: "unknown" }, { status: "passed" }] },
  });
  expect(runs.value[0]?.sections.Planner).toEqual([
    "執行方式：本機規則，沒有模型請求",
    "修課紀錄：已在本機讀取",
    "試排：2 學期 · 1 門課，另有 1 門未排入",
    "規則檢查：通過 2 項、待確認 1 項、未通過 0 項",
    "只產生預覽，未寫入計畫",
  ]);
  expect(JSON.stringify(runs.value)).not.toContain("secret");
});
it("shows the memory tool Gemini proposed by field name only, then the approved write", () => {
  enableTracing(true);
  beginTrace("/api/agent/memory", { method: "POST" })?.finish(new Response(), {
    status: "pending_approval",
    action: "add",
    version: 0,
    candidate_interest: "secret",
    tool_call: { name: "add_saved_interest", fields: ["value"] },
  });
  beginTrace("/api/agent/memory/decide", {
    method: "POST",
    body: JSON.stringify({ approved: true }),
  })?.finish(new Response(), {
    status: "completed",
    action: "add",
    version: 1,
    interest: "secret",
  });
  const [decided, proposed] = runs.value;
  expect(proposed?.sections["Tool Calling"]?.[0]).toBe("Gemini 提議 · add_saved_interest");
  expect(proposed?.sections["Tool Calling"]?.[1]).toBe("參數欄位：value");
  expect(decided?.sections.Write?.[0]).toContain("版本 1");
  expect(JSON.stringify(runs.value)).not.toContain("secret");
});
it("records who proposed a plan save and that the proposal itself writes nothing", () => {
  enableTracing(true);
  beginTrace("/api/agent/plan-save", { method: "POST" })?.finish(new Response(), {
    status: "pending_approval",
    title: "secret",
    model_requests: 1,
    message: "",
    tool_call: { name: "save_semester_plan", fields: ["title"], source: "gemini" },
  });
  const run = runs.value[0];
  expect(run?.name).toBe("保存提案");
  expect(run?.sections["Tool Calling"]).toEqual([
    "Gemini 提議 · save_semester_plan",
    "參數欄位：title",
    "等待你按「保存」；提案本身不寫入",
  ]);
  expect(JSON.stringify(runs.value)).not.toContain("secret");
});
it("keeps each agent's time as a step and labels the run in plain words", () => {
  enableTracing(true);
  beginTrace("/api/agent/team")?.finish(new Response(), {
    status: "integrated",
    run_id: "run-t",
    trace: { orchestration: "centralized_parallel", student_records_read: true },
    assignments: [
      {
        agent_id: "learning_advisor",
        label: "方向顧問",
        status: "completed",
        model_requests: 2,
        elapsed_ms: 8000,
        usage: {
          input_tokens: 12345,
          cached_input_tokens: null,
          output_tokens: 80,
          thinking_tokens: 20,
          total_tokens: 12445,
        },
      },
      {
        agent_id: "course_evidence",
        label: "課綱證據",
        status: "failed",
        model_requests: 0,
        elapsed_ms: 4,
      },
    ],
  });
  const run = runs.value[0]!;
  expect(run.sections["Multi-Agent"]).toContain("模型請求：2 次");
  expect(run.sections["Multi-Agent"]).toContain("修課紀錄：已在本機讀取");
  expect(run.sections["Multi-Agent"]).toContain(
    "方向顧問 Token：輸入 12,345（快取 —）、輸出 80、思考 20、總計 12,445",
  );
  expect(run.steps?.map((step) => [step.id, step.status, step.ms])).toEqual([
    ["learning_advisor", "completed", 8000],
    ["course_evidence", "failed", 4],
  ]);
  expect(share(8000, run.steps!)).toBe("100%");
  expect(share(4, run.steps!)).toBe("1%");
  expect(presentStatus(run.status)).toMatchObject({ label: "已整合回覆", tone: "ok" });
  expect(presentStatus("completed", 500).tone).toBe("fail");
  expect(presentStatus("new_code")).toMatchObject({ label: "new_code", tone: "wait" });
  expect(presentStatus("generation_failed")).toMatchObject({
    label: "生成失敗，未作答",
    tone: "fail",
  });
  expect(traceLine("送至 Gemini：是")).toEqual({ kind: "pair", term: "送至 Gemini", value: "是" });
});
