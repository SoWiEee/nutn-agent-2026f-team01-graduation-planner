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
    plan.value = await buildSemesterPlan({
      max_credits: maxCredits.value,
      term_count: termCount.value,
    });
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "候選計畫暫時無法建立。";
  } finally {
    loading.value = false;
  }
}

function categoryLabel(category: string) {
  return (
    (
      {
        professional_required: "專業必修",
        professional_elective: "專業選修",
        college_core: "院核心",
        general_education_core: "通識核心",
        general_education_electives: "通識領域選修",
        free_electives: "自由選修",
        field_programs: "領域學程",
        noncredit_conditions: "非學分條件",
      } as Record<string, string>
    )[category] || category
  );
}

function recordStatusLabel(status: string) {
  return status === "reported_failed" ? "使用者標示未通過" : "沒有匹配紀錄，需先確認";
}
</script>

<template>
  <section class="semester-planner" aria-labelledby="semester-planner-heading">
    <h2 id="semester-planner-heading">多學期候選規劃</h2>
    <p class="planner-intro">依本機修課狀態、112 規則清單與歷年開課紀錄，排出可檢查的學期候選。</p>
    <form class="planner-options" @submit.prevent="createPlan">
      <label>
        每學期學分上限
        <input
          v-model.number="maxCredits"
          type="number"
          min="3"
          max="24"
          :disabled="loading"
          required
        />
      </label>
      <label>
        規劃學期數
        <input
          v-model.number="termCount"
          type="number"
          min="1"
          max="8"
          :disabled="loading"
          required
        />
      </label>
      <button class="primary-button" type="submit" :disabled="loading">
        {{ loading ? "正在建立候選規劃…" : "建立候選規劃" }}
      </button>
    </form>
    <p class="planner-privacy">按下建立時才讀取本機資料；不送至 Gemini，也不保存候選規劃。</p>
    <p v-if="error" class="planner-error" role="alert">{{ error }} 請確認本機服務後重試。</p>
    <p v-else-if="loading" role="status">正在本機整理修課狀態與公開資料…</p>
    <div v-if="plan" class="planner-result">
      <h3>候選學期</h3>
      <p class="planner-context" role="status">
        {{ plan.cohort }} 學年度入學 · 從 {{ plan.start_term }} 起 {{ plan.term_count }} 學期 ·
        每學期最多 {{ plan.max_credits }} 學分
      </p>
      <ul class="planner-warnings">
        <li v-for="warning in plan.warnings" :key="warning">{{ warning }}</li>
      </ul>
      <div class="planned-terms">
        <article v-for="semester in plan.terms" :key="semester.term" class="planned-term">
          <h4>
            {{ semester.term }} 學期 <span>{{ semester.total_credits }} 學分</span>
          </h4>
          <p v-if="!semester.courses.length">依目前的歷年資料，沒有可放入此學期的候選課程。</p>
          <ul v-else>
            <li
              v-for="course in semester.courses"
              :key="course.code || `${course.category}:${course.title}`"
            >
              <strong>{{ course.code ? `${course.code} ` : "" }}{{ course.title }}</strong>
              <span class="course-meta"
                >{{ course.credits }} 學分 · {{ categoryLabel(course.category) }} ·
                {{ recordStatusLabel(course.record_status) }}</span
              >
              <ul class="offering-evidence">
                <li
                  v-for="offering in course.offerings"
                  :key="`${offering.term}-${offering.course_code}`"
                >
                  <a :href="offering.detail_url" target="_blank" rel="noopener noreferrer"
                    >{{ offering.term }} · 歷史代碼 {{ offering.course_code }}</a
                  >
                </li>
              </ul>
            </li>
          </ul>
        </article>
      </div>
      <details v-if="plan.pending_confirmation.length" class="planner-gaps">
        <summary>先確認修課狀態 · {{ plan.pending_confirmation.length }} 門</summary>
        <ul>
          <li
            v-for="course in plan.pending_confirmation"
            :key="course.code || `${course.category}:${course.title}`"
          >
            {{ course.code ? `${course.code} ` : "" }}{{ course.title }} ·
            {{ categoryLabel(course.category) }}
          </li>
        </ul>
      </details>
      <details v-if="plan.unscheduled.length" class="planner-gaps">
        <summary>未排入學期的候選課程 · {{ plan.unscheduled.length }} 門</summary>
        <ul>
          <li
            v-for="course in plan.unscheduled"
            :key="course.code || `${course.category}:${course.title}`"
          >
            {{ course.code ? `${course.code} ` : "" }}{{ course.title }} ·
            {{ course.credits }} 學分：{{ course.reason }}
          </li>
        </ul>
      </details>
      <details v-if="plan.unresolved_requirements.length" class="planner-gaps">
        <summary>尚未納入逐門排課的畢業要求 · {{ plan.unresolved_requirements.length }} 項</summary>
        <ul>
          <li v-for="item in plan.unresolved_requirements" :key="item.category">
            {{ categoryLabel(item.category)
            }}<template v-if="item.required_credits !== null">
              · {{ item.required_credits }} 學分</template
            >：{{ item.reason }}
          </li>
        </ul>
      </details>
      <p class="planner-source">
        歷史開課資料：<a
          :href="plan.history_source.url"
          target="_blank"
          rel="noopener noreferrer"
          >{{ plan.history_source.title }}</a
        >（{{ plan.history_terms.join("、") }}）。
      </p>
    </div>
  </section>
</template>

<style scoped>
.semester-planner {
  margin: 24px 0 38px;
  padding-bottom: 32px;
  border-bottom: 1px solid var(--rule);
  color: var(--ink);
  font-family: var(--font-body);
}
.semester-planner h2 {
  margin: 0 0 6px;
  font: 700 20px/1.4 var(--font-title);
}
.planner-intro {
  max-width: 72ch;
  margin: 0;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.7;
}
.planner-options {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 12px;
  margin: 20px 0 8px;
}
.planner-options label {
  display: grid;
  gap: 8px;
  width: 148px;
  font-size: 14px;
  font-weight: 700;
}
.planner-options input {
  box-sizing: border-box;
  width: 100%;
  min-height: 44px;
  padding: 8px 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: 16px var(--font-data);
  font-variant-numeric: tabular-nums;
}
.planner-options button {
  min-height: 44px;
  padding: 10px 16px;
}
.planner-options :is(input, button):focus-visible,
.planner-gaps summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.planner-privacy {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
}
.planner-error {
  color: var(--query-error);
}
.planner-result {
  margin-top: 36px;
  animation: plan-reveal var(--dur-fast) var(--ease-out);
}
.planner-result > h3 {
  margin: 0 0 4px;
  font: 700 18px/1.4 var(--font-title);
}
.planner-context {
  margin: 0;
  color: var(--muted);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
.planned-terms {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 24px 30px;
  margin-top: 28px;
}
.planned-term {
  min-width: 0;
  border-top: 1px solid var(--rule);
  padding-top: 14px;
}
.planned-term h4 {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin: 0 0 10px;
  font: 700 17px/1.4 var(--font-title);
}
.planned-term h4 span {
  flex: none;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
.planned-term > p {
  color: var(--muted);
  font-size: 14px;
}
.planned-term ul,
.planner-gaps ul {
  margin: 0;
  padding-left: 18px;
}
.planned-term > ul > li + li {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}
.planned-term strong {
  display: block;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.course-meta {
  display: block;
  margin-top: 2px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}
.offering-evidence {
  margin: 5px 0 0 !important;
  font-size: 12px;
}
.offering-evidence a,
.planner-source a {
  color: var(--accent);
  text-underline-offset: 3px;
}
.planner-warnings {
  margin: 18px 0 0;
  padding: 14px 18px 14px 32px;
  border-radius: var(--radius-sm);
  background: var(--warning-soft);
  color: var(--warning);
  font-size: 14px;
  line-height: 1.7;
}
.planner-warnings li + li {
  margin-top: 4px;
}
.planner-gaps {
  border-top: 1px solid var(--rule);
  margin-top: 20px;
  padding-top: 16px;
}
.planner-gaps summary {
  width: fit-content;
  min-height: 44px;
  padding: 10px 0;
  font-weight: 700;
  cursor: pointer;
}
.planner-gaps ul {
  padding-bottom: 12px;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.7;
}
.planner-gaps li + li {
  margin-top: 7px;
}
.planner-source {
  margin: 22px 0 0;
  color: var(--muted);
  font-size: 13px;
}
@keyframes plan-reveal {
  from {
    opacity: 0.5;
  }
}
@media (max-width: 700px) {
  .planned-terms {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 520px) {
  .planner-options label {
    flex: 1 1 120px;
  }
  .planner-options button {
    width: 100%;
  }
}
@media (prefers-reduced-motion: reduce) {
  .planner-result {
    animation: none;
  }
}
</style>
