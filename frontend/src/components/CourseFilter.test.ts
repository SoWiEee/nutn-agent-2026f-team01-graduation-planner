// @vitest-environment happy-dom
import { createApp, createSSRApp, h, nextTick, ref } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import CourseFilter from "./CourseFilter.vue";

test("course filter names its radio group and exposes the selected option", async () => {
  const html = await renderToString(createSSRApp(CourseFilter, { modelValue: "required" }));
  const host = document.createElement("div");
  host.innerHTML = html;
  const group = host.querySelector('[role="radiogroup"]');
  expect(group?.getAttribute("aria-label")).toBe("修課屬性");
  const radios = [...host.querySelectorAll('[role="radio"]')];
  expect(radios).toHaveLength(3);
  expect(radios.map((radio) => radio.getAttribute("aria-checked"))).toEqual([
    "false",
    "true",
    "false",
  ]);
  expect(radios.map((radio) => radio.parentElement?.textContent?.trim())).toEqual([
    "全部課程",
    "必修課",
    "選修課",
  ]);
});

test("course filter disables each option during a query", async () => {
  const html = await renderToString(
    createSSRApp(CourseFilter, { modelValue: "all", disabled: true }),
  );
  const host = document.createElement("div");
  host.innerHTML = html;
  const radios = [...host.querySelectorAll<HTMLButtonElement>('[role="radio"]')];
  expect(radios).toHaveLength(3);
  expect(radios.every((radio) => radio.disabled)).toBe(true);
});

test("choosing a radio updates the controlled filter", async () => {
  const selected = ref<"all" | "required" | "elective">("all");
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp({
    render: () =>
      h(CourseFilter, {
        modelValue: selected.value,
        "onUpdate:modelValue": (value: "all" | "required" | "elective") => {
          selected.value = value;
        },
      }),
  });
  app.mount(host);
  try {
    const radios = [...host.querySelectorAll<HTMLButtonElement>('[role="radio"]')];
    radios[2].click();
    await nextTick();
    expect(selected.value).toBe("elective");
    expect(radios.map((radio) => radio.getAttribute("aria-checked"))).toEqual([
      "false",
      "false",
      "true",
    ]);
  } finally {
    app.unmount();
    host.remove();
  }
});
