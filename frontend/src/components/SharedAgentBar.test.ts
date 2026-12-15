// @vitest-environment happy-dom
import { createApp, h, nextTick, ref } from "vue";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import SharedAgentBar from "./SharedAgentBar.vue";
import { coordinateAgentTeam, routeAgentRequest } from "../api";
import type { AgentRouteResponse, CentralAgentResponse } from "../types";

vi.mock("../api", () => ({ coordinateAgentTeam: vi.fn(), routeAgentRequest: vi.fn() }));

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
  const app = createApp(SharedAgentBar, { onRouteAgent }).use(createPinia());
  app.mount(host);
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
  host.querySelector<HTMLButtonElement>(".shared-agent-form button")!.click();
  return input;
}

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

test("shared entry defaults to local routing and only sends Gemini after opt-in", async () => {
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
    await vi.waitFor(() => expect(host.textContent).toContain("方向探索"));
    expect(host.textContent).not.toContain("協調結果");
    expect(host.textContent).not.toContain("中央協調器");
    expect(host.textContent).not.toContain("負責分支");
  } finally {
    dispose();
  }
});

test("overview opens the shared composer and keeps its turns when the page changes", async () => {
  vi.mocked(routeAgentRequest).mockResolvedValue(route);
  const primary = ref(true);
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp({ setup: () => () => h(SharedAgentBar, { primary: primary.value }) }).use(
    createPinia(),
  );
  app.mount(host);
  try {
    const anchor = host.querySelector(".shared-agent-anchor")!;
    const conversation = host.querySelector<HTMLElement>(".shared-agent-conversation")!;
    expect(anchor.classList.contains("is-primary")).toBe(true);
    expect(host.querySelector<HTMLElement>(".shared-agent-composer")!.style.display).not.toBe(
      "none",
    );
    // An empty conversation stays out of the way until the first turn.
    expect(conversation.style.display).toBe("none");
    submit(host, "想先了解有哪些課程方向");
    await vi.waitFor(() => expect(host.textContent).toContain(route.message));
    expect(conversation.style.display).not.toBe("none");
    primary.value = false;
    await nextTick();
    expect(anchor.classList.contains("is-primary")).toBe(false);
    expect(conversation.style.display).toBe("none");
    expect(host.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(1);
    host.querySelector<HTMLButtonElement>(".shared-agent-toggle")!.click();
    await nextTick();
    expect(conversation.style.display).not.toBe("none");
    expect(host.querySelectorAll(".shared-agent-turns .is-agent")).toHaveLength(1);
  } finally {
    app.unmount();
    host.remove();
    vi.clearAllMocks();
  }
});

test("manual hiding persists across pages until the user reopens the Agent", async () => {
  const primary = ref(true);
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp({ setup: () => () => h(SharedAgentBar, { primary: primary.value }) }).use(
    createPinia(),
  );
  app.mount(host);
  try {
    host.querySelector<HTMLButtonElement>(".shared-agent-hide")!.click();
    await nextTick();
    expect(host.querySelector(".shared-agent-anchor")?.classList.contains("is-hidden")).toBe(true);
    primary.value = false;
    await nextTick();
    primary.value = true;
    await nextTick();
    window.dispatchEvent(new Event("scroll"));
    await nextTick();
    expect(host.querySelector(".shared-agent-anchor")?.classList.contains("is-hidden")).toBe(true);
    host.querySelector<HTMLButtonElement>(".shared-agent-reopen")!.click();
    await nextTick();
    expect(host.querySelector(".shared-agent-anchor")?.classList.contains("is-hidden")).toBe(false);
    expect(host.querySelector(".shared-agent-toggle")?.getAttribute("aria-expanded")).toBe("true");
  } finally {
    app.unmount();
    host.remove();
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
    host.querySelector<HTMLButtonElement>(".shared-agent-toggle")!.click();
    await nextTick();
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

test("Gemini opt-in shows a send-time disclosure and expandable data scope", async () => {
  const { host, dispose } = mountBar();
  try {
    const notice = host.querySelector(".shared-agent-send-scope")!;
    const details = host.querySelector<HTMLDetailsElement>(".shared-agent-privacy")!;
    expect(notice.textContent).toContain("本機規則判斷去處");
    expect(details.open).toBe(false);
    host.querySelector<HTMLButtonElement>("#shared-agent-gemini")!.click();
    await nextTick();
    expect(notice.textContent).toContain("本次與上一則需求");
    expect(notice.textContent).toContain("公開課綱與已批准興趣");
    expect(notice.textContent).toContain("修課紀錄與計畫不送出");
    details.querySelector("summary")!.click();
    expect(details.open).toBe(true);
    expect(details.textContent).toContain("閒置 15 分鐘到期");
    expect(details.textContent).toContain("記憶變更、保存計畫與課程比較仍需你按下確認");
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
