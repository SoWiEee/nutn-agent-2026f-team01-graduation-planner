import type { RouteRecordRaw } from "vue-router";
import App from "./App.vue";

export const routes: RouteRecordRaw[] = [
  { path: "/", redirect: "/overview" },
  { path: "/overview", component: App },
  { path: "/graduation", component: App },
  { path: "/plan", component: App },
  { path: "/courses", component: App },
  { path: "/advisor", component: App },
  { path: "/sources", component: App },
  { path: "/:pathMatch(.*)*", redirect: "/overview" },
];
