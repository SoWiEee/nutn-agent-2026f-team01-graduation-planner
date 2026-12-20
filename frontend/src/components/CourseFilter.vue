<script setup lang="ts">
import { Radio, RadioGroup } from "@ui-sdk/vue/radio";

defineProps<{ disabled?: boolean }>();
const model = defineModel<"all" | "required" | "elective">({ required: true });
const options = [
  { value: "all", label: "全部課程" },
  { value: "required", label: "必修課" },
  { value: "elective", label: "選修課" },
] as const;
</script>

<template>
  <RadioGroup v-model:value="model" class="course-filter" aria-label="修課屬性">
    <label v-for="option in options" :key="option.value" class="filter-option">
      <Radio class="sr-only" name="course-filter" :value="option.value" :disabled="disabled" />
      <span>{{ option.label }}</span>
    </label>
  </RadioGroup>
</template>

<style>
.course-filter {
  display: inline-flex;
  flex-direction: row;
  flex-wrap: wrap;
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--paper);
}
.course-filter .filter-option {
  position: relative;
  display: grid;
  place-items: center;
  min-height: 40px;
  padding: 8px 16px;
  border-radius: var(--radius-sm);
  color: var(--muted);
  font-size: var(--text-sm);
  cursor: pointer;
  transition:
    background var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out);
}
.course-filter .filter-option:hover:not(:has([data-disabled])) {
  background: var(--accent-soft);
  color: var(--ink);
}
.course-filter .filter-option:has([data-checked]) {
  background: var(--surface);
  color: var(--ink);
  font-weight: 700;
}
.course-filter .filter-option:has([role="radio"]:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.course-filter .filter-option:has([data-disabled]) {
  opacity: 0.6;
  cursor: not-allowed;
}
@media (prefers-reduced-motion: reduce) {
  .course-filter .filter-option {
    transition: none;
  }
}
</style>
