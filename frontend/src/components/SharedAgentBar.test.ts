// @vitest-environment happy-dom
import { createApp, h, nextTick, ref } from "vue";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import SharedAgentBar from "./SharedAgentBar.vue";
import { compareCourses, coordinateAgentTeam, routeAgentRequest } from "../api";
import { setComparisonContext } from "../stores/comparisonContext";
import type { AgentRouteResponse, CentralAgentResponse } from "../types";
import { planBusy } from "../stores/planCollaboration";

vi.mock("../api", () => ({
  compareCourses: vi.fn(),
  coordinateAgentTeam: vi.fn(),
  routeAgentRequest: vi.fn(),
}));

const route: AgentRouteResponse = {
  status: "needs_clarification",
  message: "想先探索方向，還是比較課程？",
  choices: [],
  trace: {
    phase: "route",
    result: "clarification_required",
    stop_origin: "router",
    model_requests: 0,
    private_data_read: false,
  },
};

function mountBar(onRouteAgent?: (handoff: { courses?: string[] }) => void) {
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(SharedAgentBar, { primary: true, onRouteAgent }).use(createPinia());
  app.mount(host);
  host.querySelector<HTMLButtonElement>(".choose-offline")?.click();
  return {
    host,
    dispose: () => {
      app.unmount();
      host.remove();
      vi.clearAllMocks();
    },
  };
}

function submit(host: HTMLElement, message: string) {
  const input = host.querySelector<HTMLInputElement>("#shared-agent-question")!;
  input.value = message;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  host.querySelector<HTMLButtonElement>('.shared-agent-form button[type="submit"]')!.click();
  return input;
}

test.each(["記下我想把圖學移到下學期", "加入行動把圖學移到下學期"])(
  "notebook handles explicit writes before plan edits: %s",
  async (message) => {
    const { host, dispose } = mountBar();
    try {
      submit(host, message);
      await nextTick();
      expect(host.textContent).toContain(
        message.startsWith("記下") ? "批准保存" : "請先選擇要加入行動或回顧的探索",
      );
      expect(routeAgentRequest).not.toHaveBeenCalled();
    } finally {
      dispose();
    }
  },
);

test("busy plan edits retain input", async () => {
  const { host, dispose } = mountBar();
  try {
    planBusy.value = true;
    await nextTick();
    expect(
      host.querySelector<HTMLButtonElement>('.shared-agent-form button[type="submit"]')?.disabled,
    ).toBe(true);
  } finally {
    planBusy.value = false;
    dispose();
  }
});

function integratedResponse(matches: CentralAgentResponse["matches"] = []): CentralAgentResponse {
  return {
    status: "integrated",
    run_id: "synthetic",
    intent: "courses",
    route,
    answer: "已整理公開課綱候選。",
    matches,
    assignments: [],
    trace: {
      run_id: "synthetic",
      orchestration: "centralized_assignment",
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
  };
}

test("shared entry supports explicitly selected local routing and only sends Gemini after opt-in", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(route);
  vi.mocked(coordinateAgentTeam).mockResolvedValue({ ...integratedResponse(), status: "handoff" });
  const { host, dispose } = mountBar();
  try {
    const consent = host.querySelector<HTMLButtonElement>("#shared-agent-gemini")!;
    const send = async () => {
      submit(host, "我不知道下一步該怎麼選");
      await vi.waitFor(() => expect(host.textContent).toContain(route.message));
      await nextTick();
    };
    expect(consent.getAttribute("aria-checked")).toBe("false");
    await send();
    expect(routeAgentRequest).toHaveBeenCalledTimes(1);
    expect(coordinateAgentTeam).not.toHaveBeenCalled();
    consent.click();
    await nextTick();
    expect(consent.getAttribute("aria-checked")).toBe("true");
    await send();
    expect(coordinateAgentTeam).toHaveBeenCalledWith(
      expect.any(String),
      undefined,
      expect.any(String),
      true,
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(host.querySelector(".shared-agent-trace")).toBeNull();
    expect(host.textContent).not.toContain("Run synthetic");
    expect(host.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(2);
    expect(host.querySelectorAll(".shared-agent-turns .is-agent")).toHaveLength(2);
  } finally {
    dispose();
  }
});

test("user mode hides coordination internals from the conversation", async () => {
  vi.mocked(coordinateAgentTeam).mockResolvedValue({
    ...integratedResponse(),
    intent: "explore",
    route: {
      ...route,
      status: "routed",
      choice: {
        intent: "interest_exploration",
        destination: "/advisor",
        label: "方向探索",
        description: "用本機課綱找出相關課程。",
        specialist_id: "learning_advisor",
        specialist_label: "學習方向顧問",
      },
    },
    assignments: [
      { agent_id: "central", label: "中央協調器", status: "completed", model_requests: 1 },
    ] as CentralAgentResponse["assignments"],
  });
  const { host, dispose } = mountBar();
  try {
    host.querySelector<HTMLButtonElement>("#shared-agent-gemini")!.click();
    await nextTick();
    submit(host, "想做互動作品");
    await vi.waitFor(() => expect(host.textContent).toContain("已整理公開課綱候選"));
    expect(host.textContent).not.toContain("協調結果");
    expect(host.textContent).not.toContain("中央協調器");
    expect(host.textContent).not.toContain("負責分支");
  } finally {
    dispose();
  }
});

test("workspace retains turns and drafts across pages and emits collapse", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(route);
  const page = ref("overview");
  const collapsed = vi.fn();
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp({
    setup: () => () => h(SharedAgentBar, { page: page.value, onCollapse: collapsed }),
  }).use(createPinia());
  app.mount(host);
  try {
    submit(host, "first question");
    await nextTick();
    expect(routeAgentRequest).not.toHaveBeenCalled();
    expect(coordinateAgentTeam).not.toHaveBeenCalled();
    expect(host.textContent).toContain("啟用 Gemini 並送出");
    host.querySelector<HTMLButtonElement>(".choose-offline")!.click();
    await vi.waitFor(() => expect(host.textContent).toContain(route.message));
    const input = host.querySelector<HTMLInputElement>("#shared-agent-question")!;
    input.value = "draft question";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    page.value = "courses";
    await nextTick();
    expect(input.value).toBe("draft question");
    expect(host.querySelectorAll(".shared-agent-turns .is-agent")).toHaveLength(1);
    host.querySelector<HTMLButtonElement>(".shared-agent-hide")!.click();
    expect(collapsed).toHaveBeenCalledOnce();
  } finally {
    app.unmount();
    host.remove();
    vi.clearAllMocks();
  }
});

test("a comparison follow-up routes with selected public titles and excludes the goal", async () => {
  setComparisonContext(["資料探勘", "計算機圖學"], "私人目標", ["a", "b"]);
  vi.mocked(routeAgentRequest).mockResolvedValue(route);
  const { host, dispose } = mountBar();
  try {
    expect(host.textContent).toContain("私人目標");
    submit(host, "這兩門課哪門偏實作");
    await vi.waitFor(() => expect(routeAgentRequest).toHaveBeenCalled());
    const [question, context] = vi.mocked(routeAgentRequest).mock.calls[0];
    expect(question).toContain("資料探勘");
    expect(question).toContain("計算機圖學");
    expect(question).toContain("這兩門課哪門偏實作");
    expect(question).not.toContain("私人目標");
    expect(context).toBe("");
  } finally {
    dispose();
    setComparisonContext([], "", []);
  }
});

test("a routed practical comparison displays local syllabus evidence and hands off", async () => {
  setComparisonContext(["課程甲", "課程乙"], "", ["a", "b"]);
  vi.mocked(routeAgentRequest).mockResolvedValue({
    ...route,
    status: "routed",
    choice: {
      intent: "course_compare",
      destination: "/courses",
      label: "課程比較",
      description: "比較課綱",
      specialist_id: "course_research",
      specialist_label: "課程資料專家",
    },
    courses: [
      { course_id: "a", title: "課程甲" },
      { course_id: "b", title: "課程乙" },
    ],
  });
  vi.mocked(compareCourses).mockResolvedValue({
    courses: [
      {
        title: "課程甲",
        source: { url: "https://example.test/a" },
        evidence: [
          { supported_aspects: ["project_format"], text: "製作期末專題", locator: "期末" },
        ],
      },
      { title: "課程乙", source: { url: "https://example.test/b" }, evidence: [] },
    ],
  } as unknown as Awaited<ReturnType<typeof compareCourses>>);
  const handoff = vi.fn();
  const { host, dispose } = mountBar(handoff);
  try {
    submit(host, "這兩門課哪門偏實作");
    await vi.waitFor(() => expect(host.textContent).toContain("課程甲 有較明確"));
    expect(compareCourses).toHaveBeenCalledWith(["a", "b"]);
    expect(host.textContent).toContain("https://example.test/a");
    expect(handoff).toHaveBeenCalledOnce();
  } finally {
    dispose();
    setComparisonContext([], "", []);
  }
});

test("a single local route follows on its own and a slow request can be cancelled", async () => {
  const routed: AgentRouteResponse = {
    ...route,
    status: "routed",
    message: "可以前往「畢業進度」",
    choice: {
      intent: "graduation_progress",
      destination: "/graduation",
      label: "畢業進度",
      description: "對照本機修課紀錄與已整理規則。",
      specialist_id: "degree_progress",
      specialist_label: "畢業進度專家",
    },
  };
  const handoffs: unknown[] = [];
  vi.mocked(routeAgentRequest).mockResolvedValueOnce(routed);
  const { host, dispose } = mountBar((handoff) => handoffs.push(handoff));
  try {
    submit(host, "我還差哪些畢業學分");
    await vi.waitFor(() => expect(handoffs).toHaveLength(1));
    vi.mocked(routeAgentRequest).mockImplementationOnce(
      (_question, _context, options) =>
        new Promise((_resolve, reject) =>
          options?.signal?.addEventListener("abort", () =>
            reject(new DOMException("aborted", "AbortError")),
          ),
        ),
    );
    const input = submit(host, "比較兩門課");
    await nextTick();
    host.querySelector<HTMLButtonElement>(".shared-agent-cancel")!.click();
    await vi.waitFor(() => expect(input.value).toBe("比較兩門課"));
    expect(host.querySelector("[role='alert']")).toBeNull();
    expect(host.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(1);
  } finally {
    dispose();
  }
});

test("Gemini switch describes what would be sent without a visible footer", async () => {
  const { host, dispose } = mountBar();
  try {
    const gemini = host.querySelector<HTMLButtonElement>("#shared-agent-gemini")!;
    const scope = host.querySelector(`#${gemini.getAttribute("aria-describedby")}`)!;
    expect(scope.classList.contains("sr-only")).toBe(true);
    expect(scope.textContent).toContain("本機導覽");
    // The hint renders hidden from the start and is tied to the switch it describes.
    expect(
      [...document.querySelectorAll('[role="tooltip"]')].some((tip) =>
        tip.textContent?.includes("修課紀錄不送出"),
      ),
    ).toBe(true);
    gemini.click();
    await nextTick();
    expect(scope.textContent).toContain("本次與上一則需求");
    expect(scope.textContent).toContain("修課紀錄與計畫不送出");
    expect(host.querySelector("details")).toBeNull();
  } finally {
    dispose();
  }
});

test("sending renders the user turn before the request resolves and restores the draft on failure", async () => {
  let rejectRequest!: (reason: Error) => void;
  vi.mocked(routeAgentRequest).mockReturnValue(
    new Promise((_resolve, reject) => {
      rejectRequest = reject;
    }),
  );
  const { host, dispose } = mountBar();
  try {
    const message =
      "我想知道計算機圖學與 VeryLongAdvancedComputerGraphicsAndVisualizationCourseName 的差異";
    const input = submit(host, message);
    await nextTick();
    const conversation = host.querySelector(".shared-agent-conversation")!;
    expect(conversation.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(1);
    expect(conversation.querySelector(".shared-agent-turns .is-user")?.textContent).toContain(
      message,
    );
    expect(conversation.querySelectorAll(".shared-agent-turns .is-agent")).toHaveLength(0);
    expect(input.value).toBe("");
    expect(host.querySelector(".shared-agent-composer")).not.toBeNull();
    expect(conversation.contains(host.querySelector(".shared-agent-composer"))).toBe(false);
    expect(host.textContent).toContain("已等待 0 秒");
    expect(host.textContent).not.toContain("Run ");
    rejectRequest(new Error("暫時無法連線"));
    await vi.waitFor(() =>
      expect(host.querySelector("[role='alert']")?.textContent).toContain("暫時無法連線"),
    );
    expect(input.value).toBe(message);
    expect(conversation.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(1);
    expect(conversation.querySelectorAll(".shared-agent-turns .is-agent")).toHaveLength(0);
  } finally {
    dispose();
  }
});

test("course candidates retain long public evidence, keep an empty result empty, and bound comparison to four", async () => {
  const longTitle =
    "進階圖學與互動視覺系統".repeat(12) + "AdvancedComputerGraphicsAndVisualization".repeat(6);
  const longEvidence = "OpenGLShaderPipelineWithoutSpaces".repeat(30);
  const matches = Array.from({ length: 5 }, (_, index) => ({
    course_id: `course-${index}`,
    title: index === 0 ? longTitle : `課程 ${index}`,
    credits: 3,
    term: "115-1",
    category: "選修",
    url: `https://example.test/course-${index}`,
    evidence: [{ text: longEvidence, locator: "第 18 週", supported_aspects: ["final_outcome"] }],
  }));
  vi.mocked(coordinateAgentTeam)
    .mockResolvedValueOnce(integratedResponse([]))
    .mockResolvedValueOnce(integratedResponse(matches));
  const handoffs: { courses?: string[] }[] = [];
  const { host, dispose } = mountBar((handoff) => handoffs.push(handoff));
  try {
    const consent = host.querySelector<HTMLButtonElement>("#shared-agent-gemini")!;
    consent.click();
    await nextTick();
    expect(consent.getAttribute("aria-checked")).toBe("true");
    submit(host, "找課程");
    await vi.waitFor(() => expect(host.textContent).toContain("已整理公開課綱候選"));
    expect(host.querySelectorAll(".shared-agent-matches li")).toHaveLength(0);
    submit(host, "再找課程");
    await vi.waitFor(() =>
      expect(host.querySelectorAll(".shared-agent-matches > ul > li")).toHaveLength(5),
    );
    expect(host.textContent).toContain(longTitle);
    expect(host.textContent).toContain(longEvidence);
    expect(host.querySelector<HTMLAnchorElement>(".shared-agent-matches a")?.href).toBe(
      "https://example.test/course-0",
    );
    const boxes = [
      ...host.querySelectorAll<HTMLButtonElement>(".shared-agent-match-select [role='checkbox']"),
    ];
    expect(boxes).toHaveLength(5);
    expect(boxes.slice(0, 4).every((box) => box.getAttribute("aria-checked") === "true")).toBe(
      true,
    );
    expect(boxes[4].disabled).toBe(true);
    expect(host.querySelector<HTMLButtonElement>(".shared-agent-compare button")?.disabled).toBe(
      false,
    );
    boxes[0].click();
    await nextTick();
    expect(boxes[4].disabled).toBe(false);
    boxes[4].click();
    await nextTick();
    expect(boxes.filter((box) => box.getAttribute("aria-checked") === "true")).toHaveLength(4);
    host.querySelector<HTMLButtonElement>(".shared-agent-compare button")!.click();
    expect(handoffs).toHaveLength(1);
    expect(handoffs[0].courses).toEqual(["course-1", "course-2", "course-3", "course-4"]);
  } finally {
    dispose();
  }
});

test("multiline composer preserves Shift+Enter and IME, then submits Enter", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(route);
  const { host, dispose } = mountBar();
  try {
    const field = host.querySelector<HTMLTextAreaElement>("#shared-agent-question")!;
    expect(field.tagName).toBe("TEXTAREA");
    field.value = "我想學圖學\n也想了解實作";
    field.dispatchEvent(new Event("input", { bubbles: true }));
    await nextTick();
    field.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "Enter",
        shiftKey: true,
        bubbles: true,
        cancelable: true,
      }),
    );
    expect(routeAgentRequest).not.toHaveBeenCalled();
    field.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "Enter",
        isComposing: true,
        bubbles: true,
        cancelable: true,
      }),
    );
    expect(routeAgentRequest).not.toHaveBeenCalled();
    field.dispatchEvent(
      new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }),
    );
    await vi.waitFor(() => expect(routeAgentRequest).toHaveBeenCalled());
    expect(host.querySelector(".shared-agent-starters")).toBeNull();
  } finally {
    dispose();
  }
});

test("Gemini handoff asks which recommendation before previewing a single public ID", async () => {
  const onPreviewCourse = vi.fn();
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(SharedAgentBar, { primary: true, onPreviewCourse }).use(createPinia());
  app.mount(host);
  const matches = ["資料探勘", "影像處理"].map((title, i) => ({
    title,
    course_id: "id-" + i,
    term: "115-1",
    category: "選修",
    credits: 3,
    url: "https://example.test",
    evidence: [],
  }));
  const handoff: CentralAgentResponse = {
    ...integratedResponse(),
    status: "handoff",
    route: {
      ...route,
      status: "routed",
      choice: { intent: "semester_plan", label: "規劃", destination: "/plan", description: "試排" },
    },
  };
  vi.mocked(coordinateAgentTeam)
    .mockResolvedValueOnce({ ...integratedResponse(matches), goal: "練習分析資料" })
    .mockResolvedValue(handoff);
  try {
    submit(host, "推薦兩門課");
    await nextTick();
    expect(routeAgentRequest).not.toHaveBeenCalled();
    expect(coordinateAgentTeam).not.toHaveBeenCalled();
    host.querySelector<HTMLButtonElement>(".advisor-consent button")!.click();
    await vi.waitFor(() => expect(host.textContent).toContain("試排資料探勘"));
    submit(host, "試排剛剛推薦的課");
    await vi.waitFor(() => expect(host.textContent).toContain("想試排哪一門"));
    expect(onPreviewCourse).not.toHaveBeenCalled();
    submit(host, "試排第二門");
    await vi.waitFor(() => expect(onPreviewCourse).toHaveBeenCalledWith("id-1", "練習分析資料"));
    expect(routeAgentRequest).not.toHaveBeenCalled();
  } finally {
    app.unmount();
    host.remove();
    vi.clearAllMocks();
  }
});
