// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, expect, test, vi } from "vite-plus/test";
import SemesterPlanner from "./SemesterPlanner.vue";
import type { Course, PlannedCourseCandidate, SavedSemesterPlan } from "../types";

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

function openPlanEditor(root: HTMLElement) {
  const button = [...root.querySelectorAll<HTMLButtonElement>("button")].find(
    (item) => item.textContent?.trim() === "查看與調整計畫",
  );
  if (!button) throw new Error("Saved summary is not available");
  button.click();
}

test("an exploratory task without courses saves its goal and consumes the task link", async () => {
  const saved = savedPlan();
  const learningGoal = "先整理感興趣的課綱主題";
  const fetch = vi.fn(async (path: string, init?: RequestInit) => {
    if (path === "/api/study-tasks/explore")
      return Response.json({
        title: "探索方向",
        goal: learningGoal,
        selected_course_ids: [],
        confirmed_priority: "required_first",
      });
    if (path === "/api/sources") return Response.json({ offering_history: { covered_terms: [] } });
    if (path === "/api/preferences")
      return Response.json({
        entry_year: 112,
        max_credits: 15,
        term_count: 2,
        start_term: "115-1",
      });
    if (path === "/api/semester-plan") return Response.json(saved.snapshot);
    if (path === "/api/semester-plans" && init?.method === "POST") {
      posted = true;
      return Response.json({ ...saved, learning_goal: learningGoal });
    }
    // After saving, the library refresh stalls: the new plan must already be listed.
    if (path === "/api/semester-plans")
      return posted ? new Promise<Response>(() => {}) : Response.json({ plans: [] });
    throw new Error(`Unexpected request: ${path}`);
  });
  let posted = false;
  vi.stubGlobal("fetch", fetch);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/plan", component: { render: () => null } }],
  });
  await router.push("/plan?task_id=explore");
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(SemesterPlanner, { courses: [] }).use(createPinia()).use(router);
  app.mount(root);
  cleanups.push(() => {
    app.unmount();
    root.remove();
  });
  await vi.waitFor(() => {
    expect(root.textContent).toContain("接續任務「探索方向」");
    expect(
      root.querySelector<HTMLButtonElement>(".planner-options button[type=submit]")?.disabled,
    ).toBe(false);
  });
  root.querySelector<HTMLFormElement>(".planner-options")!.requestSubmit();
  await vi.waitFor(() => {
    expect(root.querySelector<HTMLTextAreaElement>("#semester-plan-goal")?.value).toBe(
      learningGoal,
    );
    expect(router.currentRoute.value.query.task_id).toBeUndefined();
  });
  [...root.querySelectorAll("button")]
    .find((button) => button.textContent?.trim() === "保存計畫")!
    .click();
  await vi.waitFor(() => expect(router.currentRoute.value.fullPath).toBe("/plan?plan_id=a"));
  const save = fetch.mock.calls.find(
    ([path, init]) => path === "/api/semester-plans" && init?.method === "POST",
  );
  expect(JSON.parse(save?.[1]?.body as string).learning_goal).toBe(learningGoal);
  await vi.waitFor(() => {
    expect(root.querySelector(".saved-plans")?.textContent).toContain(saved.title);
    expect(root.textContent).not.toContain("尚未保存計畫");
  });
});

test("a recent-plan URL loads its exact plan and shows selected course placement and recovery", async () => {
  const original = savedPlan();
  const candidate = (course_key: string, title: string): PlannedCourseCandidate => ({
    course_key,
    code: null,
    title,
    credits: 3,
    category: "public_catalog",
    basis: "public_catalog",
    record_status: "no_matching_record",
    eligible_semesters: ["1"],
    offerings: [],
  });
  const graphics = candidate("public:computer-graphics", "計算機圖學");
  const mining = candidate("public:data-mining", "資料探勘");
  const selected = ["computer-graphics", "data-mining"];
  const linked: SavedSemesterPlan = {
    ...original,
    id: "b",
    title: "指定計畫",
    options: { ...original.options, selected_course_ids: selected },
    snapshot: {
      ...original.snapshot,
      selected_course_ids: selected,
      terms: [
        { term: "115-1", status: "conditional", total_credits: 3, courses: [graphics] },
        { term: "115-2", status: "conditional", total_credits: 0, courses: [] },
      ],
      unscheduled: [{ ...mining, reason: "學分上限不足，尚未排入。" }],
    },
  };
  const courses: Course[] = selected.map((id, index) => ({
    course_id: id,
    title: index ? "資料探勘" : "計算機圖學",
    title_en: "",
    course_code: "",
    credits: 3,
    category: "系選修",
    term: "115-1",
    url: "https://example.test/syllabus",
  }));
  const fetch = vi.fn(async (path: string, init?: RequestInit) => {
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
    if (path === "/api/semester-plans") return Response.json({ plans: [original, linked] });
    if (path === "/api/semester-plans/a") return Response.json(original);
    if (path === "/api/semester-plans/b") return Response.json(linked);
    throw new Error(`Unexpected request: ${path} ${init?.method ?? "GET"}`);
  });
  vi.stubGlobal("fetch", fetch);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { render: () => null } }],
  });
  await router.push("/plan?plan_id=b&task_id=obsolete");
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(SemesterPlanner, { courses }).use(createPinia()).use(router);
  app.mount(root);
  cleanups.push(() => {
    app.unmount();
    root.remove();
  });
  await vi.waitFor(() => expect(root.querySelector(".saved-summary")).not.toBeNull());
  openPlanEditor(root);
  await nextTick();
  expect(root.querySelector<HTMLInputElement>("#semester-plan-title")?.value).toBe("指定計畫");
  await vi.waitFor(() => expect(router.currentRoute.value.fullPath).toBe("/plan?plan_id=b"));
  expect(fetch.mock.calls.some(([path]) => path.startsWith("/api/study-tasks/"))).toBe(false);
  const outcomes = root.querySelector(".planner-selected-outcomes")!;
  expect(outcomes.textContent).toContain("計算機圖學已排入 115-1 學期");
  expect(outcomes.textContent).toContain("資料探勘未排入：學分上限不足，尚未排入。");
  const settings = [...outcomes.querySelectorAll<HTMLButtonElement>("button")].find((button) =>
    button.textContent?.includes("調整規劃設定"),
  )!;
  settings.click();
  await nextTick();
  expect(document.activeElement).toBe(root.querySelector(".planner-options input"));
  [...root.querySelectorAll<HTMLButtonElement>("button")]
    .find((button) => button.textContent?.trim() === "返回候選結果")!
    .click();
  await nextTick();
  const title = root.querySelector<HTMLInputElement>("#semester-plan-title")!;
  title.value = "尚未保存的修改";
  title.dispatchEvent(new Event("input", { bubbles: true }));
  await nextTick();
  await router.push("/plan?plan_id=a");
  await vi.waitFor(() => expect(document.querySelector('[role="alertdialog"]')).not.toBeNull());
  document.querySelectorAll<HTMLButtonElement>('[data-slot="alert-dialog-close"]')[0]!.click();
  await vi.waitFor(() => expect(router.currentRoute.value.query.plan_id).toBe("b"));
  expect(title.value).toBe("尚未保存的修改");
  expect(fetch.mock.calls.filter(([path]) => path === "/api/semester-plans/a")).toHaveLength(0);
  await router.push("/plan?plan_id=a");
  await vi.waitFor(() => expect(document.querySelector('[role="alertdialog"]')).not.toBeNull());
  document.querySelectorAll<HTMLButtonElement>('[data-slot="alert-dialog-close"]')[1]!.click();
  await vi.waitFor(() =>
    expect(root.querySelector(".saved-summary h3")?.textContent).toBe("原計畫"),
  );
  expect(fetch.mock.calls.filter(([path]) => path === "/api/semester-plans/b")).toHaveLength(1);
  expect(fetch.mock.calls.filter(([path]) => path === "/api/semester-plans/a")).toHaveLength(1);
  expect(fetch.mock.calls.every(([, init]) => !init?.method || init.method === "GET")).toBe(true);
});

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
  openPlanEditor(root);
  await settle();
  const trigger = root.querySelector<HTMLButtonElement>('[data-slot="menu-trigger"]')!;
  trigger.click();
  await settle();
  const menu = document.querySelector('[role="menu"]')!;
  const entries = [...menu.querySelectorAll<HTMLElement>('[role="menuitem"]')];
  expect(entries.map((item) => item.textContent?.trim())).toEqual([
    "列印或存成 PDF",
    "下載 JSON 備份",
    "刪除計畫",
  ]);
  entries[2]!.click();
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
            const payload = JSON.parse(init.body as string);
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
    openPlanEditor(root);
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

test("a saved plan with (二) before (一) gets a notice, and each course shows its official term", async () => {
  const original = savedPlan();
  const calculus = (part: "一" | "二", curriculum_term: string): PlannedCourseCandidate => ({
    course_key: `professional_required:${part}`,
    code: part,
    title: `微積分(${part})`,
    credits: 3,
    category: "professional_required",
    basis: "exact_title_and_credits",
    record_status: "no_matching_record",
    curriculum_term,
    eligible_semesters: ["1", "2"],
    offerings: [],
  });
  const first = calculus("一", "大一上");
  const second = calculus("二", "大一下");
  const inOrder = [first, second];
  const plan = (id: string, courses: PlannedCourseCandidate[]): SavedSemesterPlan => ({
    ...original,
    id,
    snapshot: {
      ...original.snapshot,
      terms: courses.map((course, index) => ({
        term: `115-${index + 1}`,
        status: "conditional",
        total_credits: 3,
        courses: [course],
      })),
      unscheduled: [],
    },
  });
  const plans = [plan("a", inOrder), plan("b", [second, first])];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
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
      if (path === "/api/semester-plans") return Response.json({ plans });
      const saved = plans.find((item) => path === `/api/semester-plans/${item.id}`);
      if (saved) return Response.json(saved);
      throw new Error(`Unexpected request: ${path}`);
    }),
  );
  for (const [id, warned] of [
    ["b", true],
    ["a", false],
  ] as const) {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/:pathMatch(.*)*", component: { render: () => null } }],
    });
    await router.push(`/plan?plan_id=${id}`);
    const root = document.createElement("div");
    document.body.append(root);
    const app = createApp(SemesterPlanner, { courses: [] }).use(createPinia()).use(router);
    app.mount(root);
    cleanups.push(() => {
      app.unmount();
      root.remove();
    });
    await vi.waitFor(() => expect(root.querySelector(".planned-term")).not.toBeNull());
    expect(root.querySelector(".planned-terms")!.textContent).toContain("專業必修 · 大一下");
    expect(root.querySelector(".order-notice")?.textContent?.includes("微積分(二)") ?? false).toBe(
      warned,
    );
  }
});
