// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, expect, test, vi } from "vite-plus/test";
import PlanningPreview from "./PlanningPreview.vue";
import type { InterestMatchesResponse } from "../types";

const matches: InterestMatchesResponse = {
  mode: "gemini_enterprise",
  method: "advisor",
  catalog_terms: ["115-1"],
  notice: "依公開課綱核對。",
  matches: [
    {
      course_id: "a",
      title: "資料探勘",
      credits: 3,
      category: "系上選修",
      term: "115-1",
      url: "https://example.test/a",
      evidence: [],
    },
    {
      course_id: "b",
      title: "程式設計",
      credits: 2,
      category: "專業必修",
      term: "115-1",
      url: "https://example.test/b",
      evidence: [],
    },
    {
      course_id: "c",
      title: "計算機圖學",
      credits: 1,
      category: "系上選修",
      term: "115-1",
      url: "https://example.test/c",
      evidence: [],
    },
  ],
};
const cleanups: (() => void)[] = [];
afterEach(() => {
  cleanups.splice(0).forEach((cleanup) => cleanup());
  vi.unstubAllGlobals();
});
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await nextTick();
}

test("chat answers remain visible while memory waits; sorting, exclusion and confirmed batch handoff work", async () => {
  let resolveMemory!: (value: Response) => void;
  const memory = new Promise<Response>((resolve) => (resolveMemory = resolve));
  const chatCalls: { message: string; session_id?: string; gemini_enabled?: boolean }[] = [];
  let proposals = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      if (path === "/api/agent/memory" && init?.method === "POST") {
        proposals++;
        return memory;
      }
      if (path === "/api/agent/memory")
        return Promise.resolve(Response.json({ interest: null, version: 0 }));
      if (path === "/api/advisor/chat") {
        const body = JSON.parse(init?.body as string);
        chatCalls.push(body);
        return Promise.resolve(
          Response.json({
            status: "answered",
            session_id: "chat-1",
            answer:
              chatCalls.length === 1 ? "先比較實作成果與先備知識。" : "第二輪可優先看圖學課綱。",
            matches,
            skill_version: "1.2",
            instruction_sha256: "fixture",
            intent: "courses",
          }),
        );
      }
      throw new Error(`Unexpected request: ${path}`);
    }),
  );
  const handed: { ids: string[]; goal: string }[] = [];
  const root = document.createElement("div");
  document.body.append(root);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { render: () => null } }],
  });
  const app = createApp(PlanningPreview, {
    page: "advisor",
    courses: [],
    loading: false,
    error: "",
    studentRecords: null,
    studentRecordsLoading: false,
    studentRecordsError: "",
    onAddCourses: (ids: string[], goal: string) => handed.push({ ids, goal }),
  })
    .use(createPinia())
    .use(router);
  app.mount(root);
  cleanups.push(() => {
    app.unmount();
    root.remove();
  });
  await settle();

  root.querySelector<HTMLButtonElement>('[aria-label="Gemini 回答模式"]')!.click();
  const input = root.querySelector<HTMLTextAreaElement>("#exploration-text")!;
  input.value = "想做互動作品";
  input.dispatchEvent(new Event("input"));
  await nextTick();
  root
    .querySelector<HTMLFormElement>(".advisor-form")!
    .dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  await settle();
  expect(root.textContent).toContain("先比較實作成果與先備知識。");
  expect(root.textContent).toContain("Agent 正在判讀記憶意圖");
  expect(root.querySelectorAll(".interest-match")).toHaveLength(3);
  expect(proposals).toBe(1);

  input.value = "再看圖學";
  input.dispatchEvent(new Event("input"));
  await nextTick();
  root
    .querySelector<HTMLFormElement>(".advisor-form")!
    .dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  await settle();
  expect(chatCalls[1]).toEqual({ message: "再看圖學", session_id: "chat-1", gemini_enabled: true });
  expect(root.textContent).toContain("第二輪可優先看圖學課綱。");
  expect(proposals).toBe(1);

  await vi.waitFor(() => expect(root.querySelector("#advisor-sort")).not.toBeNull());
  root.querySelector<HTMLButtonElement>("#advisor-sort")!.click();
  await nextTick();
  [...document.body.querySelectorAll<HTMLElement>('[data-slot="select-item"]')]
    .find((item) => item.textContent?.includes("低學分優先"))!
    .click();
  await nextTick();
  expect([...root.querySelectorAll(".interest-match h4")].map((node) => node.textContent)).toEqual([
    "計算機圖學",
    "程式設計",
    "資料探勘",
  ]);
  root.querySelector<HTMLButtonElement>(".interest-match [data-variant='secondary']")!.click();
  await nextTick();
  expect(root.querySelectorAll(".interest-match")).toHaveLength(2);
  root.querySelector<HTMLButtonElement>(".advisor-excluded button")!.click();
  await nextTick();
  expect(root.querySelectorAll(".interest-match")).toHaveLength(3);

  const goal = root.querySelector<HTMLTextAreaElement>("#advisor-handoff-goal")!;
  goal.value = "優先安排有實作成果的課";
  goal.dispatchEvent(new Event("input"));
  root.querySelector<HTMLButtonElement>('.interest-match [data-slot="checkbox"]')!.click();
  await nextTick();
  root.querySelectorAll<HTMLButtonElement>('.interest-match [data-slot="checkbox"]')[1]!.click();
  await nextTick();
  [...root.querySelectorAll<HTMLButtonElement>(".comparison-handoff button")]
    .find((button) => button.textContent?.includes("帶 2 門去試排"))!
    .click();
  expect(handed).toEqual([{ ids: ["c", "b"], goal: "優先安排有實作成果的課" }]);

  resolveMemory(
    Response.json({ status: "no_change", session_id: "memory-1", interest: null, version: 0 }),
  );
  await settle();
  [...root.querySelectorAll<HTMLButtonElement>("button")]
    .find((button) => button.textContent?.trim() === "新對話")!
    .click();
  await nextTick();
  expect(root.querySelector(".advisor-conversation")).toBeNull();
  expect(root.querySelector("#advisor-handoff-goal")).toBeNull();
});
