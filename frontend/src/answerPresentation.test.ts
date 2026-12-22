import { expect, test } from "vite-plus/test";
import {
  generationFailureMessage,
  presentedAnswer,
  queryFeedbackState,
  selectedFailedEvidence,
  summarizeUserGeneration,
  visibleAnswerReason,
} from "./answerPresentation";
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

test("failed Gemini output stays hidden and shows only selected public evidence", () => {
  const failed: AskResponse = {
    ...responseFixture("generation_failed", "未核對的模型文字", 3),
    generation: {
      mode: "gemini_enterprise",
      llm_actually_called: true,
      diagnostics: { stage: "semantic_verification", category: "semantic_rejected" },
    },
    retrieval: {
      covered: 1,
      total: 1,
      missing_aspects: [],
      candidates: [
        {
          chunk_id: "cg-topics",
          locator: "課程內容",
          text: "課綱主題",
          selected: true,
          supported_aspects: ["course_topics"],
          bm25_score: 1,
          tfidf_cosine_score: 1,
          rrf_score: 1,
        },
        {
          chunk_id: "other",
          locator: "其他",
          text: "未選片段",
          selected: false,
          supported_aspects: [],
          bm25_score: 0,
          tfidf_cosine_score: 0,
          rrf_score: 0,
        },
      ],
    },
  };
  expect(queryFeedbackState(false, "", failed)).toBe("error");
  expect(presentedAnswer(failed)).toBeNull();
  expect(generationFailureMessage(failed)).toContain("未通過課綱證據核對");
  expect(selectedFailedEvidence(failed).map((item) => item.chunk_id)).toEqual(["cg-topics"]);
  expect(selectedFailedEvidence({ ...failed, status: "answered" })).toEqual([]);
  expect(
    visibleAnswerReason({ ...failed, reason: "provider internal exception text" }, false),
  ).toBe("");
  expect(visibleAnswerReason({ ...failed, reason: "provider internal exception text" }, true)).toBe(
    "",
  );
});

test("provider and format failures have distinct user explanations", () => {
  const failed = responseFixture("generation_failed", undefined, 3);
  for (const [category, phrase] of [
    ["temporary_service", "服務暫時"],
    ["configuration", "設定或存取權限"],
    ["out_of_credit", "預付額度用完"],
    ["format_invalid", "格式或引用"],
  ]) {
    const response: AskResponse = {
      ...failed,
      generation: {
        mode: "gemini_enterprise",
        llm_actually_called: true,
        diagnostics: { stage: "semantic_verification", category },
      },
    };
    expect(generationFailureMessage(response)).toContain(phrase);
  }
});
