<script setup lang="ts">
import {
  Select,
  SelectContent,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@ui-sdk/vue/select";
const sortMode = defineModel<"relevance" | "required" | "credits">({ required: true });
</script>
<template>
  <Select
    :value="sortMode"
    :items="[
      { value: 'relevance', label: '課綱相關性（原始推薦順序）' },
      { value: 'required', label: '必修優先' },
      { value: 'credits', label: '低學分優先' },
    ]"
    @value-change="
      (value) => {
        if (value === 'relevance' || value === 'required' || value === 'credits') sortMode = value;
      }
    "
  >
    <SelectLabel>候選排序</SelectLabel>
    <SelectTrigger id="advisor-sort"
      ><SelectValue /><span aria-hidden="true">▾</span></SelectTrigger
    >
    <SelectContent class="advisor-select-content">
      <SelectItem value="relevance">課綱相關性（原始推薦順序）</SelectItem>
      <SelectItem value="required">必修優先</SelectItem>
      <SelectItem value="credits">低學分優先</SelectItem>
    </SelectContent>
  </Select>
</template>

<style scoped>
[data-slot="select-label"] {
  font-weight: 700;
}
[data-slot="select-trigger"] {
  min-height: 44px;
  padding: 8px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.advisor-select-content {
  max-height: 240px;
  overflow: auto;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 12px 32px rgb(0 0 0 / 0.12);
}
.advisor-select-content [data-slot="select-item"] {
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.advisor-select-content [data-highlighted] {
  background: var(--accent-soft);
}
</style>
