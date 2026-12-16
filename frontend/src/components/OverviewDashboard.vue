<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { computed, onMounted, onUnmounted, ref } from "vue";
import { getStudentRecords, listSemesterPlans } from "../api";
import type { SavedSemesterPlanSummary, StudentRecordsResponse } from "../types";

const records = ref<StudentRecordsResponse | null>(null);
const plans = ref<SavedSemesterPlanSummary[] | null>(null);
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
</script>

<template>
  <section class="overview-dashboard" aria-labelledby="overview-dashboard-heading">
    <header class="dashboard-header">
      <div>
        <h2 id="overview-dashboard-heading">我的規劃概況</h2>
        <p>通過狀態依你回報的內容整理，並非正式畢業資格認定。</p>
      </div>
      <Button class="secondary-button" type="button" @click="refresh">重新整理概況</Button>
    </header>

    <div class="dashboard-next" aria-labelledby="overview-next-heading">
      <h3 id="overview-next-heading">下一步建議</h3>
      <p v-if="loading" role="status">正在確認下一步…</p>
      <template v-else>
        <p v-if="recordsError || plansError">部分資料無法讀取；重試後才能確認完整待辦。</p>
        <template v-if="nextStep">
          <p>{{ nextStep.detail }}</p>
          <RouterLink class="overview-primary" :to="nextStep.to">{{ nextStep.text }}</RouterLink>
        </template>
      </template>
    </div>
    <div class="dashboard-data" :aria-busy="loading">
      <div class="dashboard-records">
        <h3>修課紀錄</h3>
        <p v-if="recordsLoading" role="status">正在載入修課紀錄…</p>
        <div v-else-if="recordsError" role="alert" class="dashboard-error">
          <p>修課紀錄載入失敗：{{ recordsError }}</p>
          <Button class="secondary-button" type="button" @click="refresh">重試修課紀錄</Button>
        </div>
        <template v-else-if="records">
          <p v-if="records.status === 'not_imported'" class="dashboard-empty">
            尚未匯入修課紀錄。<RouterLink to="/graduation">前往匯入紀錄</RouterLink>
          </p>
          <p v-else-if="records.summary.record_count === 0" class="dashboard-empty">
            已匯入的修課紀錄目前為空。
          </p>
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
        </template>
      </div>

      <div class="dashboard-plans">
        <h3>修課計畫</h3>
        <p v-if="plansLoading" role="status">正在載入修課計畫…</p>
        <div v-else-if="plansError" role="alert" class="dashboard-error">
          <p>修課計畫載入失敗：{{ plansError }}</p>
          <Button class="secondary-button" type="button" @click="refresh">重試修課計畫</Button>
        </div>
        <p v-else-if="plans && plans.length === 0" class="dashboard-empty">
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
          <ul class="dashboard-recent">
            <li v-for="plan in recentPlans" :key="plan.id">
              <RouterLink :to="{ path: '/plan', query: { plan_id: plan.id } }">
                <strong>{{ plan.title }}</strong>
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
  padding-block: clamp(12px, 2vw, 22px);
}
.dashboard-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}
.dashboard-header h2 {
  margin-bottom: 6px;
  font-size: clamp(1.375rem, 2.2vw, 1.875rem);
  letter-spacing: -0.025em;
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
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
}
.dashboard-data > div {
  min-width: 0;
  padding: clamp(16px, 2.2vw, 26px);
  border-radius: var(--radius-md);
  background: var(--surface);
}
/* An empty plan card centres its one call to action instead of leaving a blank panel. */
.dashboard-plans:has(> .dashboard-empty) {
  display: grid;
  align-content: center;
  justify-items: center;
  text-align: center;
}
.dashboard-plans > .dashboard-empty {
  font-size: var(--text-md);
}
.dashboard-data > .dashboard-records {
  background: var(--cozy-sage, var(--accent-soft));
}
.overview-dashboard h3 {
  margin: 0 0 12px;
  font: 600 var(--text-md)/1.5 var(--font-title);
}
.dashboard-metrics {
  margin: 0;
}
.dashboard-metrics > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 15px 0;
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
  font: 700 var(--text-2xl)/var(--leading-tight) var(--font-data);
  letter-spacing: -0.03em;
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
  margin-top: 24px;
  padding-top: 20px;
  border-top: 1px solid var(--rule);
}
.dashboard-next ul {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}
.dashboard-next a {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  padding: 0 18px;
  border-radius: var(--radius-sm);
  background: var(--action);
  color: var(--action-ink);
  font-weight: 700;
  text-decoration: none;
}
.dashboard-next a:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
@media (max-width: 700px) {
  .dashboard-header {
    flex-direction: column;
  }
  .dashboard-data {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }
}
</style>
