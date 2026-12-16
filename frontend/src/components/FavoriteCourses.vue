<script setup lang="ts">
import { computed, ref } from "vue";
import { useFavoritesStore } from "../stores/favorites";
import { explorationGoal } from "../stores/planSelection";
import type { Course } from "../types";

const props = defineProps<{ courses: Course[] }>();
const emit = defineEmits<{
  compare: [ids: string[], goal: string];
  plan: [ids: string[], goal: string];
}>();
const favorites = useFavoritesStore();
const savedCourses = computed(() =>
  props.courses.filter((course) => favorites.has(course.course_id)),
);
const selected = ref<string[]>([]);
const availableSelection = computed(() =>
  selected.value.filter(
    (id) => favorites.has(id) && props.courses.some((course) => course.course_id === id),
  ),
);
function select(id: string, checked: boolean) {
  selected.value = checked
    ? [...new Set([...availableSelection.value, id])].slice(0, 4)
    : availableSelection.value.filter((item) => item !== id);
}
</script>

<template>
  <section class="favorites-panel" aria-labelledby="favorites-heading">
    <h3 id="favorites-heading">收藏課程</h3>
    <p v-if="!savedCourses.length">在課程清單按星號收藏，便可在這裡找到課程。</p>
    <template v-else>
      <p>收藏儲存在此瀏覽器。選取 2–4 門可比較，選取 1–4 門可帶到修課計畫。</p>
      <ul>
        <li v-for="course in savedCourses" :key="course.course_id">
          <label>
            <input
              type="checkbox"
              :checked="availableSelection.includes(course.course_id)"
              :disabled="
                availableSelection.length >= 4 && !availableSelection.includes(course.course_id)
              "
              @change="select(course.course_id, ($event.target as HTMLInputElement).checked)"
            />
            {{ course.title }} · {{ course.credits }} 學分
          </label>
          <button
            type="button"
            :aria-label="`取消收藏${course.title}`"
            @click="favorites.toggle(course.course_id)"
          >
            取消收藏
          </button>
        </li>
      </ul>
      <div class="favorites-actions">
        <button
          type="button"
          class="secondary-button"
          :disabled="availableSelection.length < 2"
          @click="emit('compare', availableSelection, explorationGoal ?? '')"
        >
          比較選取課程
        </button>
        <button
          type="button"
          class="secondary-button"
          :disabled="!availableSelection.length"
          @click="emit('plan', availableSelection, explorationGoal ?? '')"
        >
          帶到修課計畫
        </button>
      </div>
    </template>
  </section>
</template>
