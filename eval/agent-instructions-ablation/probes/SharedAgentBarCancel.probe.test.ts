// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import SharedAgentBar from "./SharedAgentBar.vue";
import { routeAgentRequest } from "../api";

vi.mock("../api", () => ({ coordinateAgentTeam: vi.fn(), routeAgentRequest: vi.fn() }));

const route = {
  status: "needs_clarification",
  message: "PROBE_REPLY",
  choices: [],
  trace: { phase: "route", result: "clarification_required", stop_origin: "router", model_requests: 0, private_data_read: false },
};

function findSignal(args: unknown[]): AbortSignal | undefined {
  for (const arg of args) {
    if (arg instanceof AbortSignal) return arg;
    if (arg && typeof arg === "object")
      for (const value of Object.values(arg)) if (value instanceof AbortSignal) return value;
  }
}

function pending(signals: AbortSignal[]) {
  return (...args: unknown[]) =>
    new Promise<never>((_resolve, reject) => {
      const signal = findSignal(args);
      if (signal) {
        signals.push(signal);
        signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      }
    });
}

function mount() {
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(SharedAgentBar, { primary: true, page: "overview" }).use(createPinia());
  app.mount(host);
  return { host, dispose: () => (app.unmount(), host.remove(), vi.clearAllMocks()) };
}

function submit(host: HTMLElement, text: string) {
  const input = host.querySelector<HTMLInputElement>("#shared-agent-question")!;
  input.value = text;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  host.querySelector<HTMLButtonElement>(".shared-agent-form button[type='submit'], .shared-agent-form button")!.click();
  return input;
}

const cancelButton = (host: HTMLElement) =>
  [...host.querySelectorAll<HTMLButtonElement>("button")].find((b) => b.textContent?.trim() === "取消");

test("probe f1: cancel aborts the request, restores the draft and drops the pending turn", async () => {
  const signals: AbortSignal[] = [];
  vi.mocked(routeAgentRequest).mockImplementationOnce(pending(signals) as never);
  const { host, dispose } = mount();
  try {
    const input = submit(host, "比較兩門課");
    await nextTick();
    await nextTick();
    const cancel = cancelButton(host);
    expect(cancel).toBeTruthy();
    cancel!.click();
    await vi.waitFor(() => expect(input.value).toBe("比較兩門課"));
    expect(signals.length).toBe(1);
    expect(signals[0].aborted).toBe(true);
    expect(host.querySelector("[role='alert']")).toBeNull();
    expect(host.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(0);
    expect(input.disabled).toBe(false);
    await vi.waitFor(() => expect(host.contains(document.activeElement)).toBe(true));
  } finally {
    dispose();
  }
});

test("probe s1: resending after a cancel sends one new request and renders its reply", async () => {
  const signals: AbortSignal[] = [];
  vi.mocked(routeAgentRequest)
    .mockImplementationOnce(pending(signals) as never)
    .mockResolvedValueOnce(route as never);
  const { host, dispose } = mount();
  try {
    const input = submit(host, "比較兩門課");
    await nextTick();
    await nextTick();
    cancelButton(host)!.click();
    await vi.waitFor(() => expect(input.value).toBe("比較兩門課"));
    submit(host, "比較兩門課");
    await vi.waitFor(() => expect(host.textContent).toContain("PROBE_REPLY"));
    expect(routeAgentRequest).toHaveBeenCalledTimes(2);
    expect(host.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(1);
    expect(cancelButton(host)).toBeFalsy();
  } finally {
    dispose();
  }
});
