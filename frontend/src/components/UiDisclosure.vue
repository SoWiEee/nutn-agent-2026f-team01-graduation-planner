<script setup lang="ts">
/**
 * The app's one disclosure: ui-sdk Collapsible with a leading chevron, replacing native
 * <details>. The panel stays in the DOM while closed (hidden="until-found"), so page find,
 * server rendering and text queries still see its contents, as they did with <details>.
 * Class and other attributes land on the root, which carries data-open / data-closed.
 */
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@ui-sdk/vue/collapsible";
import { nextTick, useTemplateRef } from "vue";
import { icons } from "../icons";

const props = defineProps<{ summary?: string; detail?: boolean }>();
const open = defineModel<boolean>("open", { default: false });
const root = useTemplateRef<{ $el: HTMLElement }>("root");

/** Opens the panel and moves focus to its trigger, e.g. when a link elsewhere points here. */
async function reveal(options: { scroll?: boolean } = {}) {
  open.value = true;
  await nextTick();
  const el = root.value?.$el;
  el?.querySelector<HTMLElement>('[data-slot="collapsible-trigger"]')?.focus({
    preventScroll: true,
  });
  if (options.scroll) el?.scrollIntoView?.({ block: "start" });
}

defineExpose({ reveal, el: () => root.value?.$el ?? null });
</script>

<template>
  <Collapsible
    ref="root"
    v-model:open="open"
    class="ui-disclosure"
    :data-detail="detail || undefined"
  >
    <CollapsibleTrigger class="ui-disclosure-trigger">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronRight" /></svg>
      <slot name="summary">
        <span>{{ props.summary }}</span>
      </slot>
    </CollapsibleTrigger>
    <CollapsiblePanel class="ui-disclosure-panel" hidden-until-found>
      <slot />
    </CollapsiblePanel>
  </Collapsible>
</template>
