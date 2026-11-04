import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import OrchestrationPanel from "./OrchestrationPanel.vue";
import type { Orchestration } from "../types";

const orchestration: Orchestration = {
  executor: "manual",
  run_id: "run-42",
  framework_version: null,
  elapsed_ms: 31,
  nodes: [
    { name: "classify", status: "completed", elapsed_ms: 4 },
    { name: "retrieve", status: "completed", elapsed_ms: 12 },
  ],
  stop_reason: "answered",
  model_requests: 1,
  retries: 0,
};

test("developer selector is native, disabled during a request, and does not claim switching runs", async () => {
  const html = await renderToString(
    createSSRApp(OrchestrationPanel, {
      modelValue: "langgraph",
      disabled: true,
      orchestration: null,
    }),
  );

  expect(html).toContain("<fieldset disabled");
  expect(html).toContain('type="radio"');
  expect(html).toContain('value="langgraph" checked');
  expect(html).toContain("切換只影響下一次提問，不會立即執行");
  expect(html).toContain("Gemini");
  expect(html).not.toContain("LIVE");
});

test("latest result uses response executor and preserves node order", async () => {
  const html = await renderToString(
    createSSRApp(OrchestrationPanel, {
      modelValue: "langgraph",
      disabled: false,
      orchestration,
      resultsOnly: true,
    }),
  );

  expect(html).toContain("最近一次結果 · manual");
  expect(html).toContain("run-42");
  expect(html).toContain("不適用");
  expect(html).toContain("31 ms");
  expect(html).toContain("answered");
  expect(html).toContain("模型請求");
  expect(html).not.toContain("下一次提問的執行方式");
  expect(html.indexOf("classify")).toBeLessThan(html.indexOf("retrieve"));
});

test("missing retry count is zero only for a run without model requests", async () => {
  const withoutModel = await renderToString(
    createSSRApp(OrchestrationPanel, {
      modelValue: "manual",
      disabled: false,
      orchestration: { ...orchestration, model_requests: 0, retries: null },
      resultsOnly: true,
    }),
  );
  const withModel = await renderToString(
    createSSRApp(OrchestrationPanel, {
      modelValue: "manual",
      disabled: false,
      orchestration: { ...orchestration, model_requests: 1, retries: null },
      resultsOnly: true,
    }),
  );
  expect(withoutModel).toMatch(/重試<\/dt><dd[^>]*>0<\/dd>/);
  expect(withModel).toContain("未提供");
});
