<script setup lang="ts">
// A single-choice ui-sdk Select with the uispace trigger and list (controls.css + surfaces.css).
import { icons } from "../icons";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@ui-sdk/vue/select";

defineOptions({ inheritAttrs: false });
const props = defineProps<{
  value: string;
  items: readonly { value: string; label: string; disabled?: boolean }[];
  label: string;
  id?: string;
  /** Shown while value is empty. */
  placeholder?: string;
  /** Prints the label above the field instead of only naming it for screen readers. */
  showLabel?: boolean;
  required?: boolean;
  disabled?: boolean;
}>();
const emit = defineEmits<{ change: [value: string] }>();
function change(value: unknown) {
  if (typeof value === "string" && value !== props.value) emit("change", value);
}
</script>

<template>
  <Select
    :value="placeholder && !value ? null : value"
    :items="[...items]"
    :placeholder="placeholder"
    :required="required"
    :disabled="disabled"
    @value-change="change"
  >
    <SelectLabel v-if="showLabel">{{ label }}</SelectLabel>
    <SelectTrigger
      :id="id"
      :aria-label="showLabel ? undefined : label"
      class="ui-select-trigger"
      v-bind="$attrs"
    >
      <SelectValue />
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronDown" /></svg>
    </SelectTrigger>
    <SelectContent class="ui-select-content">
      <SelectItem
        v-for="item in items"
        :key="item.value"
        :value="item.value"
        :disabled="item.disabled"
        >{{ item.label }}</SelectItem
      >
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
  text-align: start;
  cursor: pointer;
  padding: 4px 10px 4px 14px;
}
.ui-select-trigger svg {
  width: 16px;
  height: 16px;
  flex: none;
  color: var(--muted);
}
.ui-select-trigger > [data-slot="select-value"] {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ui-select-content {
  max-height: 280px;
  overflow: auto;
}
</style>
