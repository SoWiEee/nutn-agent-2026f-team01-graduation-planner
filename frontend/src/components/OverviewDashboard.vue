<script setup lang="ts">
import { downloadNotes } from "../download";
import { Button } from "@ui-sdk/vue/button";
import { computed, onMounted, onUnmounted, ref } from "vue";
import { getStudentRecords, listSemesterPlans } from "../api";
import { icons } from "../icons";
import type { SavedSemesterPlanSummary, StudentRecordsResponse } from "../types";
import UiMeter from "./UiMeter.vue";
import UiTooltip from "./UiTooltip.vue";

const records = ref<StudentRecordsResponse | null>(null);
const plans = ref<SavedSemesterPlanSummary[] | null>(null);
const progressNames: Record<string, string> = {
  professional_required: "專業必修",
  professional_elective: "專業選修",
  college_core: "院核心",
  general_education_core: "通識核心",
  general_education_elective: "通識領域選修",
  free_elective: "自由選修",
};
const confirmedProgress = computed(() =>
  records.value?.status === "imported"
    ? Object.entries(records.value.progress ?? {}).filter(([, value]) => value.required_credits > 0)
    : [],
);
const recordsLoading = ref(true);
const plansLoading = ref(true);
const recordsError = ref("");
const plansError = ref("");
const loading = computed(() => recordsLoading.value || plansLoading.value);
const staleCount = computed(() => plans.value?.filter((plan) => plan.stale).length ?? 0);
const recentPlans = computed(() =>
  [...(plans.value ?? [])]
    .sort((a, b) => timestamp(b.updated_at) - timestamp(a.updated_at) || a.id.localeCompare(b.id))
    .slice(0, 3),
);

function timestamp(value: string) {
  const time = Date.parse(value);
  return Number.isNaN(time) ? 0 : time;
}

function formatDate(value: string) {
  return Number.isNaN(Date.parse(value))
    ? "更新日期待確認"
    : new Intl.DateTimeFormat("zh-TW", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Taipei",
      }).format(new Date(value));
}

// A refresh replaces the displayed snapshot. Late responses, including those from
// an unmounted overview, must never publish older counts or errors.
let requestId = 0;
async function refresh() {
  const id = ++requestId;
  records.value = null;
  plans.value = null;
  recordsError.value = "";
  plansError.value = "";
  recordsLoading.value = true;
  plansLoading.value = true;
  await Promise.all([
    (async () => {
      try {
        const result = await getStudentRecords();
        if (id !== requestId) return;
        if (result.status === "invalid")
          throw new Error("修課紀錄格式無效，請至畢業進度重新匯入。");
        records.value = result;
      } catch (cause) {
        if (id === requestId)
          recordsError.value = cause instanceof Error ? cause.message : "無法讀取修課紀錄。";
      } finally {
        if (id === requestId) recordsLoading.value = false;
      }
    })(),
    (async () => {
      try {
        const result = await listSemesterPlans();
        if (id === requestId) plans.value = result.plans;
      } catch (cause) {
        if (id === requestId)
          plansError.value = cause instanceof Error ? cause.message : "無法讀取已保存的計畫。";
      } finally {
        if (id === requestId) plansLoading.value = false;
      }
    })(),
  ]);
}

// Nothing imported and nothing saved: show the three-step path instead of zero counts.
const firstRun = computed(
  () =>
    !recordsError.value &&
    !plansError.value &&
    records.value !== null &&
    (records.value.status === "not_imported" || records.value.summary.record_count === 0) &&
    plans.value !== null &&
    plans.value.length === 0,
);

const nextStep = computed(() => {
  if (!records.value) return null;
  if (records.value.status === "not_imported" || records.value.summary.record_count === 0)
    return {
      text: "匯入修課紀錄",
      detail: "先匯入紀錄，才能對照畢業要求。",
      to: "/graduation#record-manager-heading",
    };
  if (records.value.summary.pending_status_count > 0)
    return {
      text: "確認課程通過狀態",
      detail: "確認尚未回報的狀態，讓畢業進度估算更完整。",
      to: "/graduation#record-manager-heading",
    };
  const remaining = Object.values(records.value.progress ?? {}).some(
    (category) => category.required_credits > category.completed_credits,
  );
  if (remaining)
    return {
      text: "查看畢業要求缺口",
      detail: "核對尚未達門檻的類別，再決定下一步修課方向。",
      to: "/graduation#gaps-heading",
    };
  if (!plans.value) return null;
  if (staleCount.value > 0)
    return {
      text: "核對資料更新後的計畫",
      detail: "已有計畫的資料版本需要重新核對。",
      to: "/plan",
    };
  return {
    text: plans.value.length ? "調整下一學期候選安排" : "建立候選計畫",
    detail: "檢視可安排的課程並保存候選計畫。",
    to: "/plan",
  };
});

onMounted(() => void refresh());
onUnmounted(() => requestId++);
const emit = defineEmits<{ focusAgent: [] }>();
</script>

<template>
  <section class="overview-dashboard" aria-labelledby="overview-dashboard-heading">
    <header class="dashboard-header">
      <div>
        <h2 id="overview-dashboard-heading" class="sr-only">我的規劃概況</h2>
        <p>依你回報的通過狀態估算，並非正式畢業資格認定。</p>
      </div>
      <UiTooltip v-slot="{ trigger }" text="重新整理概況" type="label">
        <Button v-bind="trigger" data-variant="icon" type="button" @click="refresh">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.refresh" /></svg>
          <span class="sr-only">重新整理概況</span>
        </Button>
      </UiTooltip>
    </header>

    <section v-if="firstRun" class="dashboard-start" aria-labelledby="overview-start-heading">
      <h3 id="overview-start-heading">從這裡開始</h3>

      <ol>
        <li data-current>
          <div>
            <strong>問課程顧問</strong>
            <p>說說想學的方向，或比較兩門課。查課不用先匯入紀錄。</p>
          </div>
          <Button type="button" data-variant="primary" @click="emit('focusAgent')">開始對話</Button>
        </li>
        <li>
          <div>
            <strong>匯入修課紀錄</strong>
            <p>想知道還差哪些學分？從 iSTU 或檔案匯入，確認後只存在本機。</p>
          </div>
          <RouterLink data-variant="secondary" to="/graduation#record-manager-heading"
            >匯入修課紀錄</RouterLink
          >
        </li>

        <li>
          <div>
            <strong>建立並帶走計畫</strong>
            <p>試排學期，確認後下載計畫和導師討論。</p>
          </div>
          <RouterLink data-variant="secondary" to="/plan">建立候選計畫</RouterLink>
        </li>
      </ol>
    </section>
    <div v-if="!firstRun" class="dashboard-next" aria-labelledby="overview-next-heading">
      <h3 id="overview-next-heading">下一步建議</h3>

      <p v-if="loading" role="status">
        <span data-slot="spinner" data-size="sm" aria-hidden="true"
          ><span data-slot="spinner-ring"></span></span
        >正在確認下一步…
      </p>
      <template v-else>
        <p v-if="recordsError || plansError">部分資料無法讀取；重試後才能確認完整待辦。</p>
        <template v-if="nextStep">
          <p>{{ nextStep.detail }}</p>
          <RouterLink data-variant="primary" :to="nextStep.to">{{ nextStep.text }}</RouterLink>
        </template>
      </template>
    </div>
    <div v-if="!firstRun" class="dashboard-data" :aria-busy="loading">
      <div class="dashboard-records">
        <h3>修課紀錄</h3>
        <p v-if="recordsLoading" role="status">
          <span data-slot="spinner" data-size="sm" aria-hidden="true"
            ><span data-slot="spinner-ring"></span></span
          >正在載入修課紀錄…
        </p>
        <div
          v-else-if="recordsError"
          role="alert"
          data-slot="alert"
          data-variant="destructive"
          class="dashboard-error"
        >
          <p>修課紀錄載入失敗：{{ recordsError }}</p>
          <Button data-variant="secondary" type="button" @click="refresh">重試修課紀錄</Button>
        </div>
        <template v-else-if="records">
          <p v-if="records.status === 'not_imported'" class="dashboard-empty" data-slot="empty">
            尚未匯入修課紀錄。<RouterLink to="/graduation">前往匯入紀錄</RouterLink>
          </p>
          <p
            v-else-if="records.summary.record_count === 0"
            class="dashboard-empty"
            data-slot="empty"
          >
            已匯入的修課紀錄目前為空。
          </p>
          <div
            v-if="confirmedProgress.length"
            class="dashboard-progress"
            aria-label="已回報通過學分"
          >
            <div v-for="[key, value] in confirmedProgress" :key="key">
              <span>{{ progressNames[key] ?? key }}</span>
              <span>{{ value.completed_credits }} / {{ value.required_credits }} 學分</span>
              <UiMeter
                :value="value.completed_credits"
                :max="value.required_credits"
                :label="`${progressNames[key] ?? key}已回報通過學分`"
                :value-text="`${value.completed_credits} / ${value.required_credits} 學分`"
              />
            </div>
            <p>依已回報通過的紀錄計算，待確認課程不計入。</p>
          </div>
          <dl class="dashboard-metrics">
            <div>
              <dt>已匯入的修課紀錄</dt>
              <dd>{{ records.summary.record_count }} <small>筆</small></dd>
            </div>
            <div data-tone="success">
              <dt>已通過且對應要求</dt>
              <dd>{{ records.summary.reported_passed_count }} <small>筆</small></dd>
            </div>
            <div :data-attention="records.summary.pending_status_count > 0 || undefined">
              <dt>通過狀態待確認</dt>
              <dd>{{ records.summary.pending_status_count }} <small>筆</small></dd>
            </div>
          </dl>
          <Button
            v-if="confirmedProgress.length"
            data-variant="quiet"
            type="button"
            @click="
              downloadNotes('畢業進度', [
                '依自行回報的通過狀態估算，非正式畢業資格認定。',
                ...confirmedProgress.map(
                  ([key, v]) =>
                    (progressNames[key] ?? key) +
                    '：' +
                    v.completed_credits +
                    ' / ' +
                    v.required_credits +
                    ' 學分',
                ),
              ])
            "
            >下載畢業核對清單</Button
          ></template
        >
      </div>

      <div class="dashboard-plans">
        <h3>修課計畫</h3>
        <p v-if="plansLoading" role="status">
          <span data-slot="spinner" data-size="sm" aria-hidden="true"
            ><span data-slot="spinner-ring"></span></span
          >正在載入修課計畫…
        </p>
        <div
          v-else-if="plansError"
          role="alert"
          data-slot="alert"
          data-variant="destructive"
          class="dashboard-error"
        >
          <p>修課計畫載入失敗：{{ plansError }}</p>
          <Button data-variant="secondary" type="button" @click="refresh">重試修課計畫</Button>
        </div>
        <p v-else-if="plans && plans.length === 0" class="dashboard-empty" data-slot="empty">
          尚未保存計畫。<RouterLink to="/plan">建立候選計畫</RouterLink>
        </p>
        <template v-else-if="plans">
          <dl class="dashboard-metrics">
            <div>
              <dt>已保存的修課計畫</dt>
              <dd>{{ plans.length }} <small>份</small></dd>
            </div>
            <div :data-attention="staleCount > 0 || undefined">
              <dt>需要重新核對</dt>
              <dd>{{ staleCount }} <small>份</small></dd>
            </div>
          </dl>
          <h3 class="dashboard-recent-heading">最近保存的計畫</h3>
          <p class="dashboard-take-away">繼續上次的計畫，或開啟其他版本下載、列印。</p>
          <ul class="dashboard-recent">
            <li v-for="(plan, i) in recentPlans" :key="plan.id">
              <RouterLink :to="{ path: '/plan', query: { plan_id: plan.id } }">
                <strong>{{ plan.title }}</strong
                ><span v-if="i === 0" aria-hidden="true" class="resume-label">繼續 →</span>
                <time :datetime="plan.updated_at">{{ formatDate(plan.updated_at) }}</time>
                <span class="dashboard-plan-status" :class="{ 'is-stale': plan.stale }">
                  {{ plan.stale ? "需要重新核對" : "與目前資料版本一致" }}
                </span>
              </RouterLink>
            </li>
          </ul>
        </template>
      </div>
    </div>
  </section>
</template>

<style scoped>
.overview-dashboard {
  container-type: inline-size;
}
.dashboard-header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 12px;
}
.dashboard-header h2 {
  margin-bottom: 6px;
  font-size: clamp(1.375rem, 2.2vw, 1.875rem);
  letter-spacing: -0.02em;
}
.dashboard-header button {
  flex-shrink: 0;
}
.dashboard-header p,
.dashboard-plans p,
.dashboard-empty,
.dashboard-next p {
  color: var(--muted);
  font-size: var(--text-sm);
}
.dashboard-data {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr);
  gap: 16px;
}
.dashboard-data > div {
  min-width: 0;
  padding: clamp(16px, 2.2vw, 26px);
  border-radius: var(--radius-md);
  background: var(--surface);
}
.dashboard-plans > .dashboard-empty {
  font-size: var(--text-md);
}
.overview-dashboard h3 {
  margin: 0 0 12px;
  font: 700 var(--text-md)/1.5 var(--font-title);
}
.dashboard-metrics {
  margin: 0;
}
.dashboard-metrics > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 0;
  border-bottom: 1px solid color-mix(in srgb, var(--ink) 14%, transparent);
}
.dashboard-metrics > div:last-child {
  border-bottom: 0;
}
.dashboard-metrics dt {
  color: var(--muted);
}
.dashboard-records :is(dt, a, .dashboard-empty) {
  color: var(--ink);
}
.dashboard-metrics dd {
  margin: 0;
  font: 700 var(--text-lg)/var(--leading-tight) var(--font-data);
  letter-spacing: 0;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.dashboard-metrics > [data-tone="success"] dd {
  color: var(--success);
}
.dashboard-metrics > [data-attention] dd {
  color: var(--warning);
}
.dashboard-metrics small {
  font: 400 var(--text-sm) var(--font-body);
}
.overview-dashboard .dashboard-recent-heading {
  margin-top: 24px;
}
.dashboard-recent {
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
}
.dashboard-recent li + li {
  border-top: 1px solid var(--rule);
}
.dashboard-recent a {
  display: grid;
  justify-items: start;
  gap: 4px;
  padding: 12px 0;
  overflow-wrap: anywhere;
}
.dashboard-recent time {
  color: var(--muted);
  font-size: var(--text-xs);
}
.dashboard-plan-status {
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--accent-soft);
  color: var(--ink);
  font-size: var(--text-xs);
}
.dashboard-plan-status.is-stale {
  background: var(--warning-soft);
  color: var(--warning);
}
.dashboard-error {
  color: var(--query-error);
  overflow-wrap: anywhere;
}
.dashboard-next {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 4px 20px;
  margin: 0 0 24px;
  padding: 16px 0;
  border-block: 1px solid var(--rule);
}
.dashboard-next :is(h3, p) {
  grid-column: 1;
  margin: 0;
}
.dashboard-next a {
  grid-column: 2;
  grid-row: 1 / span 2;
  justify-self: start;
}
.dashboard-header p {
  margin: 0;
}
.dashboard-records {
  container-type: inline-size;
}
@container (min-width:360px) {
  .dashboard-records .dashboard-metrics {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    border-top: 1px solid var(--rule);
    margin-top: 16px;
    padding-top: 12px;
  }
  .dashboard-records .dashboard-metrics > div {
    display: flex;
    flex-direction: column;
    align-items: start;
    gap: 6px;
    padding: 0;
    border: 0;
  }
  .dashboard-records .dashboard-metrics dt {
    font-size: var(--text-sm);
  }
}
@media (max-width: 760px) {
  .dashboard-next {
    display: flex;
    flex-direction: column;
    align-items: start;
    gap: 8px;
  }
}
.dashboard-next ul {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}
.dashboard-next a:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.dashboard-take-away {
  margin: 0 0 8px;
  color: var(--muted);
  font-size: var(--text-sm);
}
.dashboard-start {
  margin: 8px 0 28px;
}
.dashboard-start h3 {
  margin: 0 0 12px;
}
.dashboard-start ol {
  display: grid;
  gap: 0;
  margin: 0;
  padding: 0;
  list-style: none;
  counter-reset: step;
  border-block: 1px solid var(--rule);
}
.dashboard-start li {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px;
  padding: 18px 0;
  counter-increment: step;
}
.dashboard-start li + li {
  border-top: 1px solid var(--rule);
}
.dashboard-start li::before {
  content: counter(step);
  display: grid;
  place-items: center;
  width: 2rem;
  height: 2rem;
  border: 1px solid var(--pencil-soft);
  border-radius: 50%;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.dashboard-start li[data-current]::before {
  border-color: var(--action);
  background: var(--action);
  color: var(--action-ink);
}
.dashboard-start p {
  margin: 4px 0 0;
  color: var(--muted);
  font-size: var(--text-sm);
}
@media (max-width: 700px) {
  .dashboard-start li {
    grid-template-columns: 2rem minmax(0, 1fr);
  }
  .dashboard-start li > a {
    grid-column: 2;
    justify-self: start;
  }

  .dashboard-data {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }
}
.dashboard-data {
  align-items: start;
}
/* While records and plans load, lay them out as they usually land (records with progress
   above the plans row) and hold the records' loaded height, so neither the plans nor the
   task board below jump when the data arrives. */
.dashboard-data[aria-busy="true"] {
  grid-template-columns: minmax(0, 1fr);
}
.dashboard-data[aria-busy="true"] > .dashboard-records {
  min-height: 24.25rem;
}
.dashboard-progress {
  margin-block: 16px 24px;
}
.dashboard-progress > div {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
  margin-block: 16px;
}
.dashboard-progress .ui-meter {
  grid-column: 1 / -1;
  --meter-height: 8px;
}
.dashboard-progress span:last-of-type {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.dashboard-progress p {
  color: var(--muted);
  font-size: var(--text-sm);
}
.dashboard-data:has(.dashboard-plans > .dashboard-empty) {
  grid-template-columns: minmax(0, 1fr);
}
.dashboard-data .dashboard-plans:has(> .dashboard-empty) {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  align-items: baseline;
  padding: 8px 0;
  background: transparent;
}
.dashboard-plans:has(> .dashboard-empty) :is(h3, p) {
  margin: 0;
}
/* With nothing saved yet, the plans block is one line of text and a link, not a dashed box. */
.dashboard-plans > .dashboard-empty[data-slot="empty"]:not(#v) {
  display: block;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  text-align: start;
  color: var(--muted);
  font-size: var(--text-sm);
}
@container (min-width:640px) {
  .dashboard-data:has(.dashboard-plans > .dashboard-empty)
    .dashboard-records:has(.dashboard-progress) {
    display: grid;
    grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr);
    align-items: start;
    column-gap: 36px;
  }
  .dashboard-records h3 {
    grid-column: 1/-1;
  }
  .dashboard-records .dashboard-progress {
    margin: 0;
  }
  .dashboard-records .dashboard-progress > div:first-child {
    margin-top: 0;
  }
  .dashboard-records .dashboard-progress p {
    margin-bottom: 0;
  }
  .dashboard-data:has(.dashboard-plans > .dashboard-empty) .dashboard-records .dashboard-metrics {
    display: block;
    border: 0;
    padding: 0;
    margin: 0;
  }
  .dashboard-data:has(.dashboard-plans > .dashboard-empty)
    .dashboard-records
    .dashboard-metrics
    > div {
    flex-direction: row;
    justify-content: space-between;
    align-items: center;
    padding-block: 12px;
    border-bottom: 1px solid var(--rule);
  }
}

.resume-label {
  color: var(--accent);
  font-weight: 600;
}
</style>
