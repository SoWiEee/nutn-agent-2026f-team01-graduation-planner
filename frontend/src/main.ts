import { createApp, h } from "vue";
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

createApp({ render: () => h(RouterView) })
  .use(createPinia())
  .use(router)
  .mount("#app");
