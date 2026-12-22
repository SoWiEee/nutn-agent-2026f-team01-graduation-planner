<script setup lang="ts">
import UiSelect from "./UiSelect.vue";

const sortMode = defineModel<"relevance" | "required" | "credits">({ required: true });
const sortItems = [
  { value: "relevance", label: "課綱相關性（原始推薦順序）" },
  { value: "required", label: "必修優先" },
  { value: "credits", label: "低學分優先" },
];
function change(value: string) {
  if (value === "relevance" || value === "required" || value === "credits") sortMode.value = value;
}
</script>

<template>
  <UiSelect
    id="advisor-sort"
    label="候選排序"
    show-label
    :value="sortMode"
    :items="sortItems"
    @change="change"
  />
</template>
