import { ref } from "vue";

// Session-only choices; a saved plan persists its own selected catalog IDs.
export const selectedPlanCourses = ref<string[]>([]);
export const explorationGoal = ref<string | null>(null);
export const studentDataRevision = ref(0);
export function queuePlanCourse(id: string) {
  if (!selectedPlanCourses.value.includes(id) && selectedPlanCourses.value.length < 23)
    selectedPlanCourses.value = [...selectedPlanCourses.value, id];
}
export function queuePlanCourses(ids: string[], goal: string) {
  selectedPlanCourses.value = [...new Set([...selectedPlanCourses.value, ...ids])].slice(0, 23);
  explorationGoal.value = goal.trim().slice(0, 500);
}
export function removePlanCourse(id: string) {
  selectedPlanCourses.value = selectedPlanCourses.value.filter((value) => value !== id);
}
