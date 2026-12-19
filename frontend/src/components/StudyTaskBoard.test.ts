// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, expect, test, vi } from "vite-plus/test";
import StudyTaskBoard from "./StudyTaskBoard.vue";
import type { StudyTask } from "../types";

const cleanup: (() => void)[] = [];
afterEach(() => {
  cleanup.splice(0).forEach((stop) => stop());
  vi.unstubAllGlobals();
});
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await nextTick();
}
async function mount(handoff?: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/overview", component: { render: () => null } },
      { path: "/plan", component: { render: () => null } },
    ],
  });
  await router.push("/overview");
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(StudyTaskBoard, { handoff }).use(router);
  app.mount(root);
  cleanup.push(() => {
    app.unmount();
    root.remove();
  });
  return { root, router };
}

test("an exploration handoff opens an unsaved draft without scheduling fields", async () => {
  const fetch = vi.fn(async (input: RequestInfo | URL) => {
    const url = input as string;
    if (url === "/api/meta") return Response.json({ courses: [], examples: [] });
    if (url === "/api/study-tasks") return Response.json({ tasks: [] });
    throw new Error(`Unexpected request ${url}`);
  });
  vi.stubGlobal("fetch", fetch);
  const { root, router } = await mount("私人探索方向");
  await settle();
  expect(root.querySelector("textarea")?.value).toBe("私人探索方向");
  expect(root.textContent).not.toContain("排課優先順序（建立後確認）");
  expect(root.textContent).not.toContain("挑選公開課程（可留空");
  expect(router.currentRoute.value.fullPath).toBe("/overview");
  expect(fetch.mock.calls.every(([url]) => !(url as string).includes("私人探索方向"))).toBe(true);
});

test("a resumed task requires explicit priority confirmation before plan handoff", async () => {
  const task: StudyTask = {
    id: "4b598704-a510-4786-81da-f1fa54fbb777",
    kind: "directed",
    title: "圖學方向",
    goal: "先比較圖學課綱",
    selected_course_ids: ["computer-graphics"],
    proposed_priority: "selected_first",
    confirmed_priority: null,
    confirmed_at: null,
    actions: [],
    review: null,
    revision: 1,
    created_at: "2026-11-27T00:00:00Z",
    updated_at: "2026-11-27T00:00:00Z",
  };
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = input as string;
    if (url === "/api/meta")
      return Response.json({
        courses: [{ course_id: "computer-graphics", title: "計算機圖學", credits: 3 }],
        examples: [],
      });
    if (url === "/api/study-tasks" && !init?.method) return Response.json({ tasks: [task] });
    if (url.endsWith("/transition") && init?.method === "POST") {
      const body = JSON.parse(init.body as string);
      expect(body).toEqual({ expected_revision: 1, operation: "confirm" });
      task.confirmed_priority = "selected_first";
      task.revision = 2;
      return Response.json(task);
    }
    if (url === `/api/study-tasks/${task.id}` && init?.method === "DELETE") {
      expect(JSON.parse(init.body as string)).toEqual({ expected_revision: 2 });
      return new Response(null, { status: 204 });
    }
    throw new Error(`Unexpected request ${url}`);
  });
  vi.stubGlobal("fetch", fetch);
  const { root, router } = await mount();
  await settle();
  const resume = [...root.querySelectorAll("button")].find((button) =>
    button.textContent?.includes("圖學方向"),
  );
  expect(resume).toBeDefined();
  resume!.click();
  await nextTick();
  expect(root.textContent).toContain("待確認");
  expect(root.textContent).not.toContain("帶到修課計畫建立候選");
  const confirm = [...root.querySelectorAll("button")].find((button) =>
    button.textContent?.includes("確認這個優先順序"),
  );
  confirm!.click();
  await settle();
  expect(root.textContent).toContain("帶到修課計畫建立候選");
  const handoff = [...root.querySelectorAll("button")].find((button) =>
    button.textContent?.includes("帶到修課計畫建立候選"),
  );
  handoff!.click();
  await settle();
  expect(router.currentRoute.value.fullPath).toBe(`/plan?task_id=${task.id}`);
  const confirmDelete = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true);
  vi.stubGlobal("confirm", confirmDelete);
  const remove = [...root.querySelectorAll("button")].find(
    (button) => button.textContent?.trim() === "刪除任務",
  )!;
  remove.click();
  // ui-sdk Button ignores clicks while its async handler is still settling.
  await settle();
  expect(fetch.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(false);
  remove.click();
  await vi.waitFor(() => expect(root.textContent).toContain("尚未建立任務"));
  expect(fetch.mock.calls.filter(([, init]) => init?.method === "DELETE")).toHaveLength(1);
});
