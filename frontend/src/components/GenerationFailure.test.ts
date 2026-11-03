import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import GenerationFailure from "./GenerationFailure.vue";
import type { AskResponse } from "../types";

test("mock semantic rejection renders recovery controls and public evidence without rejected answer", async () => {
  const response: AskResponse = {
    status: "generation_failed",
    answer: "未驗證的模型回答，不可顯示",
    generation: {
      mode: "gemini_enterprise",
      llm_actually_called: true,
      diagnostics: { stage: "semantic_verification", category: "semantic_rejected" },
    },
    orchestration: {
      executor: "manual",
      run_id: "mock-run",
      framework_version: null,
      elapsed_ms: 10,
      nodes: [],
      stop_reason: "generation_failed",
      model_requests: 2,
      retries: 0,
    },
    retrieval: {
      covered: 1,
      total: 1,
      missing_aspects: [],
      candidates: [
        {
          chunk_id: "cg-topics",
          locator: "課程內容",
          text: "圖學主題包含幾何轉換。",
          selected: true,
          supported_aspects: ["course_topics"],
          bm25_score: 1,
          tfidf_cosine_score: 1,
          rrf_score: 1,
        },
        {
          chunk_id: "other",
          locator: "其他",
          text: "非選用片段",
          selected: false,
          supported_aspects: [],
          bm25_score: 0,
          tfidf_cosine_score: 0,
          rrf_score: 0,
        },
      ],
    },
  };
  const html = await renderToString(
    createSSRApp(GenerationFailure, {
      response,
      sourceUrl: "https://example.edu/syllabus",
    }),
  );
  expect(html).toContain("未通過課綱證據核對");
  expect(html).toContain("原問題已保留");
  expect(html).toContain("本機課綱證據");
  expect(html).toContain("圖學主題包含幾何轉換");
  expect(html).toContain("查看官方課綱");
  expect(html).toContain("重新查詢");
  expect(html).toContain("修改問題");
  expect(html).not.toContain("未驗證的模型回答");
  expect(html).not.toContain("非選用片段");
});
