import { it, expect, afterEach } from "vite-plus/test";
import { beginTrace, runs, clearRuns, enableTracing } from "./executionTrace";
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
