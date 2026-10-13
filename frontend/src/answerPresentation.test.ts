import { expect, test } from "vite-plus/test";
import { queryFeedbackState, summarizeUserGeneration } from "./answerPresentation";
import type { AskResponse } from "./types";

function responseFixture(status: string, answer?: string, modelRequests = 0): AskResponse {
  const nodes = ["prepare", "read_course", "retrieve", "evidence_gate", "generate"];
  const stopAt: Record<string, number> = {
    unsupported: 1,
    tool_failed: 2,
    insufficient_evidence: 4,
  };
  const names = nodes.slice(0, stopAt[status] ?? nodes.length);
  return {
    status,
    answer,
    orchestration: {
      executor: "manual",
      run_id: "fixture-run",
      framework_version: null,
      elapsed_ms: 5,
      nodes: names.map((name, index) => ({
        name,
        status: index === names.length - 1 ? status : "passed",
        elapsed_ms: 1,
      })),
      stop_reason: status,
      model_requests: modelRequests,
      retries: 0,
    },
  };
}

test("query feedback never calls a refusal or failed generation a success", () => {
  expect(queryFeedbackState(false, "", null)).toBe("");
  expect(queryFeedbackState(true, "", null)).toBe("running");
  expect(queryFeedbackState(false, "connection failed", null)).toBe("error");
  expect(queryFeedbackState(false, "", responseFixture("answered", "課綱回答"))).toBe("success");
  expect(queryFeedbackState(false, "", responseFixture("answered", ""))).toBe("error");
  for (const status of ["insufficient_evidence", "unsupported"]) {
    expect(queryFeedbackState(false, "", responseFixture(status))).toBe("warning");
  }
  for (const status of ["generation_failed", "tool_failed", "unknown"]) {
    expect(queryFeedbackState(false, "", responseFixture(status, "not a valid success"))).toBe(
      "error",
    );
  }
});

test("a called Gemini model is not reported as a completed answer after failure", () => {
  const response: AskResponse = {
    ...responseFixture("generation_failed", undefined, 1),
    generation: { mode: "gemini_enterprise", llm_actually_called: true },
  };
  expect(summarizeUserGeneration(response)).toBe("本次嘗試呼叫 Gemini，但未取得可用回答。");
  expect(
    summarizeUserGeneration({
      ...responseFixture("answered", "已整理的回答", 1),
      generation: response.generation,
    }),
  ).toBe("本次使用 Gemini 根據課綱證據整理回答。");
});
