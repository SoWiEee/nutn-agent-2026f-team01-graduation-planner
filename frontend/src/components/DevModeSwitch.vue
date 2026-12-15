<script setup lang="ts">
import { Switch } from "@ui-sdk/vue/switch";

defineProps<{ enabled: boolean }>();

const emit = defineEmits<{ toggle: [] }>();
</script>

<template>
  <Switch
    class="dev-mode-switch"
    :checked="enabled"
    aria-label="Dev 開發模式"
    title="顯示本次操作與工具紀錄"
    @checked-change="emit('toggle')"
  >
    <span>Dev</span>
    <span class="track" aria-hidden="true"><span class="thumb"></span></span>
  </Switch>
</template>

<style>
.dev-mode-switch {
  /* override ui-sdk [data-slot="switch"] fixed track size */
  width: auto;
  height: auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 40px;
  padding: 0 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--surface);
  color: var(--ink);
  font: 600 var(--text-xs) var(--font-body);
  cursor: pointer;
}

.dev-mode-switch[aria-checked="true"] {
  border-color: var(--success);
  background: var(--success-soft);
  color: var(--success);
}

.dev-mode-switch:hover {
  border-color: var(--accent);
}

.dev-mode-switch:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.dev-mode-switch .track {
  display: inline-flex;
  align-items: center;
  width: 32px;
  height: 18px;
  padding: 2px;
  box-sizing: border-box;
  border-radius: var(--radius-thumb);
  background: var(--accent-soft);
  transition: background var(--dur-fast) var(--ease-out);
}

.dev-mode-switch .thumb {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--muted);
  transition: transform var(--dur-fast) var(--ease-out);
}

.dev-mode-switch[aria-checked="true"] .track {
  background: var(--query-success);
}

.dev-mode-switch[aria-checked="true"] .thumb {
  background: var(--surface);
  transform: translateX(14px);
}

@media (prefers-reduced-motion: reduce) {
  .dev-mode-switch .track,
  .dev-mode-switch .thumb {
    transition: none;
  }
}
</style>
