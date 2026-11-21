// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { afterEach, expect, test, vi } from "vite-plus/test";
import SemesterPlanner from "./SemesterPlanner.vue";
import type { SavedSemesterPlan } from "../types";

const cleanups: (() => void)[] = [];
afterEach(() => {
  cleanups.splice(0).forEach((cleanup) => cleanup());
  vi.unstubAllGlobals();
});

async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await nextTick();
}

function savedPlan(): SavedSemesterPlan {
  return {
    id: "a",
    title: "原計畫",
    learning_goal: "探索互動作品",
    revision: 1,
    stale: false,
    created_at: "2026-11-04T00:00:00Z",
    updated_at: "2026-11-04T00:00:00Z",
    basis_version: "a".repeat(64),
    options: { max_credits: 15, term_count: 2, start_term: "115-1", completed_course_ids: [] },
    assignments: {},
    snapshot: {
      status: "conditional_preview",
      basis_version: "a".repeat(64),
      cohort: 112,
      start_term: "115-1",
      max_credits: 15,
      term_count: 2,
      history_terms: ["114-1", "114-2"],
      history_source: { title: "合成歷史", url: "https://example.test/history" },
      terms: [
        { term: "115-1", status: "conditional", total_credits: 0, courses: [] },
        { term: "115-2", status: "conditional", total_credits: 0, courses: [] },
      ],
      pending_confirmation: [],
      unscheduled: [],
      unresolved_requirements: [],
      warnings: [],
    },
  };
}

test("the saved-plan menu opens deletion confirmation without deleting the plan", async () => {
  const original = savedPlan();
  const requests: RequestInit[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (path === "/api/sources")
        return Response.json({ offering_history: { covered_terms: ["114-1"] } });
      if (path === "/api/preferences") return Response.json({ entry_year: 112 });
      if (path === "/api/semester-plans") return Response.json({ plans: [original] });
      if (path === "/api/semester-plans/a") {
        if (init) requests.push(init);
        return Response.json(original);
      }
      throw new Error(`Unexpected request: ${path}`);
    }),
  );
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(SemesterPlanner, { courses: [] }).use(createPinia());
  app.mount(root);
  cleanups.push(() => {
    app.unmount();
    root.remove();
  });
  await settle();
  root.querySelector<HTMLButtonElement>(".saved-plans button")!.click();
  await settle();
  const trigger = root.querySelector<HTMLButtonElement>('[data-slot="menu-trigger"]')!;
  trigger.click();
  await settle();
  const menu = document.querySelector('[role="menu"]')!;
  const entries = [...menu.querySelectorAll<HTMLElement>('[role="menuitem"]')];
  expect(entries.map((item) => item.textContent?.trim())).toEqual(["匯出已保存版本", "刪除計畫"]);
  entries[1]!.click();
  await settle();
  expect(root.textContent).toContain("確認刪除這份計畫");
  expect(requests.some((request) => request.method === "DELETE")).toBe(false);
  const cancel = [...root.querySelectorAll("button")].find(
    (button) => button.textContent?.trim() === "取消刪除",
  )!;
  cancel.click();
  await settle();
  expect(root.textContent).not.toContain("確認刪除這份計畫");
  expect(requests.some((request) => request.method === "DELETE")).toBe(false);
});

test.each(["success", "failure"])(
  "a delayed library %s cannot replace a newer post-save library",
  async (oldOutcome) => {
    let resolveOld!: (value: Response) => void;
    const oldResponse = new Promise<Response>((resolve) => (resolveOld = resolve));
    const original = savedPlan();
    let current = original;
    let reads = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string, init?: RequestInit) => {
        if (path === "/api/sources")
          return Response.json({ offering_history: { covered_terms: ["114-1", "114-2"] } });
        if (path === "/api/preferences")
          return Response.json({
            version: 0,
            entry_year: 112,
            max_credits: 15,
            term_count: 2,
            start_term: "115-1",
          });
        if (path === "/api/semester-plans") {
          reads++;
          if (reads === 2) return oldResponse;
          return Response.json({ plans: [current, { ...current, id: "b", title: "另一份" }] });
        }
        if (path === "/api/semester-plans/a") {
          if (init?.method === "PUT") {
            const payload = JSON.parse(String(init.body));
            current = {
              ...original,
              revision: 2,
              title: payload.title,
              learning_goal: payload.learning_goal,
            };
          }
          return Response.json(current);
        }
        throw new Error(`Unexpected request: ${path}`);
      }),
    );
    const root = document.createElement("div");
    document.body.append(root);
    const app = createApp(SemesterPlanner, { courses: [] }).use(createPinia());
    app.mount(root);
    cleanups.push(() => {
      app.unmount();
      root.remove();
    });
    await settle();
    await settle();

    root.querySelector<HTMLButtonElement>(".plan-comparison header button")!.click();
    await settle();
    root.querySelector<HTMLButtonElement>(".saved-plans button")!.click();
    await settle();
    const title = root.querySelector<HTMLInputElement>("#semester-plan-title")!;
    title.value = "更新後計畫";
    title.dispatchEvent(new Event("input"));
    const goal = root.querySelector<HTMLTextAreaElement>("#semester-plan-goal")!;
    expect(goal.value).toBe("探索互動作品");
    goal.value = "優先實作成果";
    goal.dispatchEvent(new Event("input"));
    await nextTick();
    const save = [...root.querySelectorAll<HTMLButtonElement>(".plan-editor button")].find(
      (button) => button.textContent?.trim() === "保存修改",
    )!;
    expect(save.disabled).toBe(false);
    save.click();
    await settle();
    await settle();
    expect(current.learning_goal).toBe("優先實作成果");
    root.querySelector<HTMLButtonElement>("#compare-plan-a")!.click();
    await nextTick();
    expect(document.body.querySelector(".comparison-select-content")?.textContent).toContain(
      "更新後計畫 · 第 2 版",
    );

    resolveOld(
      oldOutcome === "success"
        ? Response.json({ plans: [original, { ...original, id: "b", title: "另一份" }] })
        : Response.json({ error: "過期請求失敗" }, { status: 503 }),
    );
    await settle();
    await settle();
    expect(document.body.querySelector(".comparison-select-content")?.textContent).toContain(
      "更新後計畫 · 第 2 版",
    );
    expect(root.querySelector(".plan-comparison")?.textContent).not.toContain("計畫清單載入失敗");
    expect(reads).toBe(3);
  },
);
