// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, expect, test, vi } from "vite-plus/test";
import type { SavedSemesterPlanSummary, StudentRecordsResponse } from "../types";
import OverviewDashboard from "./OverviewDashboard.vue";

type Node = Element;
function text(element: Node): string {
  return (element.textContent ?? "").replace(/\s+/g, " ").trim();
}
function find(element: Node, tag: string): Node[] {
  return [...(element.matches(tag) ? [element] : []), ...element.querySelectorAll(tag)];
}
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await nextTick();
}
const cleanups: (() => void)[] = [];
afterEach(() => {
  cleanups.splice(0).forEach((cleanup) => cleanup());
  vi.unstubAllGlobals();
});
async function mountDashboard() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { render: () => null } }],
  });
  await router.push("/overview");
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(OverviewDashboard).use(router);
  app.mount(root);
  let mounted = true;
  const unmount = () => {
    if (mounted) app.unmount();
    mounted = false;
    root.remove();
  };
  cleanups.push(unmount);
  return { root, unmount };
}
function recordData(
  summary: Partial<StudentRecordsResponse["summary"]> = {},
  status: StudentRecordsResponse["status"] = "imported",
): StudentRecordsResponse {
  const progress = { completed_credits: 0, completed_courses: 0, required_credits: 0 };
  return {
    status,
    source: status === "imported" ? "iSTU_user_export" : null,
    captured_at: null,
    records: [],
    summary: {
      record_count: 0,
      mapped_count: 0,
      unmatched_count: 0,
      pending_status_count: 0,
      reported_passed_count: 0,
      ...summary,
    },
    progress: {
      professional_required: progress,
      professional_elective: progress,
      college_core: progress,
      general_education_core: progress,
    },
    requirement_checklist: [],
    unresolved_requirements: [],
    storage: "local_only",
  };
}
function plan(id: string, updated_at: string, stale = false): SavedSemesterPlanSummary {
  return { id, title: `計畫 ${id}`, updated_at, stale, revision: 2 };
}
function respond(records: StudentRecordsResponse, plans: SavedSemesterPlanSummary[] = []) {
  const fetch = vi.fn(async (path: string) =>
    Response.json(path === "/api/student-records" ? records : { plans }),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}
function click(root: Node, label: string) {
  const button = find(root, "button").find((button) => text(button).includes(label));
  expect(button).toBeDefined();
  (button as HTMLButtonElement).click();
}

test("distinguishes first load, missing import and known zero counts without guessing", async () => {
  const pending = deferred<Response>();
  vi.stubGlobal(
    "fetch",
    vi.fn(() => pending.promise),
  );
  const { root } = await mountDashboard();
  expect(text(root)).toContain("正在載入修課紀錄");
  expect(find(root, "dd")).toHaveLength(0);

  // Both endpoints return an empty success with their respective response shapes.
  respond(recordData({}, "not_imported"));
  click(root, "重新整理概況");
  await settle();
  // A first visit (nothing imported or saved) shows the three-step path, not zero counts.
  expect(text(root)).toContain("從這裡開始");
  expect(find(root, "dd")).toHaveLength(0);
  expect(find(root, "a").map((n) => n.getAttribute("href"))).toContain(
    "/graduation#record-manager-heading",
  );
  pending.resolve(Response.json({}));
  await settle();
  expect(text(root)).toContain("從這裡開始");
});

test("uses API summary counts, sorts the newest three plans, and only reads private data", async () => {
  const plans = [
    plan("old", "2026-01-01T00:00:00Z"),
    plan("newest", "2026-11-02T04:00:00Z", true),
    plan("third", "2026-10-20T01:00:00Z"),
    plan("second", "2026-11-01T12:00:00+08:00"),
  ];
  const original = JSON.stringify(plans);
  const fetch = respond(
    recordData({ record_count: 12, reported_passed_count: 7, pending_status_count: 3 }),
    plans,
  );
  const localStorage = { setItem: vi.fn() };
  vi.stubGlobal("localStorage", localStorage);
  const { root } = await mountDashboard();
  await settle();
  expect(find(root, "dd").map(text)).toEqual(["12 筆", "7 筆", "3 筆"]);
  const recent = find(root, "ul").find((n) => n.getAttribute("class") === "dashboard-recent")!;
  expect(find(recent, "strong").map(text)).toEqual(["計畫 newest", "計畫 second", "計畫 third"]);
  expect(find(recent, "a").map((n) => n.getAttribute("href"))).toEqual([
    "/plan?plan_id=newest",
    "/plan?plan_id=second",
    "/plan?plan_id=third",
  ]);
  expect(find(recent, "time")[0]!.getAttribute("datetime")).toBe("2026-11-02T04:00:00Z");
  expect(text(recent)).toContain("需要重新核對");
  expect(text(recent).match(/需要重新核對/g)).toHaveLength(1);
  expect(text(root)).toContain("1 份需要重新核對");
  expect(text(root)).toContain("查看全部 4 份計畫");
  expect(JSON.stringify(plans)).toBe(original);
  expect(fetch.mock.calls).toEqual([
    ["/api/student-records", { cache: "no-store" }],
    ["/api/semester-plans", { cache: "no-store" }],
  ]);
  expect(localStorage.setItem).not.toHaveBeenCalled();
  expect(text(root)).toContain("並非正式畢業資格認定");
});

test("offers one next step based on record and plan state", async () => {
  respond(recordData({ record_count: 5, pending_status_count: 2 }), [
    plan("current", "2026-11-01T00:00:00Z", true),
  ]);
  const { root } = await mountDashboard();
  await settle();
  const steps = () => find(root, "div").find((n) => n.getAttribute("class") === "dashboard-next")!;
  expect(find(steps(), "a").map(text)).toEqual(["確認課程通過狀態"]);
  respond(recordData({ record_count: 5 }), [plan("current", "2026-11-01T00:00:00Z")]);
  click(root, "重新整理概況");
  await settle();
  expect(find(steps(), "a").map(text)).toEqual(["調整下一學期候選安排"]);
});

test("prioritizes graduation gaps when imported records show a shortfall", async () => {
  const records = recordData({ record_count: 5 });
  records.progress.professional_required = {
    completed_credits: 3,
    completed_courses: 1,
    required_credits: 6,
  };
  respond(records, [plan("old", "2026-11-01T00:00:00Z", true)]);
  const { root } = await mountDashboard();
  await settle();
  const next = find(root, ".dashboard-next")[0]!;
  expect(find(next, "a").map(text)).toEqual(["查看畢業要求缺口"]);
});

test("API failure stays distinct from zero, preserves the successful source, and can retry", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) =>
      path === "/api/student-records"
        ? Response.json({ error: "暫時無法使用" }, { status: 503 })
        : Response.json({ plans: [plan("saved", "2026-11-01T00:00:00Z")] }),
    ),
  );
  const { root } = await mountDashboard();
  await settle();
  expect(text(root)).toContain("修課紀錄載入失敗：暫時無法使用");
  expect(text(root)).not.toContain("尚未匯入");
  expect(text(root)).not.toContain("調整下一學期候選安排");
  expect(find(root, "dd")).toHaveLength(0);
  expect(text(root)).toContain("修課計畫 1 份");
  respond(recordData({ record_count: 8, reported_passed_count: 6 }));
  click(root, "重試修課紀錄");
  await settle();
  expect(text(root)).not.toContain("載入失敗");
  expect(find(root, "dd").map(text).slice(0, 2)).toEqual(["8 筆", "6 筆"]);
});

test("a failed plan request does not imply an empty library or suggest creating a plan", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) =>
      path === "/api/student-records"
        ? Response.json(recordData({ record_count: 2 }))
        : Response.json({ error: "計畫讀取失敗" }, { status: 500 }),
    ),
  );
  const { root } = await mountDashboard();
  await settle();
  expect(text(root)).toContain("修課計畫載入失敗");
  expect(text(root)).not.toContain("尚未保存計畫");
  expect(text(root)).not.toContain("建立候選計畫");
  expect(find(root, "dd")).toHaveLength(3);
  respond(recordData({ record_count: 2 }));
  click(root, "重試修課計畫");
  await settle();
  expect(text(root)).toContain("尚未保存計畫");
});

test("an invalid import is an error rather than an empty or zero record snapshot", async () => {
  respond(recordData({}, "invalid"));
  const { root } = await mountDashboard();
  await settle();
  expect(text(root)).toContain("修課紀錄格式無效");
  expect(text(root)).not.toContain("尚未匯入修課紀錄");
  expect(find(root, "dd")).toHaveLength(0);
});

test("refresh ignores older successes, errors, and finalizers while a newer request is pending", async () => {
  const oldRecords = deferred<Response>();
  const oldPlans = deferred<Response>();
  const newRecords = deferred<Response>();
  const newPlans = deferred<Response>();
  const fetch = vi
    .fn()
    .mockReturnValueOnce(oldRecords.promise)
    .mockReturnValueOnce(oldPlans.promise)
    .mockReturnValueOnce(newRecords.promise)
    .mockReturnValueOnce(newPlans.promise);
  vi.stubGlobal("fetch", fetch);
  const { root } = await mountDashboard();
  click(root, "重新整理概況");
  oldRecords.resolve(Response.json(recordData({ record_count: 99 })));
  oldPlans.reject(new Error("older failure"));
  await settle();
  expect(text(root)).toContain("正在載入修課紀錄");
  expect(text(root)).toContain("正在載入修課計畫");
  expect(text(root)).not.toContain("older failure");
  expect(find(root, "dd")).toHaveLength(0);
  newRecords.resolve(Response.json(recordData({ record_count: 3 })));
  newPlans.resolve(Response.json({ plans: [] }));
  await settle();
  expect(text(find(root, "dd")[0]!)).toBe("3 筆");
});

test("returning to a newly mounted overview reads changed data and ignores the old page request", async () => {
  const old = deferred<Response>();
  vi.stubGlobal(
    "fetch",
    vi.fn(() => old.promise),
  );
  const first = await mountDashboard();
  first.unmount();
  const fetch = respond(recordData({ record_count: 6, reported_passed_count: 4 }));
  const second = await mountDashboard();
  await settle();
  old.resolve(Response.json({}));
  await settle();
  expect(fetch).toHaveBeenCalledTimes(2);
  expect(find(second.root, "dd").map(text).slice(0, 2)).toEqual(["6 筆", "4 筆"]);
});
