import { expect, test } from "vite-plus/test";
import { summarizeUserGeneration } from "./answerPresentation";
import type { AskResponse } from "./types";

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
