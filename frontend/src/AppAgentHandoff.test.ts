// @vitest-environment happy-dom
import { createPinia } from "pinia";
import { createApp, nextTick } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, expect, test, vi } from "vite-plus/test";
import App from "./App.vue";
import { routes } from "./router";
import { useCatalogStore } from "./stores/catalog";
import { useDisplayModeStore } from "./stores/displayMode";
import {
  askQuestion,
  chatWithAdvisor,
  coordinateAgentTeam,
  findInterestMatches,
  getAgentMemory,
  planningWorkflow,
  proposeAgentMemory,
  routeAgentRequest,
} from "./api";
import type { AgentRouteChoice, AgentRouteResponse, CentralAgentResponse, Course } from "./types";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  askQuestion: vi.fn(),
  chatWithAdvisor: vi.fn(),
  coordinateAgentTeam: vi.fn(),
  findInterestMatches: vi.fn(),
  getAgentMemory: vi.fn(),
  planningWorkflow: vi.fn(),
  proposeAgentMemory: vi.fn(),
  routeAgentRequest: vi.fn(),
}));

const choices: Record<string, AgentRouteChoice> = {
  course_question: {
    intent: "course_question",
    destination: "/courses",
    label: "課程問答",
    description: "依課綱回答單門課問題。",
    specialist_id: "course_research",
    specialist_label: "課程資料專家",
  },
  interest_exploration: {
    intent: "interest_exploration",
    destination: "/advisor",
    label: "方向探索",
    description: "依興趣找課。",
    specialist_id: "learning_advisor",
    specialist_label: "學習顧問",
  },
  semester_plan: {
    intent: "semester_plan",
    destination: "/plan",
    label: "修課規劃",
    description: "產生候選學期計畫。",
    specialist_id: "study_planner",
    specialist_label: "修課規劃專家",
  },
};

function routed(intent: keyof typeof choices, course?: string): AgentRouteResponse {
  return {
    status: "routed",
    choice: choices[intent],
    handoff_question: "我想做互動作品",
    course: course ? { course_id: course, title: "計算機圖學" } : null,
    courses: [],
    message: "已判斷需求。",
    trace: {
      phase: "route",
      result: intent,
      stop_origin: "router",
      model_requests: 0,
      private_data_read: false,
    },
  };
}

const emptyMatches = {
  mode: "offline" as const,
  method: "lexical",
  catalog_terms: [],
  matches: [],
  notice: "",
};

afterEach(() => {
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

async function mountApp(setup?: (mode: ReturnType<typeof useDisplayModeStore>) => void) {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.reject(new Error("offline test"))),
  );
  vi.mocked(getAgentMemory).mockResolvedValue({ status: "empty", interest: "" } as never);
  vi.mocked(findInterestMatches).mockResolvedValue(emptyMatches);
  vi.mocked(askQuestion).mockResolvedValue({ status: "answered", answer: "課綱回答" } as never);
  vi.mocked(proposeAgentMemory).mockResolvedValue({ status: "unchanged" } as never);
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push("/overview");
  await router.isReady();
  const pinia = createPinia();
  const catalog = useCatalogStore(pinia);
  catalog.courses = [
    {
      course_id: "graphics",
      course_code: "graphics",
      title: "計算機圖學",
      title_en: "Computer Graphics",
      category: "選修",
      credits: 3,
      term: "114-1",
      url: "https://example.test/graphics",
    },
  ] satisfies Course[];
  catalog.loading = false;
  vi.spyOn(catalog, "load").mockResolvedValue();
  setup?.(useDisplayModeStore(pinia));
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(App).use(pinia).use(router);
  app.mount(host);
  await nextTick();
  host.querySelector<HTMLButtonElement>(".choose-offline")?.click();
  return {
    host,
    router,
    dispose: () => {
      app.unmount();
      host.remove();
    },
  };
}

function enterAgentQuestion(host: HTMLElement) {
  const input = host.querySelector<HTMLTextAreaElement>("#shared-agent-question")!;
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!.call(
    input,
    "我想做互動作品",
  );
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

async function askAgentAndFollow(host: HTMLElement) {
  enterAgentQuestion(host);
  await nextTick();
  host.querySelector<HTMLButtonElement>(".shared-agent-form button[type=submit]")!.click();
  // User mode follows a single route on its own; only a clarification waits for a click.
  if (!useDisplayModeStore().developerMode) return;
  await vi.waitFor(() => expect(host.querySelector(".shared-agent-choice")).not.toBeNull());
  if (host.querySelector(".shared-agent-choice"))
    host.querySelector<HTMLButtonElement>(".shared-agent-choice")!.click();
}

test("user mode answers a routed course question without a second input or Gemini", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(routed("course_question", "graphics"));
  const { host, router, dispose } = await mountApp();
  try {
    await askAgentAndFollow(host);
    await vi.waitFor(() => expect(askQuestion).toHaveBeenCalledTimes(1));
    expect(vi.mocked(askQuestion).mock.calls[0].slice(0, 3)).toEqual([
      "我想做互動作品",
      "offline",
      "graphics",
    ]);
    expect(router.currentRoute.value.path).toBe("/courses");
    expect(host.querySelector("#ask-form")).toBeNull();
    expect(coordinateAgentTeam).not.toHaveBeenCalled();
  } finally {
    dispose();
  }
});

test("leaving Dev with feature switches on sends nothing to Gemini while the main switch is off", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(routed("interest_exploration"));
  const { host, dispose } = await mountApp((mode) => {
    mode.toggle();
    mode.setGemini("advisor", true);
    mode.setGemini("courseQa", true);
    mode.setGemini("agent", true);
    mode.toggle();
  });
  try {
    await askAgentAndFollow(host);
    await vi.waitFor(() => expect(findInterestMatches).toHaveBeenCalledTimes(1));
    expect(vi.mocked(findInterestMatches).mock.calls[0][1]).toBe("offline");
    expect(coordinateAgentTeam).not.toHaveBeenCalled();
    expect(chatWithAdvisor).not.toHaveBeenCalled();
    expect(proposeAgentMemory).not.toHaveBeenCalled();
    expect(host.querySelector("#exploration-text")).toBeNull();
  } finally {
    dispose();
  }
});

test("with the main switch on, the advisor page reuses the Agent reply instead of resending it", async () => {
  const team: CentralAgentResponse = {
    status: "integrated",
    run_id: "synthetic",
    intent: "explore",
    route: routed("interest_exploration"),
    answer: "可以先看圖學。",
    session_id: "session-1",
    matches: [],
    assignments: [],
    trace: {
      run_id: "synthetic",
      orchestration: "centralized_parallel",
      assignments: [],
      model_requests: 1,
      elapsed_ms: 1,
      private_data_read: false,
      approved_interests_read: false,
      approved_interests_sent_to_gemini: false,
      student_records_read: false,
      saved_plans_read: false,
      stop_origin: "user_confirmation",
    },
  } as CentralAgentResponse;
  vi.mocked(coordinateAgentTeam).mockResolvedValue(team);
  const { host, dispose } = await mountApp((mode) => mode.setGemini("agent", true));
  try {
    await askAgentAndFollow(host);
    await vi.waitFor(() => expect(host.textContent).toContain("可以先看圖學。"));
    await vi.waitFor(() => expect(proposeAgentMemory).toHaveBeenCalledTimes(1));
    expect(chatWithAdvisor).not.toHaveBeenCalled();
    expect(findInterestMatches).not.toHaveBeenCalled();
  } finally {
    dispose();
  }
});

test("user mode runs a routed planning request even though the assistant loads on first visit", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(routed("semester_plan"));
  vi.mocked(planningWorkflow).mockResolvedValue({
    status: "needs_input",
    message: "請提供入學年度。",
    questions: [],
  } as never);
  const { host, router, dispose } = await mountApp();
  try {
    await askAgentAndFollow(host);
    await vi.waitFor(() => expect(planningWorkflow).toHaveBeenCalledTimes(1));
    expect(vi.mocked(planningWorkflow).mock.calls[0][0]).toMatchObject({
      question: "我想做互動作品",
    });
    expect(router.currentRoute.value.path).toBe("/plan");
    expect(host.querySelector("#planning-question")).toBeNull();
  } finally {
    dispose();
  }
});

test("a partial Agent reply is asked again instead of being shown as an answer", async () => {
  const partial = {
    status: "partial",
    run_id: "synthetic",
    intent: "explore",
    route: routed("interest_exploration"),
    answer: "方向顧問暫時無法回覆；這輪沒有顧問建議。",
    matches: [],
    assignments: [],
    trace: { run_id: "synthetic", assignments: [], model_requests: 1 },
  } as unknown as CentralAgentResponse;
  vi.mocked(coordinateAgentTeam).mockResolvedValue(partial);
  vi.mocked(chatWithAdvisor).mockResolvedValue({
    status: "answered",
    session_id: "s2",
    answer: "重試後的回答。",
    matches: emptyMatches,
    skill_version: "",
    instruction_sha256: "",
    intent: "explore",
  });
  const { host, dispose } = await mountApp((mode) => mode.setGemini("agent", true));
  try {
    await askAgentAndFollow(host);
    await vi.waitFor(() => expect(chatWithAdvisor).toHaveBeenCalledTimes(1));
    await vi.waitFor(() => expect(host.textContent).toContain("重試後的回答。"));
  } finally {
    dispose();
  }
});

test("a newer exploration that arrives while one is loading runs when chosen", async () => {
  let finishFirst!: (value: typeof emptyMatches) => void;
  vi.mocked(routeAgentRequest).mockResolvedValue(routed("interest_exploration"));
  const { host, dispose } = await mountApp();
  vi.mocked(findInterestMatches).mockReturnValueOnce(
    new Promise((resolve) => {
      finishFirst = resolve;
    }),
  );
  try {
    await askAgentAndFollow(host);
    await vi.waitFor(() => expect(findInterestMatches).toHaveBeenCalledTimes(1));
    enterAgentQuestion(host);
    await nextTick();
    host.querySelector<HTMLButtonElement>(".shared-agent-form button[type=submit]")!.click();
    await vi.waitFor(() => expect(routeAgentRequest).toHaveBeenCalledTimes(2));
    await vi.waitFor(() => expect(host.textContent).toContain("改用新需求"));
    finishFirst(emptyMatches);
    await vi.waitFor(() =>
      expect(
        [...host.querySelectorAll<HTMLButtonElement>("button")].find((button) =>
          button.textContent?.includes("改用新需求"),
        )?.disabled,
      ).toBe(false),
    );
    [...host.querySelectorAll<HTMLButtonElement>("button")]
      .find((button) => button.textContent?.includes("改用新需求"))!
      .click();
    await vi.waitFor(() => expect(findInterestMatches).toHaveBeenCalledTimes(2));
  } finally {
    dispose();
  }
});

test("editing a course question in user mode reopens the top Agent with the question", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(routed("course_question", "graphics"));
  const { host, dispose } = await mountApp();
  vi.mocked(askQuestion).mockResolvedValue({
    status: "generation_failed",
    reason: "模型逾時",
    retrieval: { citations: [], candidates: [], missing_aspects: [] },
    tool_use: { status: "tool_executed", trace: null },
    generation: {},
  } as never);
  try {
    await askAgentAndFollow(host);
    await vi.waitFor(() => expect(askQuestion).toHaveBeenCalledTimes(1));
    const edit = await vi.waitFor(() => {
      const button = [...host.querySelectorAll<HTMLButtonElement>("button")].find((item) =>
        item.textContent?.includes("修改問題"),
      );
      expect(button).toBeDefined();
      return button!;
    });
    edit.click();
    await vi.waitFor(() =>
      expect(host.querySelector<HTMLTextAreaElement>("#shared-agent-question")!.value).toBe(
        "我想做互動作品",
      ),
    );
  } finally {
    dispose();
  }
});

test("an undecided starter asks for an area before searching the catalog", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue({
    ...routed("interest_exploration"),
    handoff_question: "我還不確定要往哪個方向",
  });
  const { host, router, dispose } = await mountApp();
  try {
    const starter = [...host.querySelectorAll<HTMLButtonElement>(".shared-agent-starters button")];
    expect(starter.map((button) => button.textContent?.trim())).toContain("我還不確定方向");
    starter.find((button) => button.textContent?.trim() === "我還不確定方向")!.click();
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe("/advisor"));
    await vi.waitFor(() => expect(host.querySelector(".advisor-areas")).not.toBeNull());
    expect(findInterestMatches).not.toHaveBeenCalled();
    [...host.querySelectorAll<HTMLButtonElement>(".advisor-areas button")]
      .find((button) => button.textContent?.trim() === "互動與電腦圖學")!
      .click();
    await vi.waitFor(() => expect(findInterestMatches).toHaveBeenCalledTimes(1));
    expect(vi.mocked(findInterestMatches).mock.calls[0][0]).toContain("互動與電腦圖學");
    expect(host.querySelector(".advisor-areas")).toBeNull();
  } finally {
    dispose();
  }
});
