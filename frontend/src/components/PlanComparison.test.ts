// @vitest-environment happy-dom
import { createApp, h, nextTick, ref } from "vue";
import { afterEach, expect, test, vi } from "vite-plus/test";
import type {
  PlanComparisonCourse,
  PlanComparisonResponse,
  PlanComparisonStatistics,
  SavedSemesterPlanSummary,
} from "../types";
import PlanComparison from "./PlanComparison.vue";

const plans: SavedSemesterPlanSummary[] = ["a", "b", "c"].map((id) => ({
  id,
  title: `計畫 ${id}`,
  revision: 1,
  stale: false,
  updated_at: "2026-11-02T00:00:00Z",
}));
function statistics(id: string): PlanComparisonStatistics {
  return {
    id,
    title: `計畫 ${id}`,
    revision: 1,
    stale: false,
    basis_version: "a".repeat(64),
    start_term: "115-1",
    term_count: 2,
    max_credits: 24,
    terms: [
      { term: "115-1", credits: 6 },
      { term: "115-2", credits: 0 },
    ],
    total_credits: 6,
    average_credits: 3,
    maximum_credits: 6,
    minimum_credits: 0,
    population_stddev: 3,
    unscheduled_count: 1,
  };
}
function course(type: PlanComparisonCourse["type"], key = type): PlanComparisonCourse {
  return {
    course_key: `required:${key}`,
    title: "同名課程",
    credits: 3,
    title_a: "同名課程",
    title_b: "同名課程",
    credits_a: 3,
    credits_b: 3,
    present_a: type !== "only_b",
    present_b: type !== "only_a",
    term_a: type === "scheduled" || type === "only_b" ? null : "115-1",
    term_b: type === "unscheduled" || type === "only_a" ? null : "115-2",
    type,
    metadata_changed: false,
  };
}
function response(courses: PlanComparisonCourse[] = []): PlanComparisonResponse {
  return {
    plan_a: statistics("a"),
    plan_b: statistics("b"),
    same_horizon: true,
    warnings: [],
    courses,
    term_comparison: [
      { term: "115-1", credits_a: 6, credits_b: 0 },
      { term: "115-2", credits_a: 0, credits_b: null },
    ],
    difference_count: courses.filter((c) => c.type !== "unchanged" || c.metadata_changed).length,
    notice: "學分分布不等於課程難度，不判定哪份較好，也不是畢業資格認定。",
  };
}
const cleanups: (() => void)[] = [];
afterEach(() => {
  cleanups.splice(0).forEach((cleanup) => cleanup());
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
async function flush() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await nextTick();
}
async function mount(
  overrides: {
    plans?: SavedSemesterPlanSummary[];
    loading?: boolean;
    error?: string;
    onRefresh?: () => void;
  } = {},
) {
  const props = ref({ plans, loading: false, error: "", ...overrides });
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp({ render: () => h(PlanComparison, props.value) });
  app.mount(root);
  let mounted = true;
  const unmount = () => {
    if (mounted) app.unmount();
    mounted = false;
    root.remove();
  };
  cleanups.push(unmount);
  async function select(a = "a", b = "b") {
    for (const [selector, value] of [
      ["#compare-plan-a", a],
      ["#compare-plan-b", b],
    ]) {
      const trigger = root.querySelector<HTMLButtonElement>(selector!)!;
      trigger.click();
      await nextTick();
      const content = document.getElementById(trigger.getAttribute("aria-controls")!);
      const option = [
        ...(content?.querySelectorAll<HTMLElement>('[data-slot="select-item"]') ?? []),
      ].find((item) => item.textContent?.includes(`計畫 ${value}`));
      expect(option).toBeDefined();
      option!.click();
      await nextTick();
    }
    await nextTick();
  }
  async function submit() {
    root.querySelector("form")!.dispatchEvent(new Event("submit", { cancelable: true }));
    await flush();
  }
  return { root, select, submit, unmount, props };
}

test("loading, failed library, and fewer than two plans remain distinct and refreshable", async () => {
  const onRefresh = vi.fn();
  const { root, props } = await mount({ loading: true, plans: [], onRefresh });
  expect(root.textContent).toContain("正在載入已保存計畫");
  expect(root.textContent).not.toContain("目前有 0 份");
  props.value = { ...props.value, loading: false, error: "無法讀取" };
  await nextTick();
  expect(root.querySelector('[role="alert"]')?.textContent).toContain("計畫清單載入失敗");
  root.querySelector<HTMLButtonElement>("button")!.click();
  expect(onRefresh).toHaveBeenCalledOnce();
  props.value = { ...props.value, error: "" };
  await nextTick();
  expect(root.textContent).toContain("目前有 0 份");
  expect(root.querySelector("form")).toBeNull();
  props.value = { ...props.value, plans: [plans[0]!] };
  await nextTick();
  expect(root.textContent).toContain("至少需要兩份");
});

test("requires two distinct selections and never compares automatically", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  const { root, select } = await mount();
  expect(root.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(true);
  await select("a", "a");
  expect(root.textContent).toContain("請選擇兩份不同的計畫");
  expect(root.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(true);
  await select();
  expect(root.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(false);
  expect(fetch).not.toHaveBeenCalled();
});

test("shows statistics, known zero versus missing terms, warnings and the no-difference empty state", async () => {
  const data = response();
  data.same_horizon = false;
  data.warnings = [{ code: "stale_a", message: "計畫 A 需要重新核對，不代表整份計畫錯誤。" }];
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(data)),
  );
  const { root, select, submit } = await mount();
  await select();
  await submit();
  expect(root.textContent).toContain("規劃範圍不同");
  expect(root.textContent).toContain(data.warnings[0]!.message);
  expect(root.textContent).toContain("沒有課程差異");
  const meters = [...root.querySelectorAll('[role="meter"]')];
  expect(meters).toHaveLength(3);
  expect(meters.map((m) => m.getAttribute("aria-valuenow"))).toEqual(["6", "0", "0"]);
  expect(root.textContent).toContain("不在規劃範圍");
  expect(root.querySelectorAll("article dd")).toHaveLength(12);
  expect(root.textContent).toContain("母體標準差");
  expect(root.textContent).toContain("不是畢業資格認定");
});

test("renders all course transitions by key including same-name courses and separate metadata", async () => {
  const data = response([
    course("only_a"),
    course("only_b"),
    course("moved"),
    course("scheduled"),
    course("unscheduled"),
    course("unchanged"),
  ]);
  data.courses[2] = {
    ...data.courses[2]!,
    metadata_changed: true,
    credits: null,
    credits_a: 3,
    credits_b: 4,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(data)),
  );
  const { root, select, submit } = await mount();
  await select();
  await submit();
  for (const c of data.courses) expect(root.textContent).toContain(c.course_key);
  for (const label of [
    "僅計畫 A 有",
    "僅計畫 B 有",
    "移至不同學期",
    "未安排 → 已安排",
    "已安排 → 未安排",
    "安排相同的課程",
  ])
    expect(root.textContent).toContain(label);
  expect(root.textContent).toContain("課程資料不同");
  expect(root.textContent).toContain("不在此計畫候選中");
  expect(root.textContent).toContain("尚未安排");
});

test("comparison errors can be retried and send IDs only without storage or plan writes", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ error: "找不到要比較的計畫" }, { status: 404 }))
    .mockResolvedValueOnce(Response.json(response()));
  vi.stubGlobal("fetch", fetch);
  const storage = vi.spyOn(Storage.prototype, "setItem");
  const before = JSON.stringify(plans);
  const { root, select, submit } = await mount();
  await select();
  await submit();
  expect(root.textContent).toContain("找不到要比較的計畫");
  expect(root.querySelector(".comparison-result")).toBeNull();
  await submit();
  expect(root.querySelector(".comparison-result")).not.toBeNull();
  expect(fetch).toHaveBeenCalledTimes(2);
  for (const [path, init] of fetch.mock.calls) {
    expect(path).toBe("/api/semester-plans/compare");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ plan_a_id: "a", plan_b_id: "b" });
    expect(init.cache).toBe("no-store");
  }
  expect(storage).not.toHaveBeenCalled();
  expect(JSON.stringify(plans)).toBe(before);
});

test("changing selection ignores late success from an older comparison", async () => {
  let resolve!: (value: Response) => void;
  const pending = new Promise<Response>((done) => {
    resolve = done;
  });
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockReturnValueOnce(pending)
      .mockResolvedValueOnce(Response.json({ ...response(), notice: "最新比較結果" })),
  );
  const { root, select, submit } = await mount();
  await select();
  await submit();
  expect(root.textContent).toContain("正在比較");
  await select("a", "c");
  await submit();
  expect(root.textContent).toContain("最新比較結果");
  resolve(Response.json(response()));
  await flush();
  expect(root.textContent).toContain("最新比較結果");
});

test("library refresh and deleting a selected plan clear results and ignore late errors", async () => {
  let reject!: (value: Error) => void;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      () =>
        new Promise((_resolve, fail) => {
          reject = fail;
        }),
    ),
  );
  const { root, select, submit, props } = await mount();
  await select();
  await submit();
  props.value = { ...props.value, loading: true };
  await nextTick();
  reject(new Error("older failure"));
  await flush();
  expect(root.textContent).not.toContain("older failure");
  props.value = { ...props.value, loading: false, plans: [plans[0]!, plans[2]!] };
  await nextTick();
  expect(root.querySelector("#compare-plan-b")?.textContent).toContain("請選擇計畫 B");
  expect(root.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(true);
});

test("HTML in plan titles remains text rather than executable markup", async () => {
  const data = response();
  data.plan_a.title = '<img src=x onerror="alert(1)">';
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(data)),
  );
  const { root, select, submit } = await mount();
  await select();
  await submit();
  expect(root.textContent).toContain(data.plan_a.title);
  expect(root.querySelector("img")).toBeNull();
});
