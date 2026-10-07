import { computed, ref } from "vue";
import { defineStore } from "pinia";
import { getMeta } from "../api";
import type { Course } from "../types";

export const useCatalogStore = defineStore("catalog", () => {
  const courses = ref<Course[]>([]);
  const examples = ref<string[]>([]);
  const selectedCourseId = ref<string | null>(null);
  const loading = ref(true);
  const error = ref("");
  const selectedCourse = computed(
    () => courses.value.find((course) => course.course_id === selectedCourseId.value) ?? null,
  );

  async function load() {
    loading.value = true;
    error.value = "";
    try {
      const meta = await getMeta();
      courses.value = meta.courses;
      examples.value = meta.examples;
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : "課程資料暫時無法載入。";
    } finally {
      loading.value = false;
    }
  }

  function select(courseId: string) {
    selectedCourseId.value = courseId;
  }

  return { courses, examples, selectedCourseId, selectedCourse, loading, error, load, select };
});
