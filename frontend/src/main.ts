import { createApp, h, nextTick } from "vue";
import { createPinia } from "pinia";
import { createRouter, createWebHistory, RouterView } from "vue-router";
import "./styles/app.css";
import "./styles/responsive.css";
import "./styles/notebook.css";
import { routes } from "./router";

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from) {
    if (to.hash) return { el: to.hash };
    if (to.path !== from.path) return { top: 0 };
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
router.isReady().then(() => app.mount("#app"));
