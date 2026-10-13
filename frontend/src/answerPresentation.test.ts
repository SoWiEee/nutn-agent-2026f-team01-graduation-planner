import { expect, test } from "vite-plus/test";
import { queryFeedbackState, summarizeUserGeneration } from "./answerPresentation";
import type { AskResponse } from "./types";

test("query feedback never calls a refusal or failed generation a success", () => {
  expect(queryFeedbackState(false, "", null)).toBe("");
  expect(queryFeedbackState(true, "", null)).toBe("running");
  expect(queryFeedbackState(false, "connection failed", null)).toBe("error");
  expect(queryFeedbackState(false, "", { status: "answered", answer: "課綱回答" })).toBe("success");
  expect(queryFeedbackState(false, "", { status: "answered", answer: "" })).toBe("error");
  for (const status of ["insufficient_evidence", "unsupported"]) {
    expect(queryFeedbackState(false, "", { status })).toBe("warning");
  }
  for (const status of ["generation_failed", "tool_failed", "unknown"]) {
    expect(queryFeedbackState(false, "", { status, answer: "not a valid success" })).toBe("error");
  }
});

test("a called Gemini model is not reported as a completed answer after failure", () => {
  const response: AskResponse = {
    status: "generation_failed",
    generation: { mode: "gemini_enterprise", llm_actually_called: true },
  };
  expect(summarizeUserGeneration(response)).toBe("本次嘗試呼叫 Gemini，但未取得可用回答。");
  expect(summarizeUserGeneration({ ...response, status: "answered", answer: "已整理的回答" })).toBe(
    "本次使用 Gemini 根據課綱證據整理回答。",
  );
});
