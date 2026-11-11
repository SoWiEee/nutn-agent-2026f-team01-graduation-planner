// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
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
  host
    .querySelector<HTMLFormElement>(".shared-agent-form")!
    .dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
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
    const consent = host.querySelector<HTMLInputElement>("#shared-agent-gemini")!;
    const send = async () => {
      submit(host, "我不知道下一步該怎麼選");
      await vi.waitFor(() => expect(host.textContent).toContain(route.message));
      await nextTick();
    };
    expect(consent.checked).toBe(false);
    await send();
    expect(routeAgentRequest).toHaveBeenCalledTimes(1);
    expect(coordinateAgentTeam).not.toHaveBeenCalled();
    consent.checked = true;
    consent.dispatchEvent(new Event("change", { bubbles: true }));
    await nextTick();
    await send();
    expect(coordinateAgentTeam).toHaveBeenCalledWith(
      expect.any(String),
      undefined,
      expect.any(String),
      true,
    );
    expect(host.querySelector(".shared-agent-trace")).toBeNull();
    expect(host.textContent).not.toContain("Run synthetic");
    expect(host.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(2);
    expect(host.querySelectorAll(".shared-agent-turns .is-agent")).toHaveLength(2);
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
    const consent = host.querySelector<HTMLInputElement>("#shared-agent-gemini")!;
    consent.checked = true;
    consent.dispatchEvent(new Event("change", { bubbles: true }));
    await nextTick();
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
    const boxes = [...host.querySelectorAll<HTMLInputElement>(".shared-agent-match-select input")];
    expect(boxes).toHaveLength(5);
    expect(boxes.slice(0, 4).every((box) => box.checked)).toBe(true);
    expect(boxes[4].disabled).toBe(true);
    expect(host.querySelector<HTMLButtonElement>(".shared-agent-compare button")?.disabled).toBe(
      false,
    );
    boxes[0].checked = false;
    boxes[0].dispatchEvent(new Event("change", { bubbles: true }));
    await nextTick();
    expect(boxes[4].disabled).toBe(false);
    boxes[4].checked = true;
    boxes[4].dispatchEvent(new Event("change", { bubbles: true }));
    await nextTick();
    expect(boxes.filter((box) => box.checked)).toHaveLength(4);
    host.querySelector<HTMLButtonElement>(".shared-agent-compare button")!.click();
    expect(handoffs).toHaveLength(1);
    expect(handoffs[0].courses).toEqual(["course-1", "course-2", "course-3", "course-4"]);
  } finally {
    dispose();
  }
});
