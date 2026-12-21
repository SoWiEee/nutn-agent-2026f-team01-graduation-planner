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
