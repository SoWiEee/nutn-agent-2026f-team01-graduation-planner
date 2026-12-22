<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { Checkbox, CheckboxIndicator } from "@ui-sdk/vue/checkbox";
import { downloadNotes } from "../download";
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
  <section v-if="savedCourses.length" class="favorites-panel" aria-labelledby="favorites-heading">
    <h3 id="favorites-heading">收藏課程 <span>{{ savedCourses.length }}</span></h3>

    <p>收藏儲存在此瀏覽器。選取 2–4 門可比較，選取 1–4 門可帶到修課計畫。</p>
    <ul>
      <li v-for="course in savedCourses" :key="course.course_id">
        <label>
          <Checkbox
            :checked="availableSelection.includes(course.course_id)"
            :disabled="
              availableSelection.length >= 4 && !availableSelection.includes(course.course_id)
            "
            @checked-change="(checked) => select(course.course_id, checked === true)"
            ><CheckboxIndicator
          /></Checkbox>
          {{ course.title }} · {{ course.credits }} 學分
        </label>
        <Button
          data-variant="quiet"
          type="button"
          :aria-label="`取消收藏${course.title}`"
          @click="favorites.toggle(course.course_id)"
        >
          取消收藏
        </Button>
      </li>
    </ul>
    <div class="favorites-actions">
      <Button
        type="button"
        data-variant="secondary"
        @click="
          downloadNotes(
            '收藏課程',
            savedCourses.map((course) => course.title),
          )
        "
      >
        下載收藏清單
      </Button>
      <Button
        type="button"
        data-variant="secondary"
        :disabled="availableSelection.length < 2"
        @click="emit('compare', availableSelection, explorationGoal ?? '')"
      >
        比較選取課程
      </Button>
      <Button
        type="button"
        data-variant="secondary"
        :disabled="!availableSelection.length"
        @click="emit('plan', availableSelection, explorationGoal ?? '')"
      >
        帶到修課計畫
      </Button>
    </div>
  </section>
</template>

<style scoped>
.favorites-panel {
  padding: 12px 0;
  border: 0;
  border-bottom: 1px solid var(--rule);
  border-radius: 0;
  background: transparent;
}
.favorites-panel h3,
.favorites-panel p {
  margin: 0;
}
.favorites-panel ul {
  width: 100%;
}
.favorites-actions {
  width: 100%;
}
</style>
