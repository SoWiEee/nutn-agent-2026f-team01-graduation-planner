import {
  defineAsyncComponent,
  defineComponent,
  h,
  type AsyncComponentLoader,
  type Component,
} from "vue";

/**
 * A code-split component that holds its space while its chunk downloads. Without a
 * placeholder the async wrapper renders nothing, and everything below it jumps when the
 * chunk arrives. `minHeight` is the component's usual desktop height.
 */
export function lazyBlock<T extends Component>(loader: AsyncComponentLoader<T>, minHeight: string) {
  return defineAsyncComponent<T>({
    loader,
    delay: 0,
    loadingComponent: defineComponent({
      name: "LazyBlockPlaceholder",
      setup: () => () =>
        h("div", { class: "lazy-block", "aria-busy": "true", style: { minHeight } }),
    }),
  });
}
