<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@ui-sdk/vue/select";
import { computed, onUnmounted, ref, watch } from "vue";
import { compareSemesterPlans } from "../api";
import type {
  PlanComparisonCourse,
  PlanComparisonResponse,
  SavedSemesterPlanSummary,
} from "../types";
import UiDisclosure from "./UiDisclosure.vue";
import UiMeter from "./UiMeter.vue";

const props = withDefaults(
  defineProps<{
    plans: SavedSemesterPlanSummary[];
    loading?: boolean;
    error?: string;
  }>(),
  { loading: false, error: "" },
);
const emit = defineEmits<{ refresh: [] }>();
const planA = ref("");
const planB = ref("");
const planOptions = computed(() =>
  props.plans.map((plan) => ({
    value: plan.id,
    label: `${plan.title} · 第 ${plan.revision} 版${plan.stale ? " · 需要重新核對" : ""}`,
  })),
);
const comparing = ref(false);
const comparisonError = ref("");
const result = ref<PlanComparisonResponse | null>(null);
let requestId = 0;
function invalidate() {
  requestId++;
  comparing.value = false;
  result.value = null;
  comparisonError.value = "";
}
watch([planA, planB], invalidate);
watch(
  () => props.loading,
  (loading) => {
    if (loading) invalidate();
  },
);
watch(
  () => props.plans,
  () => {
    invalidate();
    if (!props.plans.some((plan) => plan.id === planA.value)) planA.value = "";
    if (!props.plans.some((plan) => plan.id === planB.value)) planB.value = "";
  },
);
onUnmounted(() => requestId++);
const canCompare = computed(
  () =>
    !props.loading &&
    !props.error &&
    !comparing.value &&
    planA.value !== planB.value &&
    [planA.value, planB.value].every((id) => props.plans.some((plan) => plan.id === id)),
);
async function compare() {
  if (!canCompare.value) return;
  const id = ++requestId;
  comparing.value = true;
  comparisonError.value = "";
  result.value = null;
  try {
    const response = await compareSemesterPlans(planA.value, planB.value);
    if (id === requestId) result.value = response;
  } catch (cause) {
    if (id === requestId)
      comparisonError.value = cause instanceof Error ? cause.message : "比較暫時無法完成。";
  } finally {
    if (id === requestId) comparing.value = false;
  }
}
const labels: Record<PlanComparisonCourse["type"], string> = {
  unchanged: "安排相同",
  only_a: "僅計畫 A 有",
  only_b: "僅計畫 B 有",
  moved: "移至不同學期",
  scheduled: "未安排 → 已安排",
  unscheduled: "已安排 → 未安排",
};
const changedCourses = computed(
  () =>
    result.value?.courses.filter((row) => row.type !== "unchanged" || row.metadata_changed) ?? [],
);
const unchangedCourses = computed(
  () =>
    result.value?.courses.filter((row) => row.type === "unchanged" && !row.metadata_changed) ?? [],
);
const chartMaximum = computed(() =>
  Math.max(
    1,
    ...(result.value?.term_comparison.flatMap((row) => [row.credits_a ?? 0, row.credits_b ?? 0]) ??
      []),
  ),
);
const numberFormat = new Intl.NumberFormat("zh-TW", { maximumFractionDigits: 2 });
function number(value: number) {
  return numberFormat.format(value);
}
function location(present: boolean, term: string | null) {
  return !present ? "不在此計畫候選中" : (term ?? "尚未安排");
}
</script>

<template>
  <section class="plan-comparison" aria-labelledby="plan-comparison-heading">
    <header class="comparison-header">
      <div>
        <h3 id="plan-comparison-heading">比較兩份計畫</h3>
        <p v-if="plans.length >= 2">選擇 A、B 兩份保存的計畫並排比較，不會改寫任何計畫。</p>
      </div>
      <Button data-variant="secondary" type="button" :disabled="loading" @click="emit('refresh')"
        >重新整理計畫清單</Button
      >
    </header>
    <p v-if="loading" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在載入已保存計畫…
    </p>
    <p
      v-else-if="props.error"
      class="comparison-error"
      role="alert"
      data-slot="alert"
      data-variant="destructive"
    >
      計畫清單載入失敗：{{ props.error }}。請重新整理。
    </p>
    <p v-else-if="plans.length < 2" class="comparison-empty" data-slot="empty">
      目前有
      {{ plans.length }}
      份已保存計畫，至少需要兩份才能比較。
    </p>
    <form v-else @submit.prevent="compare">
      <div class="comparison-selectors">
        <div class="comparison-selector">
          <Select
            :items="planOptions"
            :value="planA || null"
            :disabled="loading"
            placeholder="請選擇計畫 A"
            @value-change="(value) => (planA = value ?? '')"
          >
            <SelectLabel>計畫 A</SelectLabel>
            <SelectTrigger id="compare-plan-a"
              ><SelectValue /><span aria-hidden="true">▾</span></SelectTrigger
            >
            <SelectContent class="comparison-select-content">
              <SelectItem v-for="plan in planOptions" :key="plan.value" :value="plan.value">{{
                plan.label
              }}</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div class="comparison-selector">
          <Select
            :items="planOptions"
            :value="planB || null"
            :disabled="loading"
            placeholder="請選擇計畫 B"
            @value-change="(value) => (planB = value ?? '')"
          >
            <SelectLabel>計畫 B</SelectLabel>
            <SelectTrigger id="compare-plan-b"
              ><SelectValue /><span aria-hidden="true">▾</span></SelectTrigger
            >
            <SelectContent class="comparison-select-content">
              <SelectItem v-for="plan in planOptions" :key="plan.value" :value="plan.value">{{
                plan.label
              }}</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>
      <p v-if="planA && planA === planB">請選擇兩份不同的計畫。</p>
      <Button data-variant="primary" type="submit" :disabled="!canCompare">
        {{ comparing ? "正在比較…" : "開始比較" }}
      </Button>
    </form>
    <p v-if="comparing" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在讀取兩份已保存的計畫並分析學分安排…
    </p>
    <p
      v-if="comparisonError"
      class="comparison-error"
      role="alert"
      data-slot="alert"
      data-variant="destructive"
    >
      比較失敗：{{ comparisonError }}。可再次按「開始比較」重試；若計畫已刪除，請重新整理清單。
    </p>
    <div v-if="result" class="comparison-result" aria-live="polite">
      <p>{{ result.notice }}</p>
      <ul v-if="result.warnings.length" class="comparison-warnings" aria-label="比較條件與風險提示">
        <li v-for="warning in result.warnings" :key="warning.code">{{ warning.message }}</li>
      </ul>
      <p v-if="!result.same_horizon">規劃範圍不同，以下統計各自使用原計畫的學期，不補零比較。</p>
      <div class="comparison-statistics">
        <article
          v-for="[label, plan] in [
            ['A', result.plan_a],
            ['B', result.plan_b],
          ] as const"
          :key="label"
        >
          <h4>計畫 {{ label }}：{{ plan.title }}</h4>
          <p>
            第 {{ plan.revision }} 版 ·
            {{ plan.stale ? "規劃依據需要重新核對" : "目前依據版本一致" }}
          </p>
          <p>
            {{ plan.start_term }} 起 · {{ plan.term_count }} 學期 · 上限
            {{ plan.max_credits }} 學分／學期
          </p>
          <UiDisclosure summary="保存的依據版本">
            <code>{{ plan.basis_version }}</code>
          </UiDisclosure>
          <dl>
            <div>
              <dt>規劃總學分（已安排）</dt>
              <dd>{{ number(plan.total_credits) }}</dd>
            </div>
            <div>
              <dt>平均每學期學分</dt>
              <dd>{{ number(plan.average_credits) }}</dd>
            </div>
            <div>
              <dt>單學期最高學分</dt>
              <dd>{{ number(plan.maximum_credits) }}</dd>
            </div>
            <div>
              <dt>單學期最低學分</dt>
              <dd>{{ number(plan.minimum_credits) }}</dd>
            </div>
            <div>
              <dt>學分分布母體標準差</dt>
              <dd>{{ number(plan.population_stddev) }}</dd>
            </div>
            <div>
              <dt>尚未安排的候選課程</dt>
              <dd>{{ plan.unscheduled_count }} 門</dd>
            </div>
          </dl>
        </article>
      </div>
      <UiDisclosure class="comparison-formula" summary="指標怎麼計算？">
        <p>
          每份計畫以原規劃的 N 個學期（含 0 學分學期）計算，μ＝Σxᵢ／N；母體標準差
          σ＝√(Σ(xᵢ−μ)²／N)。不計入未安排候選，學分分布不代表課程難度。
        </p>
      </UiDisclosure>
      <section class="comparison-chart" aria-labelledby="comparison-load-heading">
        <h4 id="comparison-load-heading">各學期學分負擔</h4>
        <p>按實際學期對齊，A、B 使用相同圖表刻度；「不在規劃範圍」不同於 0 學分。</p>
        <div v-for="row in result.term_comparison" :key="row.term" class="comparison-term">
          <strong>{{ row.term }} 學期</strong>
          <div
            v-for="side in ['a', 'b'] as const"
            :key="side"
            class="comparison-bar"
            :class="`bar-${side}`"
          >
            <span>計畫 {{ side.toUpperCase() }}</span>
            <template v-if="row[`credits_${side}`] !== null">
              <UiMeter
                :value="row[`credits_${side}`]!"
                :max="chartMaximum"
                :label="`${row.term} 計畫 ${side.toUpperCase()} 學分`"
                :value-text="`${row[`credits_${side}`]} 學分`"
              />
              <span>{{ number(row[`credits_${side}`]!) }} 學分</span>
            </template>
            <span v-else class="comparison-missing">不在規劃範圍</span>
          </div>
        </div>
      </section>
      <section class="comparison-changes" aria-labelledby="comparison-changes-heading">
        <h4 id="comparison-changes-heading">
          課程新增、移除與安排差異 · {{ result.difference_count }} 門
        </h4>
        <p>差異方向以 A → B 解讀；僅存在一邊代表候選清單不同，不代表已替你新增或移除課程。</p>
        <p v-if="!changedCourses.length" class="comparison-empty" data-slot="empty">
          兩份計畫的候選課程與安排相同，沒有課程差異。
        </p>
        <ul v-else class="comparison-course-list">
          <li v-for="course in changedCourses" :key="course.course_key">
            <strong>{{ course.title }} · {{ labels[course.type] }}</strong>
            <code>{{ course.course_key }}</code>
            <p v-if="course.metadata_changed">
              課程資料不同：A「{{ course.title_a }}」{{ course.credits_a }} 學分；B「{{
                course.title_b
              }}」{{ course.credits_b }} 學分。
            </p>
            <p v-else>{{ course.credits }} 學分</p>
            <p>
              A：{{ location(course.present_a, course.term_a) }} → B：{{
                location(course.present_b, course.term_b)
              }}
            </p>
          </li>
        </ul>
        <UiDisclosure v-if="unchangedCourses.length">
          <template #summary>安排相同的課程 · {{ unchangedCourses.length }} 門</template>
          <ul class="comparison-course-list">
            <li v-for="course in unchangedCourses" :key="course.course_key">
              <strong>{{ course.title }} · {{ course.credits }} 學分</strong
              ><code>{{ course.course_key }}</code>
              <p>A：{{ location(true, course.term_a) }}；B：{{ location(true, course.term_b) }}</p>
            </li>
          </ul>
        </UiDisclosure>
      </section>
    </div>
    <p
      v-else-if="!comparing && !comparisonError && !loading && !props.error && plans.length >= 2"
      class="comparison-empty"
      data-slot="empty"
    >
      尚未比較。結果只在本頁記憶體中顯示，不保存私人計畫至瀏覽器儲存空間。
    </p>
  </section>
</template>

<style scoped>
.plan-comparison {
  margin-top: 28px;
  padding: 24px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--surface);
  box-shadow: var(--shadow-card);
  color: var(--ink);
}
.comparison-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
}
.comparison-header button {
  flex-shrink: 0;
}
.plan-comparison h3 {
  margin: 0 0 8px;
}
.plan-comparison h4 {
  margin: 20px 0 8px;
  font-size: var(--text-lg);
}
.plan-comparison p {
  margin: 8px 0;
}
.plan-comparison button,
.plan-comparison [data-slot="select-trigger"] {
  min-height: 42px;
  padding: var(--control-padding-block) var(--control-padding-inline);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
}
.plan-comparison button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.plan-comparison button[type="submit"] {
  margin-top: 12px;
}
.comparison-selectors,
.comparison-statistics {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 24px;
  margin-top: 20px;
}
.comparison-selector {
  display: grid;
  gap: 6px;
  min-width: 0;
}
.comparison-selector [data-slot="select-trigger"] {
  width: 100%;
  min-width: 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  text-align: left;
}
.comparison-select-content {
  max-height: 240px;
  overflow: auto;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-float);
}
.comparison-select-content [data-slot="select-item"] {
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.comparison-select-content [data-highlighted] {
  background: var(--accent-soft);
}
.comparison-result {
  margin-top: 24px;
}
.comparison-statistics article {
  min-width: 0;
}
.comparison-statistics dl {
  margin: 16px 0;
}
.comparison-statistics dl > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--rule);
}
.comparison-statistics dt,
.comparison-empty,
.comparison-formula,
.comparison-chart > p {
  color: var(--muted);
}
.comparison-statistics dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.plan-comparison code {
  display: block;
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}
.comparison-warnings {
  padding: 16px 16px 16px 32px;
  background: var(--warning-soft);
  color: var(--warning);
  border-radius: var(--radius-sm);
}
.comparison-error {
  color: var(--query-error);
}
.comparison-term {
  padding: 16px 0;
  border-bottom: 1px solid var(--rule);
}
.comparison-bar {
  display: grid;
  grid-template-columns: 56px minmax(0, 1fr) 86px;
  gap: 12px;
  align-items: center;
  font-size: var(--text-sm);
  margin-top: 8px;
}
.comparison-bar .ui-meter {
  --meter-height: 12px;
}
.bar-b .ui-meter {
  --meter-fill: var(--warning);
}
.comparison-missing {
  grid-column: 2 / -1;
  color: var(--muted);
}
.comparison-course-list {
  padding-left: 20px;
}
.comparison-course-list li {
  padding: 12px 0;
  overflow-wrap: anywhere;
}
.plan-comparison :deep(.ui-disclosure-trigger) {
  cursor: pointer;
}
@media (max-width: 700px) {
  .plan-comparison {
    padding: 16px;
  }
  .comparison-header {
    flex-direction: column;
  }
  .comparison-selectors,
  .comparison-statistics {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  .comparison-bar {
    grid-template-columns: 48px minmax(0, 1fr) 64px;
    gap: 6px;
    font-size: var(--text-xs);
  }
}
</style>
