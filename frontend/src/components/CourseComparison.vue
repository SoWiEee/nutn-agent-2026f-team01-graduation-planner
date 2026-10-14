<script setup lang="ts">
import { computed, ref } from "vue";
import { compareCourses } from "../api";
import type { Course, CourseComparisonResponse } from "../types";

const props = defineProps<{ courses: Course[] }>();
const selected = ref<string[]>([]);
const result = ref<CourseComparisonResponse | null>(null);
const loading = ref(false);
const error = ref("");
const canCompare = computed(() => selected.value.length >= 2 && selected.value.length <= 4);

const aspectLabels: Record<string, string> = {
  course_approach: "教學方式與目標",
  course_topics: "課程主題",
  final_outcome: "期末成果",
  project_format: "專題形式",
  assessment: "評量方式",
  course_identity: "課程身分與學分",
  prerequisites: "先備知識",
  weekly_sequence: "每週進度",
};

function toggle(courseId: string, checked: boolean) {
  result.value = null;
  error.value = "";
  selected.value = checked
    ? selected.value.length < 4 ? [...selected.value, courseId] : selected.value
    : selected.value.filter((item) => item !== courseId);
}

async function runComparison() {
  if (!canCompare.value || loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    result.value = await compareCourses(selected.value);
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "課程比較暫時無法載入。";
  } finally {
    loading.value = false;
  }
}

function evidenceFor(course: CourseComparisonResponse["courses"][number], aspect: string) {
  return course.evidence.find((item) => item.supported_aspects.includes(aspect));
}
</script>

<template>
  <section class="course-comparison" aria-labelledby="course-comparison-heading">
    <h3 id="course-comparison-heading">並排比較官方課綱</h3>
    <p>選 2–4 門課。比較依據是目前收錄的公開課綱與 112 課程規則對照；沒有證據的格子會標示未收錄。</p>
    <div class="comparison-options">
      <label v-for="course in courses" :key="course.course_id">
        <input
          type="checkbox"
          :value="course.course_id"
          :checked="selected.includes(course.course_id)"
          :disabled="loading || (!selected.includes(course.course_id) && selected.length >= 4)"
          @change="toggle(course.course_id, ($event.target as HTMLInputElement).checked)"
        />
        <span>{{ course.title }}</span>
      </label>
    </div>
    <button class="secondary-button" type="button" :disabled="!canCompare || loading" @click="runComparison">
      {{ loading ? "正在整理比較資料…" : `比較所選課程（${selected.length}/4）` }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!canCompare" class="comparison-hint">請至少選 2 門，最多選 4 門。</p>
    <p v-else-if="loading" role="status">正在讀取本機官方課程資料。</p>
    <div v-if="result" class="comparison-table-scroll">
      <table>
        <caption>公開課綱內容與 112 學年度課程表對照</caption>
        <thead>
          <tr>
            <th scope="col">比較項目</th>
            <th v-for="course in result.courses" :key="course.course_id" scope="col">{{ course.title }}</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">學分、屬性與資料學期</th>
            <td v-for="course in result.courses" :key="course.course_id">
              {{ course.credits }} 學分 · {{ course.category }} · {{ course.term }}
              <p><a :href="course.source.url" target="_blank" rel="noopener noreferrer">官方課綱</a></p>
            </td>
          </tr>
          <tr>
            <th scope="row">112 規則對照</th>
            <td v-for="course in result.courses" :key="course.course_id">
              <template v-if="course.rule_mapping.status === 'verified'">
                {{ course.rule_mapping.curriculum_code }} {{ course.rule_mapping.curriculum_title }} · {{ course.rule_mapping.requirement }}
                <p><a :href="course.rule_mapping.citation?.url" target="_blank" rel="noopener noreferrer">{{ course.rule_mapping.citation?.title }} · {{ course.rule_mapping.citation?.locator }}</a></p>
              </template>
              <span v-else>尚無可驗證的 112 課程對照</span>
            </td>
          </tr>
          <tr>
            <th scope="row">歷年開課紀錄</th>
            <td v-for="course in result.courses" :key="course.course_id">
              <ul v-if="course.historical_offerings.length">
                <li v-for="offering in course.historical_offerings" :key="`${offering.term}-${offering.course_code}`">
                  <a :href="offering.detail_url" target="_blank" rel="noopener noreferrer">
                    {{ offering.term }} · {{ offering.course_code }}
                  </a>
                  <span>{{ offering.same_code_as_current ? "同代碼" : "名稱/學分相同，代碼不同" }}</span>
                </li>
              </ul>
              <span v-else>涵蓋學期內沒有精確課名與學分紀錄</span>
            </td>
          </tr>
          <tr v-for="aspect in result.aspects" :key="aspect">
            <th scope="row">{{ aspectLabels[aspect] || aspect }}</th>
            <td v-for="course in result.courses" :key="course.course_id">
              <template v-if="evidenceFor(course, aspect)">
                <p>{{ evidenceFor(course, aspect)?.text }}</p>
                <small>{{ evidenceFor(course, aspect)?.locator }}</small>
                <p><a :href="course.source.url" target="_blank" rel="noopener noreferrer">查看官方來源</a></p>
              </template>
              <span v-else>目前收錄資料未涵蓋此面向</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="comparison-hint">
        歷年來源：<a :href="result.history_source.url" target="_blank" rel="noopener noreferrer">{{ result.history_source.title }}</a>，涵蓋 {{ result.history_terms.join("、") }}。{{ result.history_basis }}；歷史開課不代表未來確定開課或等同 112 規則採計。
      </p>
    </div>
  </section>
</template>

<style scoped>
.course-comparison {
  margin: 28px 0;
  padding: 22px;
  border: 1px solid var(--line, #d4d8d1);
  border-radius: 12px;
  background: var(--surface, #fff);
}
.comparison-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin: 16px 0;
}
.comparison-options label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.comparison-options input {
  accent-color: var(--accent, #315747);
}
.comparison-hint,
.course-comparison small {
  color: var(--muted, #5f6a63);
}
.comparison-table-scroll {
  overflow-x: auto;
  margin-top: 18px;
}
.course-comparison table {
  width: 100%;
  min-width: 720px;
  border-collapse: collapse;
}
.course-comparison caption {
  padding: 8px;
  text-align: left;
  font-weight: 700;
}
.course-comparison th,
.course-comparison td {
  padding: 12px;
  border: 1px solid var(--line, #d4d8d1);
  text-align: left;
  vertical-align: top;
}
.course-comparison th {
  background: var(--surface-muted, #f4f5f2);
}
.course-comparison p {
  margin: 7px 0 0;
}
</style>
