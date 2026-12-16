import { computed, ref } from "vue";

// Public catalog titles selected in the comparison workspace, kept across navigation.
const titles = ref<string[]>([]);
const ids = ref<string[]>([]);
const goal = ref("");
export const comparisonTitles = computed(() => titles.value);
export const comparisonGoal = computed(() => goal.value);
export const comparisonIds = computed(() => ids.value);
export function setComparisonContext(names: string[], value: string, selectedIds: string[]) {
  titles.value = [...names].slice(0, 4);
  ids.value = [...selectedIds].slice(0, 4);
  goal.value = value.trim().slice(0, 500);
}
