// @vitest-environment happy-dom
import { createPinia } from "pinia";
import { createApp, createSSRApp, nextTick } from "vue";
import { renderToString } from "vue/server-renderer";
import { createMemoryHistory, createRouter } from "vue-router";
import { expect, test, vi } from "vite-plus/test";
import App from "./App.vue";
import { routes } from "./router";
import { useDisplayModeStore } from "./stores/displayMode";
import { useFavoritesStore } from "./stores/favorites";
import { useCatalogStore } from "./stores/catalog";
import type { Course } from "./types";

test("course exploration presents the selected course question before comparison", async () => {
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push("/courses");
  await router.isReady();
  let html: string;
  try {
    html = await renderToString(createSSRApp(App).use(createPinia()).use(router));
  } finally {
    vi.unstubAllGlobals();
  }

  const choice = html.indexOf('id="course-catalog"');
  const comparison = html.indexOf('id="course-comparison-heading"');
  const question = html.indexOf('id="course-workspace"');
  expect(choice).toBeGreaterThan(-1);
  expect(comparison).toBeGreaterThan(choice);
  expect(question).toBeGreaterThan(choice);
  expect(comparison).toBeGreaterThan(question);
  expect(html).toContain("比較 2–4 門課");
  expect(html).toContain("選擇單門課提問");
});

test("overview opens the shared Agent input before the supporting dashboard", async () => {
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push("/overview");
  await router.isReady();
  try {
    const html = await renderToString(createSSRApp(App).use(createPinia()).use(router));
    expect(html).toContain("is-primary");
    const agent = html.indexOf('id="shared-agent-question"');
    const dashboard = html.indexOf('id="overview-dashboard-heading"');
    expect(agent).toBeGreaterThan(-1);
    expect(dashboard).toBeGreaterThan(agent);
    expect(html).toContain("送出需求");
  } finally {
    vi.unstubAllGlobals();
  }
});

test("course name search combines with category filter and offers recovery from no matches", async () => {
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push("/courses");
  await router.isReady();
  const pinia = createPinia();
  const catalog = useCatalogStore(pinia);
  catalog.courses = [
    { course_id: "graphics", title: "計算機圖學", title_en: "Computer Graphics", category: "選修" },
    {
      course_id: "security",
      title: "資訊安全",
      title_en: "Information Security",
      category: "選修",
    },
    { course_id: "algorithms", title: "演算法", title_en: "Algorithms", category: "必修" },
  ].map((course) => ({
    ...course,
    course_code: course.course_id,
    credits: 3,
    term: "114-1",
    url: `https://example.test/${course.course_id}`,
  })) satisfies Course[];
  catalog.loading = false;
  vi.spyOn(catalog, "load").mockResolvedValue();
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("scrollIntoView", vi.fn());
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(App).use(pinia).use(router);
  app.mount(host);
  try {
    await nextTick();
    const cards = () => [...host.querySelectorAll(".course-list .course-card")];
    expect(cards()).toHaveLength(3);
    const search = host.querySelector<HTMLInputElement>("#course-search-input")!;
    search.value = " 圖學 ";
    search.dispatchEvent(new Event("input", { bubbles: true }));
    await nextTick();
    expect(cards()).toHaveLength(1);
    expect(cards()[0].textContent).toContain("計算機圖學");

    host.querySelectorAll<HTMLButtonElement>('.course-filter [role="radio"]')[1].click();
    await nextTick();
    expect(cards()).toHaveLength(0);
    expect(host.textContent).toContain("沒有符合「圖學」的課程");
    host.querySelector<HTMLButtonElement>(".course-empty button")!.click();
    await nextTick();
    expect(search.value).toBe("");
    expect(cards()).toHaveLength(1);
    expect(cards()[0].textContent).toContain("演算法");
    host.querySelectorAll<HTMLButtonElement>('.course-filter [role="radio"]')[0].click();
    await nextTick();
    expect(cards()).toHaveLength(3);
    const star = host.querySelector<HTMLButtonElement>('[aria-label="收藏計算機圖學"]')!;
    star.click();
    await nextTick();
    const favoritesFilter = [
      ...host.querySelectorAll<HTMLButtonElement>(".course-toolbar button"),
    ].find((button) => button.textContent?.includes("已收藏"))!;
    favoritesFilter.click();
    await nextTick();
    expect(cards()).toHaveLength(1);
    expect(cards()[0].textContent).toContain("計算機圖學");
    favoritesFilter.click();
    await nextTick();
    const compareChecks = host.querySelectorAll<HTMLButtonElement>(".directory-compare");
    compareChecks[0]!.click();
    await nextTick();
    expect(host.querySelector<HTMLButtonElement>(".directory-selection button")!.disabled).toBe(
      true,
    );
    compareChecks[1]!.click();
    await nextTick();
    expect(host.querySelector<HTMLButtonElement>(".directory-selection button")!.disabled).toBe(
      false,
    );
    host.querySelectorAll<HTMLButtonElement>(".directory-selection button")[1]!.click();
    await nextTick();
    expect(host.querySelector(".directory-selection")).toBeNull();
    useFavoritesStore().toggle("graphics");
  } finally {
    app.unmount();
    host.remove();
    vi.unstubAllGlobals();
  }
});

test("User hides execution controls while Dev keeps them beside the course question", async () => {
  try {
    for (const developerMode of [false, true]) {
      const router = createRouter({ history: createMemoryHistory(), routes });
      await router.push("/courses");
      await router.isReady();
      const pinia = createPinia();
      useDisplayModeStore(pinia).developerMode = developerMode;
      const html = await renderToString(createSSRApp(App).use(pinia).use(router));
      expect(html).not.toContain("開發工作台");
      expect(html.includes("下一次提問的執行方式")).toBe(developerMode);
      expect(html).not.toContain("候選片段與排序分數");
    }
  } finally {
    vi.unstubAllGlobals();
  }
});

test("workspace navigation and Agent width remain available across routes", async () => {
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push("/overview");
  await router.isReady();
  const pinia = createPinia();
  const catalog = useCatalogStore(pinia);
  vi.spyOn(catalog, "load").mockResolvedValue();
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(App).use(pinia).use(router);
  app.mount(host);
  try {
    await nextTick();
    expect(
      Array.from(host.querySelectorAll(".workspace-navigation a"), (a) => a.getAttribute("href")),
    ).toEqual(["/overview", "/courses", "/plan", "/graduation"]);
    const separator = host.querySelector<HTMLElement>('[role="separator"]')!;
    separator.dispatchEvent(new KeyboardEvent("keydown", { key: "End", bubbles: true }));
    await nextTick();
    expect(separator.getAttribute("aria-valuenow")).toBe("420");
    const agent = host.querySelector(".workspace-chat-content");
    await router.push("/sources");
    await nextTick();
    expect(host.querySelector(".workspace-chat-content")).toBe(agent);
    expect(host.querySelector("h1")?.textContent).toContain("資料來源");
    expect(host.querySelector(".workspace-navigation [aria-current=page]")).toBeNull();
    expect(JSON.parse(localStorage.getItem("nutn-workspace-v1") || "{}").width).toBe(420);
  } finally {
    app.unmount();
    host.remove();
    localStorage.removeItem("nutn-workspace-v1");
    vi.unstubAllGlobals();
  }
});
