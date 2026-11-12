<script setup lang="ts">
defineProps<{ enabled: boolean; disabled: boolean }>();
const emit = defineEmits<{ toggle: [] }>();
</script>

<template>
  <button
    class="gemini-switch"
    type="button"
    role="switch"
    :aria-checked="enabled"
    aria-label="Gemini 回答模式"
    :aria-describedby="'mode-help'"
    :title="enabled ? '關閉 Gemini，改用證據摘要' : '開啟 Gemini，依課綱證據生成說明'"
    :disabled="disabled"
    @click="emit('toggle')"
  >
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M12 2.5c.8 5.2 4.3 8.7 9.5 9.5-5.2.8-8.7 4.3-9.5 9.5-.8-5.2-4.3-8.7-9.5-9.5 5.2-.8 8.7-4.3 9.5-9.5Z"
      />
      <path d="M19 2v3m-1.5-1.5h3M4.5 18v2m-1-1h2" />
    </svg>
    <span>Gemini {{ enabled ? "開啟" : "關閉" }}</span>
  </button>
</template>

<style scoped>
.gemini-switch {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 44px;
  padding: 8px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--muted);
  font-size: 0.8125rem;
  font-weight: 600;
  white-space: nowrap;
  transition:
    background var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out);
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
  color: #225a90;
  fill: currentColor;
}
:global(:root[data-theme="dark"]) .gemini-switch[aria-checked="true"] svg {
  color: #98c6f2;
}
.gemini-switch:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--ink);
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
