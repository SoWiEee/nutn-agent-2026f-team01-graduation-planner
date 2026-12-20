<script setup lang="ts">
import {
  SegmentedControl,
  SegmentedControlIndicator,
  SegmentedControlItem,
} from "@ui-sdk/vue/segmented-control";

defineProps<{ disabled?: boolean }>();
const model = defineModel<"all" | "required" | "elective">({ required: true });
const options = [
  { value: "all", label: "全部" },
  { value: "required", label: "必修" },
  { value: "elective", label: "選修" },
] as const;
function change(value: unknown) {
  if (value === "all" || value === "required" || value === "elective") model.value = value;
}
</script>

<template>
  <SegmentedControl
    class="course-filter"
    aria-label="修課屬性"
    :value="model"
    :disabled="disabled"
    @value-change="change"
  >
    <SegmentedControlIndicator />
    <SegmentedControlItem v-for="option in options" :key="option.value" :value="option.value">{{
      option.label
    }}</SegmentedControlItem>
  </SegmentedControl>
</template>

<style>
.course-filter [data-slot="segmented-control-item"] {
  min-height: 30px;
  padding: 4px 14px;
  border: 0;
  background: transparent;
  color: var(--muted);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}
.course-filter [data-slot="segmented-control-item"][data-checked] {
  color: var(--ink);
}
</style>
