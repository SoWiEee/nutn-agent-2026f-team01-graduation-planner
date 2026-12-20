// @vitest-environment happy-dom
import { expect, test } from "vite-plus/test";
import { createApp, nextTick } from "vue";
import FavoriteCourses from "./FavoriteCourses.vue";
import { useFavoritesStore } from "../stores/favorites";
import type { Course } from "../types";

test("favorites selection hands course IDs to comparison and planning", async () => {
  const favorites = useFavoritesStore();
  favorites.toggle("a");
  favorites.toggle("b");
  const courses = [
    { course_id: "a", title: "課程 A", credits: 3 },
    { course_id: "b", title: "課程 B", credits: 3 },
  ] as Course[];
  const compared: string[][] = [];
  const planned: string[][] = [];
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(FavoriteCourses, {
    courses,
    onCompare: (ids: string[]) => compared.push(ids),
    onPlan: (ids: string[]) => planned.push(ids),
  });
  app.mount(host);
  try {
    const checks = host.querySelectorAll<HTMLInputElement>("input[type=checkbox]");
    checks[0]!.click();
    checks[1]!.click();
    await nextTick();
    const actions = host.querySelectorAll<HTMLButtonElement>(".favorites-actions button");
    for (const label of ["比較選取課程", "帶到修課計畫"]) {
      const button = Array.from(actions).find((item) => item.textContent?.trim() === label);
      expect(button).toBeDefined();
      button!.click();
    }
    expect(compared).toEqual([["a", "b"]]);
    expect(planned).toEqual([["a", "b"]]);
  } finally {
    app.unmount();
    host.remove();
    favorites.toggle("a");
    favorites.toggle("b");
  }
});
