// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import SharedAgentBar from "./SharedAgentBar.vue";
import { coordinateAgentTeam, routeAgentRequest } from "../api";

vi.mock("../api", () => ({ coordinateAgentTeam: vi.fn(), routeAgentRequest: vi.fn() }));

test("shared entry defaults to local routing and only sends Gemini after opt-in", async () => {
  const route = {
    status: "needs_clarification" as const,
    message: "想先探索方向，還是比較課程？",
    choices: [],
    trace: {
      phase: "route" as const,
      result: "clarification_required",
      stop_origin: "router" as const,
      model_requests: 0,
      private_data_read: false as const,
    },
  };
  vi.mocked(routeAgentRequest).mockResolvedValue(route);
  vi.mocked(coordinateAgentTeam).mockResolvedValue({
    status: "handoff",
    run_id: "synthetic",
    route,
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
  });
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(SharedAgentBar).use(createPinia());
  app.mount(host);
  try {
    const input = host.querySelector<HTMLInputElement>("#shared-agent-question")!;
    const consent = host.querySelector<HTMLInputElement>("#shared-agent-gemini")!;
    const form = host.querySelector("form")!;
    const submit = async () => {
      input.value = "我不知道下一步該怎麼選";
      input.dispatchEvent(new Event("input", { bubbles: true }));
      form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      await vi.waitFor(() => expect(host.textContent).toContain(route.message));
      await nextTick();
    };
    expect(consent.checked).toBe(false);
    await submit();
    expect(routeAgentRequest).toHaveBeenCalledTimes(1);
    expect(coordinateAgentTeam).not.toHaveBeenCalled();
    consent.checked = true;
    consent.dispatchEvent(new Event("change", { bubbles: true }));
    await nextTick();
    await submit();
    expect(coordinateAgentTeam).toHaveBeenCalledWith(
      expect.any(String),
      undefined,
      expect.any(String),
      true,
    );
    expect(host.querySelector(".shared-agent-trace")).toBeNull();
  } finally {
    app.unmount();
    host.remove();
    vi.clearAllMocks();
  }
});
