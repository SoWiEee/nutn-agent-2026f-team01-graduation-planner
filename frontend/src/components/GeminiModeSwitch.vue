<script setup lang="ts">
import { Switch } from "@ui-sdk/vue/switch";
import UiTooltip from "./UiTooltip.vue";

defineProps<{ enabled: boolean; disabled: boolean }>();
const emit = defineEmits<{ toggle: [] }>();
</script>

<template>
  <UiTooltip
    v-slot="{ trigger }"
    side="top"
    :text="enabled ? '關閉 Gemini，改用證據摘要' : '開啟 Gemini，依課綱證據生成說明'"
  >
    <Switch
      v-bind="trigger"
      class="gemini-switch"
      :checked="enabled"
      aria-label="Gemini 回答模式"
      :aria-describedby="'mode-help'"
      :disabled="disabled"
      @checked-change="emit('toggle')"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M12 2.5c.8 5.2 4.3 8.7 9.5 9.5-5.2.8-8.7 4.3-9.5 9.5-.8-5.2-4.3-8.7-9.5-9.5 5.2-.8 8.7-4.3 9.5-9.5Z"
        />
        <path d="M19 2v3m-1.5-1.5h3M4.5 18v2m-1-1h2" />
      </svg>
      <span>Gemini {{ enabled ? "開啟" : "關閉" }}</span>
    </Switch>
  </UiTooltip>
</template>

<style>
.gemini-switch {
  /* override ui-sdk [data-slot="switch"] fixed track size */
  width: auto;
  height: auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 40px;
  padding: 6px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--muted);
  font-size: var(--text-xs);
  font-weight: 700;
  white-space: nowrap;
  transition:
    background var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out),
    scale 160ms var(--ease-out);
}
.gemini-switch svg {
  width: 19px;
  height: 19px;
}
.gemini-switch[aria-checked="true"] {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--ink);
}
.gemini-switch[aria-checked="true"] svg {
  color: var(--gemini-icon);
  fill: currentColor;
}
@media (hover: hover) and (pointer: fine) {
  .gemini-switch:hover:not(:disabled) {
    border-color: var(--accent);
    color: var(--ink);
  }
}
.gemini-switch:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
@media (prefers-reduced-motion: reduce) {
  .gemini-switch {
    transition: none;
  }
}
</style>
