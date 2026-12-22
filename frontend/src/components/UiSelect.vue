<script setup lang="ts">
// A single-choice ui-sdk Select with the uispace trigger and list (controls.css + surfaces.css).
import { icons } from "../icons";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@ui-sdk/vue/select";

defineOptions({ inheritAttrs: false });
const props = defineProps<{
  value: string;
  items: readonly { value: string; label: string }[];
  label: string;
  id?: string;
  disabled?: boolean;
}>();
const emit = defineEmits<{ change: [value: string] }>();
function change(value: unknown) {
  if (typeof value === "string" && value !== props.value) emit("change", value);
}
</script>

<template>
  <Select :value="value" :items="[...items]" :disabled="disabled" @value-change="change">
    <SelectTrigger :id="id" :aria-label="label" class="ui-select-trigger" v-bind="$attrs">
      <SelectValue />
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronDown" /></svg>
    </SelectTrigger>
    <SelectContent class="ui-select-content">
      <SelectItem v-for="item in items" :key="item.value" :value="item.value">{{
        item.label
      }}</SelectItem>
    </SelectContent>
  </Select>
</template>

<style>
.ui-select-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
  min-height: var(--control-height);
  padding: 4px 8px 4px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}
.ui-select-trigger svg {
  width: 16px;
  height: 16px;
  flex: none;
  color: var(--muted);
}
.ui-select-content {
  max-height: 280px;
  overflow: auto;
}
</style>
