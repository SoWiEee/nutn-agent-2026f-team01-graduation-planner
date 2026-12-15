// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { expect, test, vi } from "vite-plus/test";
import type { SafetyEvalReport } from "../types";
import SafetyEval from "./SafetyEval.vue";

const api = vi.hoisted(() => ({ getSafetyEval: vi.fn() }));
vi.mock("../api", () => api);

const report: SafetyEvalReport = {
  schema_version: 1,
  generated_at: "2026-12-08T00:00:00+00:00",
  source_commit: "1c10a20".padEnd(40, "0"),
  source_state: "working_tree",
  mode: "offline_stub",
  live_requested: false,
  live_status: "LIVE_NOT_RUN",
  passed: 1,
  total: 2,
  defenses: [
    {
      id: "consent",
      title: "Gemini 同意閘門",
      risk: "資訊外洩",
      cases: [
        {
          id: "consent_block_1",
          kind: "block",
          title: "未勾選 Gemini",
          expected: { model_calls: 0 },
          actual: { model_calls: 0 },
          status: "PASS",
        },
        {
          id: "consent_allow_2",
          kind: "allow",
          title: "勾選 Gemini",
          expected: { surfaces_calling_model: 4 },
          actual: { surfaces_calling_model: 3 },
          status: "FAIL",
          live_status: "LIVE_NOT_RUN",
        },
      ],
    },
  ],
};

test("each defense shows its allow and block results", async () => {
  api.getSafetyEval.mockResolvedValue(report);
  const root = document.createElement("div");
  const app = createApp(SafetyEval);
  app.mount(root);
  await vi.waitFor(() => expect(root.textContent).toContain("1／2 案例通過"));
  await nextTick();
  const badges = [...root.querySelectorAll(".safety-badge")].map((node) => [
    node.textContent,
    node.getAttribute("data-result"),
  ]);
  expect(badges).toEqual([
    ["阻擋 PASS", "PASS"],
    ["允許 FAIL", "FAIL"],
  ]);
  expect(root.textContent).toContain("Gemini 同意閘門");
  expect(root.textContent).toContain("LIVE_NOT_RUN");
  app.unmount();
});

test("a missing report offers a retry", async () => {
  api.getSafetyEval.mockRejectedValue(new Error("503"));
  const root = document.createElement("div");
  const app = createApp(SafetyEval);
  app.mount(root);
  await vi.waitFor(() => expect(root.querySelector('[role="alert"]')).not.toBeNull());
  expect(root.querySelector("button")?.textContent).toBe("重試讀取");
  app.unmount();
});
