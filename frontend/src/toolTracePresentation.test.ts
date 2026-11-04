import { expect, test } from "vite-plus/test";
import { safeToolTrace } from "./toolTracePresentation";

test("Dev tool trace keeps execution status without private tool arguments or results", () => {
  const summary = safeToolTrace({
    model_proposal: {
      name: "save_plan_draft",
      arguments: { plan_note: "private note", request_id: "private-request" },
    },
    host_validation: "passed",
    tool_result: { persisted: true, replayed: false, plan_note: "private note" },
    function_response: { result: { plan_note: "private note" } },
    stop_code: null,
  });

  expect(summary).toContain('"tool": "save_plan_draft"');
  expect(summary).toContain('"host_validation": "passed"');
  expect(summary).toContain('"persisted": true');
  expect(summary).not.toContain("private note");
  expect(summary).not.toContain("private-request");
  expect(summary).not.toContain("arguments");
});
