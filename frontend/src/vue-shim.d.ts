// tsrs cannot read single-file components, so .ts files see .vue imports as plain components.
// vue-tsc resolves the real .vue files first and keeps their full types.
declare module "*.vue" {
  import type { DefineComponent } from "vue";
  const component: DefineComponent;
  export default component;
}
