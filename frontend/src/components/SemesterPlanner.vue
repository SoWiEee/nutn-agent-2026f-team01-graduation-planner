<script setup lang="ts">
import { ref } from "vue";
import { buildSemesterPlan } from "../api";
import type { SemesterPlanResponse } from "../types";

const maxCredits = ref(15);
const termCount = ref(6);
const loading = ref(false);
const error = ref("");
const plan = ref<SemesterPlanResponse | null>(null);

async function createPlan() {
  loading.value = true;
  error.value = "";
  plan.value = null;
  try {
    plan.value = await buildSemesterPlan({ max_credits: maxCredits.value, term_count: termCount.value });
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "候選計畫暫時無法建立。";
  } finally {
    loading.value = false;
  }
}

function categoryLabel(category: string) {
  return ({
    professional_required: "專業必修",
    professional_elective: "專業選修",
    college_core: "院核心",
    general_education_core: "通識核心",
  } as Record<string, string>)[category] || category;
}

function recordStatusLabel(status: string) {
  return status === "reported_failed" ? "使用者標示未通過" : "沒有匹配紀錄，需先確認";
}
</script>

<template>
  <section class="semester-planner" aria-labelledby="semester-planner-heading">
    <h2 id="semester-planner-heading">多學期候選規劃</h2>
    <p>使用本機修課狀態與 112 規則清單，參考歷年實際開課季節分配課程。只在你按下按鈕時讀取資料，不會送到 Gemini 或保存計畫。</p>
    <form class="planner-options" @submit.prevent="createPlan">
      <label>
        每學期學分上限
        <input v-model.number="maxCredits" type="number" min="3" max="24" required />
      </label>
      <label>
        規劃學期數
        <input v-model.number="termCount" type="number" min="1" max="8" required />
      </label>
      <button class="primary-button" type="submit" :disabled="loading">
        {{ loading ? "正在建立候選規劃…" : "依本機資料建立候選規劃" }}
      </button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="loading" role="status">正在本機整理修課狀態與公開資料…</p>
    <template v-if="plan">
      <p role="status">
        {{ plan.cohort }} 學年度入學 · 從 {{ plan.start_term }} 起 {{ plan.term_count }} 學期 · 每學期最多 {{ plan.max_credits }} 學分 · 條件式候選
      </p>
      <p>歷史開課資料：<a :href="plan.history_source.url" target="_blank" rel="noopener noreferrer">{{ plan.history_source.title }}</a>（{{ plan.history_terms.join("、") }}）。</p>
      <ul class="planner-warnings">
        <li v-for="warning in plan.warnings" :key="warning">{{ warning }}</li>
      </ul>
      <div class="planned-terms">
        <article v-for="semester in plan.terms" :key="semester.term" class="planned-term">
          <h3>{{ semester.term }} 學期 · {{ semester.total_credits }} 學分</h3>
          <p v-if="!semester.courses.length">依目前的歷年資料，沒有可放入此學期的候選課程。</p>
          <ul v-else>
            <li v-for="course in semester.courses" :key="course.code || `${course.category}:${course.title}`">
              <strong>{{ course.code ? `${course.code} ` : "" }}{{ course.title }}</strong>
              · {{ course.credits }} 學分 · {{ categoryLabel(course.category) }} · {{ recordStatusLabel(course.record_status) }}
              <ul class="offering-evidence">
                <li v-for="offering in course.offerings" :key="`${offering.term}-${offering.course_code}`">
                  <a :href="offering.detail_url" target="_blank" rel="noopener noreferrer">{{ offering.term }} · 歷史代碼 {{ offering.course_code }}</a>
                </li>
              </ul>
            </li>
          </ul>
        </article>
      </div>
      <section v-if="plan.pending_confirmation.length" class="planner-gaps">
        <h3>先確認修課狀態</h3>
        <ul>
          <li v-for="course in plan.pending_confirmation" :key="course.code || `${course.category}:${course.title}`">
            {{ course.code ? `${course.code} ` : "" }}{{ course.title }} · {{ categoryLabel(course.category) }}
          </li>
        </ul>
      </section>
      <section v-if="plan.unscheduled.length" class="planner-gaps">
        <h3>未排入學期的候選課程</h3>
        <ul>
          <li v-for="course in plan.unscheduled" :key="course.code || `${course.category}:${course.title}`">
            {{ course.code ? `${course.code} ` : "" }}{{ course.title }} · {{ course.credits }} 學分：{{ course.reason }}
          </li>
        </ul>
      </section>
      <section v-if="plan.unresolved_requirements.length" class="planner-gaps">
        <h3>尚未納入逐門排課的畢業要求</h3>
        <ul>
          <li v-for="item in plan.unresolved_requirements" :key="item.category">
            {{ item.category }}<template v-if="item.required_credits !== null"> · {{ item.required_credits }} 學分</template>：{{ item.reason }}
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<style scoped>
.semester-planner {
  margin: 30px 0;
  padding: 24px;
  border: 1px solid var(--line, #d4d8d1);
  border-radius: 14px;
  background: var(--surface, #fff);
}
.planner-options {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 14px;
  margin: 18px 0;
}
.planner-options label {
  display: grid;
  gap: 6px;
  min-width: 140px;
}
.planner-options input {
  min-height: 42px;
  padding: 8px;
  border: 1px solid var(--line, #d4d8d1);
  border-radius: 6px;
  background: var(--surface, #fff);
  color: var(--ink, #252a26);
}
.planned-terms {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr));
  gap: 12px;
}
.planned-term,
.planner-gaps {
  margin-top: 16px;
  padding: 16px;
  border: 1px solid var(--line, #d4d8d1);
  border-radius: 9px;
}
.planned-term h3,
.planner-gaps h3 {
  margin-top: 0;
  font-size: 17px;
}
.planned-term ul,
.planner-gaps ul {
  padding-left: 20px;
}
.planned-term li + li,
.planner-gaps li + li {
  margin-top: 8px;
}
.offering-evidence {
  margin: 6px 0 12px;
  font-size: 13px;
}
.planner-warnings {
  padding: 16px 22px;
  border-radius: 8px;
  background: var(--surface-muted, #f4f5f2);
}
</style>
