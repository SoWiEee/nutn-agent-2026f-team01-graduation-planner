<script setup lang="ts">
defineProps<{ disabled?: boolean }>();
const model = defineModel<"all" | "required" | "elective">({ required: true });
const options = [
  { value: "all", label: "全部課程" },
  { value: "required", label: "必修課" },
  { value: "elective", label: "選修課" },
] as const;
</script>

<template>
  <div class="course-filter" role="radiogroup" aria-label="修課屬性">
    <label v-for="option in options" :key="option.value" class="filter-option">
      <input
        v-model="model"
        class="sr-only"
        type="radio"
        name="course-filter"
        :value="option.value"
        :disabled="disabled"
      />
      <span>{{ option.label }}</span>
    </label>
  </div>
</template>

<style scoped>
.course-filter {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--paper);
}
.filter-option {
  position: relative;
  display: grid;
  place-items: center;
  min-height: 44px;
  padding: 8px 14px;
  border-radius: var(--radius-sm);
  color: var(--muted);
  font-size: 0.875rem;
  cursor: pointer;
  transition:
    background var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out);
}
.filter-option:hover:not(:has(input:disabled)) {
  background: var(--accent-soft);
  color: var(--ink);
}
.filter-option:has(input:checked) {
  background: var(--surface);
  color: var(--ink);
  font-weight: 700;
}
.filter-option:has(input:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.filter-option:has(input:disabled) {
  opacity: 0.6;
  cursor: wait;
}
@media (prefers-reduced-motion: reduce) {
  .filter-option {
    transition: none;
  }
}
</style>
