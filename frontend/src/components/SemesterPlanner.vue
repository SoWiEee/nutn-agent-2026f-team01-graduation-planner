<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  buildSemesterPlan,
  createSemesterPlan,
  deleteSemesterPlan,
  getSemesterPlan,
  listSemesterPlans,
  updateSemesterPlan,
} from "../api";
import type { SavedSemesterPlan, SavedSemesterPlanSummary, SemesterPlanResponse } from "../types";

const maxCredits = ref(15);
const termCount = ref(6);
const loading = ref(false);
const error = ref("");
const plan = ref<SemesterPlanResponse | null>(null);
const saved = ref<SavedSemesterPlan | null>(null);
const savedPlans = ref<SavedSemesterPlanSummary[]>([]);
const planTitle = ref("");
const assignments = ref<Record<string, string | null>>({});
const newPlanId = ref("");
const notice = ref("");
const deletePending = ref(false);
const dirty = ref(false);
const candidates = computed(() =>
  plan.value
    ? [...plan.value.terms.flatMap((term) => term.courses), ...plan.value.unscheduled]
    : [],
);
const arrangedTerms = computed(
  () =>
    plan.value?.terms.map((term) => {
      const courses = candidates.value.filter(
        (course) => assignments.value[course.course_key] === term.term,
      );
      return {
        ...term,
        courses,
        total_credits: courses.reduce((total, course) => total + course.credits, 0),
      };
    }) ?? [],
);
const editError = computed(() => {
  if (!plan.value) return "";
  if (arrangedTerms.value.some((term) => term.total_credits > plan.value!.max_credits))
    return "有學期超過學分上限，請調整後再保存。";
  if (
    candidates.value.some(
      (course) =>
        assignments.value[course.course_key] &&
        !course.eligible_semesters.includes(assignments.value[course.course_key]!.split("-")[1]!),
    )
  )
    return "部分安排沒有相同學期的歷年開課依據，請調整後再保存。";
  return "";
});

async function refreshSaved() {
  savedPlans.value = (await listSemesterPlans()).plans;
}

function openSaved(value: SavedSemesterPlan) {
  saved.value = value;
  plan.value = value.snapshot;
  planTitle.value = value.title;
  assignments.value = {
    ...Object.fromEntries(
      value.snapshot.terms.flatMap((term) =>
        term.courses.map((course) => [course.course_key, term.term]),
      ),
    ),
    ...Object.fromEntries(value.snapshot.unscheduled.map((course) => [course.course_key, null])),
    ...value.assignments,
  };
  dirty.value = false;
  deletePending.value = false;
}

async function loadPlan(id: string) {
  if (dirty.value && !window.confirm("尚有未保存的修改。要放棄修改並載入另一份計畫嗎？")) return;
  loading.value = true;
  error.value = "";
  notice.value = "";
  try {
    openSaved(await getSemesterPlan(id));
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "計畫載入失敗。";
  } finally {
    loading.value = false;
  }
}

async function savePlan() {
  if (!plan.value || !planTitle.value.trim() || editError.value || saved.value?.stale) return;
  loading.value = true;
  error.value = "";
  notice.value = "";
  try {
    const common = {
      title: planTitle.value.trim(),
      assignments: { ...assignments.value },
      basis_version: saved.value?.basis_version ?? plan.value.basis_version,
    };
    const value = saved.value
      ? await updateSemesterPlan(saved.value.id, {
          ...common,
          expected_revision: saved.value.revision,
        })
      : await createSemesterPlan({
          ...common,
          id: newPlanId.value,
          options: {
            max_credits: plan.value.max_credits,
            term_count: plan.value.term_count,
            start_term: plan.value.start_term,
            completed_course_ids: [],
          },
        });
    openSaved(value);
    notice.value = "已保存到這台電腦。沒有送出選課，也沒有傳送至 Gemini。";
    await refreshSaved();
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "保存未完成，原計畫保留。";
  } finally {
    loading.value = false;
  }
}

async function removePlan() {
  if (!saved.value) return;
  if (!deletePending.value) {
    deletePending.value = true;
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    await deleteSemesterPlan(saved.value.id);
    saved.value = null;
    plan.value = null;
    dirty.value = false;
    deletePending.value = false;
    notice.value = "已刪除選定計畫；修課紀錄和其他計畫保留。";
    await refreshSaved();
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "刪除未完成。";
  } finally {
    loading.value = false;
  }
}

function exportPlan() {
  if (!saved.value) return;
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(saved.value, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = `semester-plan-${saved.value.id}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

onMounted(async () => {
  try {
    await refreshSaved();
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "無法載入已保存計畫，請重新整理。";
  }
});

async function createPlan() {
  if (dirty.value && !window.confirm("尚有未保存的修改。要放棄修改並建立新候選嗎？")) return;
  loading.value = true;
  error.value = "";
  try {
    plan.value = await buildSemesterPlan({
      max_credits: maxCredits.value,
      term_count: termCount.value,
    });
    saved.value = null;
    newPlanId.value = crypto.randomUUID();
    planTitle.value = "我的修課計畫";
    assignments.value = {
      ...Object.fromEntries(
        plan.value.terms.flatMap((term) =>
          term.courses.map((course) => [course.course_key, term.term]),
        ),
      ),
      ...Object.fromEntries(plan.value.unscheduled.map((course) => [course.course_key, null])),
    };
    dirty.value = false;
    deletePending.value = false;
    notice.value = "候選尚未保存。可調整安排，再按「保存計畫」。";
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
    <p class="planner-privacy">規劃與保存都在本機完成，不送至 Gemini。候選只在你按下保存後留下。</p>
    <section class="saved-plans" aria-labelledby="saved-plans-heading">
      <h3 id="saved-plans-heading">已保存的計畫</h3>
      <p v-if="!savedPlans.length">尚未保存計畫。先建立候選，調整後即可保存。</p>
      <ul v-else>
        <li v-for="item in savedPlans" :key="item.id">
          <button
            type="button"
            :disabled="loading"
            :aria-current="saved?.id === item.id ? 'true' : undefined"
            @click="loadPlan(item.id)"
          >
            {{ item.title }}
          </button>
          <span>{{ item.stale ? "需要重新核對" : "已保存" }} · 第 {{ item.revision }} 版</span>
        </li>
      </ul>
    </section>
    <p v-if="error" class="planner-error" role="alert">{{ error }} 請確認本機服務後重試。</p>
    <p v-else-if="loading" role="status">正在本機整理修課狀態與公開資料…</p>
    <p v-if="notice" role="status" class="planner-privacy">{{ notice }}</p>
    <div v-if="plan" class="planner-result">
      <h3>候選學期</h3>
      <p class="planner-context" role="status">
        {{ plan.cohort }} 學年度入學 · 從 {{ plan.start_term }} 起 {{ plan.term_count }} 學期 ·
        每學期最多 {{ plan.max_credits }} 學分
      </p>
      <p v-if="saved?.stale" class="planner-warnings" role="status">
        資料或規則已更新，這份計畫需要重新核對。原安排仍保留，可匯出；請建立新候選後另存，不會自動覆寫。
      </p>
      <div class="plan-editor">
        <label for="semester-plan-title">計畫名稱</label>
        <input
          id="semester-plan-title"
          v-model="planTitle"
          maxlength="100"
          :disabled="loading || saved?.stale"
          @input="dirty = true"
        />
        <div class="plan-actions">
          <button
            type="button"
            class="primary-button"
            :disabled="loading || !planTitle.trim() || !!editError || saved?.stale"
            @click="savePlan"
          >
            {{ saved ? "保存修改" : "保存計畫" }}
          </button>
          <button v-if="saved" type="button" :disabled="loading" @click="exportPlan">
            匯出已保存版本
          </button>
          <button v-if="saved" type="button" :disabled="loading" @click="removePlan">
            {{ deletePending ? "確認刪除這份計畫" : "刪除計畫" }}
          </button>
          <button
            v-if="deletePending"
            type="button"
            :disabled="loading"
            @click="deletePending = false"
          >
            取消刪除
          </button>
        </div>
        <p v-if="deletePending">只刪除「{{ saved?.title }}」，不會刪除修課紀錄。</p>
        <p v-if="dirty" class="planner-privacy">有尚未保存的修改。</p>
        <p v-if="editError" class="planner-error" role="alert">{{ editError }}</p>
        <details v-if="candidates.length">
          <summary>調整課程安排 · {{ candidates.length }} 門候選</summary>
          <p class="planner-privacy">
            僅能安排已核對的候選課程。歷史開課相同學期不代表未來保證開課。
          </p>
          <label v-for="course in candidates" :key="course.course_key" class="assignment-row">
            <span>{{ course.title }} · {{ course.credits }} 學分</span>
            <select
              v-model="assignments[course.course_key]"
              :disabled="loading || saved?.stale"
              @change="dirty = true"
            >
              <option :value="null">暫不安排</option>
              <option
                v-for="term in plan.terms"
                :key="term.term"
                :value="term.term"
                :disabled="!course.eligible_semesters.includes(term.term.split('-')[1]!)"
              >
                {{ term.term }} 學期
              </option>
            </select>
          </label>
        </details>
      </div>
      <details v-if="plan.verification" class="planner-gaps">
        <summary>規劃核對結果</summary>
        <ul>
          <li v-for="check in plan.verification.checks" :key="check.name">
            {{
              check.status === "passed"
                ? "已核對"
                : check.status === "unknown"
                  ? "待確認"
                  : "未通過"
            }}：{{ check.message }}
          </li>
        </ul>
      </details>
      <ul class="planner-warnings">
        <li v-for="warning in plan.warnings" :key="warning">{{ warning }}</li>
      </ul>
      <div class="planned-terms">
        <article v-for="semester in arrangedTerms" :key="semester.term" class="planned-term">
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
  font: 700 24px/1.4 var(--font-title);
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
.saved-plans {
  margin-top: 28px;
  border-top: 1px solid var(--rule);
  padding-top: 18px;
}
.saved-plans h3 {
  margin: 0 0 8px;
  font-size: 17px;
}
.saved-plans p,
.saved-plans span {
  color: var(--muted);
  font-size: 13px;
}
.saved-plans ul {
  list-style: none;
  padding: 0;
  margin: 0;
}
.saved-plans li {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 6px;
}
.plan-editor {
  margin-top: 20px;
}
.plan-editor > label {
  display: block;
  margin-bottom: 6px;
  font-weight: 700;
}
.plan-editor input,
.plan-editor select {
  box-sizing: border-box;
  min-height: 44px;
  max-width: 100%;
  padding: 9px 12px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  font: inherit;
}
.plan-editor > input {
  width: min(100%, 420px);
}
.plan-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0;
}
.saved-plans button,
.plan-actions button {
  min-height: 44px;
  padding: 9px 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  cursor: pointer;
}
.plan-actions .primary-button {
  background: var(--ink);
  color: var(--surface);
}
.saved-plans button:hover,
.plan-actions button:hover {
  border-color: var(--ink);
}
.saved-plans button[aria-current="true"] {
  font-weight: 700;
  border-color: var(--ink);
}
.plan-editor details {
  margin-top: 22px;
}
.plan-editor summary {
  min-height: 44px;
  padding: 10px 0;
  cursor: pointer;
  font-weight: 700;
}
.assignment-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  border-bottom: 1px solid var(--rule);
  padding: 10px 0;
  font-size: 14px;
}
.semester-planner :is(button, input, select, summary):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.semester-planner :is(button, input, select):disabled {
  opacity: 0.6;
  cursor: not-allowed;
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
