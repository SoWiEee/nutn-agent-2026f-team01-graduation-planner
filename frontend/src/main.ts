import { createApp, h, nextTick } from "vue";
import { createPinia } from "pinia";
import { createRouter, createWebHistory, RouterView } from "vue-router";
import "./styles/uispace.css";
import "./styles/app.css";
import "./styles/responsive.css";
import "./styles/notebook.css";
import { routes } from "./router";

const router = createRouter({
  history: createWebHistory(),
  routes,
  async scrollBehavior(to, from) {
    await nextTick();
    if (to.hash) {
      try {
        document.getElementById(decodeURIComponent(to.hash.slice(1)))?.scrollIntoView();
      } catch (error) {
        if (!(error instanceof URIError)) throw error;
      }
    } else if (to.path !== from.path) {
      document.getElementById("main-content")?.scrollTo({ top: 0 });
    }
    return false as const;
  },
});

// Cross-page swaps get a short view transition; same-page hash jumps stay instant.
router.beforeResolve((to, from) => {
  if (
    !from.matched.length ||
    to.path === from.path ||
    !document.startViewTransition ||
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  )
    return;
  return new Promise<void>((resolve) => {
    const transition = document.startViewTransition(async () => {
      resolve();
      await nextTick();
    });
    // A quick second click skips the running transition; the route still changes.
    transition.ready.catch(() => {});
  });
});

const app = createApp({ render: () => h(RouterView) });
app.use(createPinia()).use(router);
void router.isReady().then(() => app.mount("#app"));
