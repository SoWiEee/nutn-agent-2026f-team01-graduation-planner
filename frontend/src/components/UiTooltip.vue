<script setup lang="ts">
/**
 * A short hover/focus hint for an icon control, replacing title="". The control stays the
 * caller's own element: the default slot receives `trigger`, the props to bind on it, e.g.
 *   UiTooltip text="設定" v-slot="{ trigger }"  >  Button v-bind="trigger" …
 * A control that already has an aria-label gets the text as its description, not its name.
 */
import { Tooltip, TooltipContent, TooltipTrigger } from "@ui-sdk/vue/tooltip";

defineProps<{
  text: string;
  /** A key the control answers to, shown as a keycap after the text. */
  keycap?: string;
  side?: "top" | "bottom" | "left" | "right";
  /** Turns the hint off while it has nothing to say; the control keeps working. */
  disabled?: boolean;
  /** "label" when the text is the control's name, so it isn't read twice as a description. */
  type?: "label" | "description";
}>();
</script>

<template>
  <Tooltip :delay="400" :disabled="disabled" :type="type">
    <TooltipTrigger>
      <template #render="{ props }"><slot :trigger="props" /></template>
    </TooltipTrigger>
    <TooltipContent class="ui-tooltip" :side="side ?? 'bottom'" :side-offset="6">
      {{ text }}<kbd v-if="keycap" data-slot="kbd" aria-hidden="true">{{ keycap }}</kbd>
    </TooltipContent>
  </Tooltip>
</template>

<style>
/* Unscoped: the content renders in the top layer, outside this component's subtree. */
.ui-tooltip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: 260px;
  padding: 6px 10px;
  font-size: var(--text-xs);
  line-height: 1.4;
}
.ui-tooltip [data-slot="kbd"] {
  padding: 0 5px;
  border-radius: 4px;
  background: color-mix(in oklab, currentColor 16%, transparent);
  color: inherit;
  font: inherit;
}
</style>
