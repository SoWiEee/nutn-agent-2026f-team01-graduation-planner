import { createMemoryHistory, createRouter } from "vue-router";
import { describe, expect, it } from "vite-plus/test";
import { routes } from "./router";

describe("page routes", () => {
  it("opens every clean page URL and redirects root to overview", async () => {
    const router = createRouter({ history: createMemoryHistory(), routes });
    await router.push("/");
    await router.isReady();
    expect(router.currentRoute.value.path).toBe("/overview");

    for (const path of ["/graduation", "/plan", "/courses", "/advisor", "/sources"]) {
      await router.push(path);
      expect(router.currentRoute.value.path).toBe(path);
      expect(router.currentRoute.value.matched).toHaveLength(1);
    }
  });
});
