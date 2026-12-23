// In vp check, .ts files see .vue imports as plain components. The tsconfig.vue.json run resolves
// the real .vue files first and keeps their full types.
declare module "*.vue" {
  import type { DefineComponent } from "vue";
  const component: DefineComponent;
  export default component;
}
