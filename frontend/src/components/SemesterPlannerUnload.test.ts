// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import SemesterPlanner from "./SemesterPlanner.vue";
import type { SavedSemesterPlan } from "../types";

function savedPlan(id: string, title: string): SavedSemesterPlan {
  return {
    id,
    title,
    learning_goal: "",
    revision: 1,
    stale: false,
    created_at: "2026-11-04T00:00:00Z",
    updated_at: "2026-11-04T00:00:00Z",
    basis_version: "a".repeat(64),
    options: { max_credits: 15, term_count: 2, start_term: "115-1", completed_course_ids: [] },
    assignments: {},
    snapshot: {
      status: "conditional_preview",
      basis_version: "a".repeat(64),
      cohort: 112,
      start_term: "115-1",
      max_credits: 15,
      term_count: 2,
      history_terms: ["114-1", "114-2"],
      history_source: { title: "合成歷史", url: "https://example.test/history" },
      terms: [
        { term: "115-1", status: "conditional", total_credits: 0, courses: [] },
        { term: "115-2", status: "conditional", total_credits: 0, courses: [] },
      ],
      pending_confirmation: [],
      unscheduled: [],
      unresolved_requirements: [],
      warnings: [],
    },
  };
}

async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await nextTick();
}

function beforeUnloadPrevented() {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

test("an unsaved plan warns on unload, confirmed reload clears the warning, and unmount removes it", async () => {
  const original = savedPlan("original", "原計畫");
  const other = savedPlan("other", "另一份計畫");
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      requests.push(path);
      if (path === "/api/sources")
        return Response.json({ offering_history: { covered_terms: ["114-1", "114-2"] } });
      if (path === "/api/preferences")
        return Response.json({
          version: 0,
          entry_year: 112,
          max_credits: 15,
          term_count: 2,
          start_term: "115-1",
        });
      if (path === "/api/semester-plans") return Response.json({ plans: [original, other] });
      if (path === "/api/semester-plans/original") return Response.json(original);
      if (path === "/api/semester-plans/other") return Response.json(other);
      throw new Error(`Unexpected request: ${path}`);
    }),
  );
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(SemesterPlanner, { courses: [] }).use(createPinia());
  app.mount(root);
  let mounted = true;
  try {
    await settle();
    await settle();
    const savedButtons = [...root.querySelectorAll<HTMLButtonElement>(".saved-plans button")];
    expect(savedButtons).toHaveLength(2);
    savedButtons[0].click();
    await settle();
    const openEditor = () =>
      [...root.querySelectorAll<HTMLButtonElement>(".saved-summary button")]
        .find((button) => button.textContent?.trim() === "查看與調整計畫")!
        .click();
    openEditor();
    await settle();
    const title = root.querySelector<HTMLInputElement>("#semester-plan-title")!;
    expect(title.value).toBe("原計畫");
    expect(title.labels?.[0]?.textContent).toBe("計畫名稱");
    expect(beforeUnloadPrevented()).toBe(false);

    title.value = "尚未保存的修改";
    title.dispatchEvent(new Event("input", { bubbles: true }));
    await nextTick();
    expect(root.textContent).toContain("有尚未保存的修改");
    expect(beforeUnloadPrevented()).toBe(true);

    savedButtons[1].focus();
    savedButtons[1].click();
    await settle();
    expect(document.querySelector('[role="alertdialog"]')?.textContent).toContain(
      "繼續載入計畫會捨棄目前的修改",
    );
    const dialogActions = () => [
      ...document.querySelectorAll<HTMLButtonElement>('[data-slot="alert-dialog-close"]'),
    ];
    expect(document.activeElement).toBe(dialogActions()[0]);
    dialogActions()[0]!.click();
    await settle();
    expect(title.value).toBe("尚未保存的修改");
    expect(beforeUnloadPrevented()).toBe(true);
    expect(requests).not.toContain("/api/semester-plans/other");
    expect(document.activeElement).toBe(savedButtons[1]);

    savedButtons[1].click();
    await settle();
    dialogActions()[1]!.click();
    await settle();
    openEditor();
    await settle();
    const nextTitle = root.querySelector<HTMLInputElement>("#semester-plan-title")!;
    expect(nextTitle.value).toBe("另一份計畫");
    expect(requests.filter((path) => path === "/api/semester-plans/other")).toHaveLength(1);
    expect(beforeUnloadPrevented()).toBe(false);

    nextTitle.value = "仍未保存";
    nextTitle.dispatchEvent(new Event("input", { bubbles: true }));
    await nextTick();
    expect(beforeUnloadPrevented()).toBe(true);
    app.unmount();
    mounted = false;
    expect(beforeUnloadPrevented()).toBe(false);
    expect(requests).toContain("/api/semester-plans/original");
  } finally {
    if (mounted) app.unmount();
    root.remove();
    vi.unstubAllGlobals();
  }
});
