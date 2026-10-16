import { ref } from "vue";

// Session-only choices; a saved plan persists its own selected catalog IDs.
export const selectedPlanCourses = ref<string[]>([]);
export const studentDataRevision = ref(0);
export function queuePlanCourse(id: string) {
  if (!selectedPlanCourses.value.includes(id) && selectedPlanCourses.value.length < 23)
    selectedPlanCourses.value = [...selectedPlanCourses.value, id];
}
export function removePlanCourse(id: string) {
  selectedPlanCourses.value = selectedPlanCourses.value.filter((value) => value !== id);
}
