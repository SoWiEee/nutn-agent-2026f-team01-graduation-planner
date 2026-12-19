// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import UserPreferences from "./UserPreferences.vue";

test("numeric preferences save as numbers through the SDK controls", async () => {
  const saved = {
    version: 1,
    entry_year: 112,
    interest: "",
    max_credits: 18,
    term_count: 4,
    start_term: null,
  };
  const fetch = vi.fn(async (_path: string, init?: RequestInit) => {
    if (init?.method === "PUT") {
      const values = JSON.parse(init.body as string).values;
      return Response.json({ ...saved, ...values, version: 2 });
    }
    return Response.json(saved);
  });
  vi.stubGlobal("fetch", fetch);
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(UserPreferences).use(createPinia());
  app.mount(root);
  try {
    await new Promise((resolve) => setTimeout(resolve, 0));
    await nextTick();
    const inputs = root.querySelectorAll<HTMLInputElement>('[data-slot="number-input-control"]');
    expect(inputs).toHaveLength(3);
    const labels = [...root.querySelectorAll<HTMLLabelElement>("form label")];
    expect(labels.slice(0, 3).map((label) => label.htmlFor)).toEqual(
      [...inputs].map((input) => input.id),
    );
    for (const [input, value] of [...inputs].map(
      (input, index) => [input, [113, 20, 5][index]!] as const,
    )) {
      input.value = String(value);
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("blur", { bubbles: true }));
    }
    await nextTick();
    root
      .querySelector<HTMLFormElement>("form")!
      .dispatchEvent(new Event("submit", { cancelable: true }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(
      JSON.parse(fetch.mock.calls.find(([, init]) => init?.method === "PUT")?.[1]?.body as string)
        .values,
    ).toEqual({
      entry_year: 113,
      max_credits: 20,
      term_count: 5,
      start_term: null,
    });
  } finally {
    app.unmount();
    root.remove();
    vi.unstubAllGlobals();
  }
});
