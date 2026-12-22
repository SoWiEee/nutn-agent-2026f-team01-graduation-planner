<script setup lang="ts">
import { icons } from "../icons";
import { Button } from "@ui-sdk/vue/button";
import { computed, onMounted, ref, watch } from "vue";
import { getGraduationGaps } from "../api";
import { usePreferencesStore } from "../stores/preferences";
import type { Course, GraduationGapsResponse, StudentRecordsResponse } from "../types";
import UiDisclosure from "./UiDisclosure.vue";
import UiMeter from "./UiMeter.vue";

const props = defineProps<{
  refreshKey: number;
  courses: Course[];
  records?: StudentRecordsResponse | null;
}>();
const emit = defineEmits<{ addCourse: [courseID: string] }>();
const preferences = usePreferencesStore();
const gaps = ref<GraduationGapsResponse | null>(null);
const loading = ref(false);
// With no records the page's readiness card already says to import first.
const noRecords = computed(
  () =>
    props.records != null &&
    !(props.records.status === "imported" && props.records.summary.record_count > 0),
);
const recordsConfirmed = computed(
  () =>
    props.records?.status === "imported" &&
    props.records.summary.record_count > 0 &&
    props.records.summary.pending_status_count === 0,
);
const error = ref("");
const categoryNames: Record<string, string> = {
  professional_required: "專業必修",
  professional_elective: "專業選修",
  college_core: "院核心",
  general_education_core: "通識核心",
  general_education_elective: "通識領域選修",
  free_elective: "自由選修",
  general_education_electives: "通識領域選修",
  free_electives: "自由選修",
  field_programs: "領域學程",
  noncredit_conditions: "非學分條件",
  unknown_status: "通過狀態待確認",
  other_credits: "學分和課程表不同",
  unmapped_records: "尚未對照的修課紀錄",
  reported_failed: "使用者標示未通過",
};

function matchingCourse(title: string, credits: number) {
  return props.courses.find((course) => course.title === title && course.credits === credits);
}

function statusText({
  status,
  taken,
}: {
  status: string;
  taken?: { term: string; credits: number };
}) {
  if (taken) return `${taken.term} 修過 ${taken.credits} 學分版，能否採計請先問系辦`;
  return (
    (
      {
        reported_passed: "使用者標示通過",
        reported_failed: "使用者標示未通過，需重新修課或核對",
        in_progress: "修課中，完成後需核對",
        awaiting_confirmation: "通過狀態未知，需確認",
        no_matching_record: "尚無精確對照紀錄，需確認",
      } as Record<string, string>
    )[status] ?? status
  );
}

async function load() {
  const year = preferences.preferences?.entry_year;
  if (!year) return;
  loading.value = true;
  error.value = "";
  try {
    gaps.value = await getGraduationGaps(year);
  } catch (cause) {
    gaps.value = null;
    error.value = cause instanceof Error ? cause.message : "無法讀取待確認項目。";
  } finally {
    loading.value = false;
  }
}

watch(() => [preferences.preferences?.entry_year, props.refreshKey, props.records], load, {
  immediate: true,
});
onMounted(async () => {
  if (!preferences.preferences) {
    try {
      await preferences.load();
    } catch {
      return;
    }
  }
});
</script>

<template>
  <section class="graduation-gaps" aria-labelledby="gaps-heading">
    <h3 id="gaps-heading">畢業要求待確認項目</h3>
    <p>僅支援 112 學年度入學的部分規則。通過學分依你的回報計算，請核對正式紀錄及適用公告。</p>
    <p v-if="loading" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在整理待確認項目…
    </p>
    <p v-else-if="error" class="error" role="alert" data-slot="alert" data-variant="destructive">
      {{ error }} <Button data-variant="secondary" type="button" @click="load">重試</Button>
    </p>
    <template v-else-if="gaps">
      <p v-if="gaps.status === 'unsupported_cohort'" role="status">
        目前只支援 112 學年度入學的部分規則。{{ gaps.next_action }}
      </p>
      <template v-else>
        <p v-if="!noRecords && recordsConfirmed" class="next-action">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.arrowRight" /></svg>
          <span
            ><strong>下一步：</strong>{{ gaps.next_action }}
            <RouterLink
              v-if="gaps.unresolved.some((item) => item.category === 'unmapped_records')"
              to="/sources"
              >查看官方採計規則</RouterLink
            >
          </span>
        </p>
        <p v-if="!recordsConfirmed" class="gaps-pending-note">修課狀態確認完整後才估算剩餘學分。</p>
        <div class="gap-categories">
          <section
            v-for="category in gaps.categories"
            :key="category.category"
            :data-state="
              !recordsConfirmed ? 'unknown' : category.remaining_credits === 0 ? 'met' : 'short'
            "
          >
            <div class="gap-category-heading">
              <h4>{{ categoryNames[category.category] ?? category.category }}</h4>
              <p v-if="recordsConfirmed">
                <span class="credit-pair"
                  >已標示通過 <strong>{{ category.reported_passed_credits }}</strong> 學分</span
                >
                · <span class="credit-pair">門檻 {{ category.required_credits }} 學分</span>
                <template v-if="category.to_free_elective">
                  ·
                  <span class="credit-pair"
                    >另 {{ category.to_free_elective }} 學分計入自由選修</span
                  >
                </template>
              </p>
              <p v-else>門檻 {{ category.required_credits }} 學分</p>
              <span
                v-if="recordsConfirmed"
                class="gap-state"
                data-slot="badge"
                :data-variant="category.remaining_credits === 0 ? 'success' : 'warning'"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path v-if="category.remaining_credits === 0" :d="icons.check" />
                  <path v-else :d="icons.clock" />
                </svg>
                {{
                  category.remaining_credits === 0
                    ? "已達門檻，待正式核對"
                    : `尚差 ${category.remaining_credits} 學分`
                }}
              </span>
              <UiMeter
                v-if="recordsConfirmed && category.required_credits > 0"
                class="gap-meter"
                :value="category.reported_passed_credits"
                :max="category.required_credits"
                :label="`${categoryNames[category.category] ?? category.category}已標示通過學分`"
                :value-text="`${category.reported_passed_credits} / ${category.required_credits} 學分`"
              />
            </div>
            <UiDisclosure v-if="category.items.length">
              <template #summary>查看課程狀態 · {{ category.items.length }} 項</template>
              <ul>
                <li
                  v-for="item in category.items"
                  :key="`${item.code ?? item.title}:${item.status}`"
                >
                  <div class="gap-course-copy">
                    <strong>{{ item.code ? `${item.code} ` : "" }}{{ item.title }}</strong>
                    <span>{{ item.credits }} 學分 · {{ statusText(item) }}</span>
                  </div>
                  <!-- Only courses still ahead go to the plan; one being taken now needs no action. -->
                  <template
                    v-if="!item.taken && !['reported_passed', 'in_progress'].includes(item.status)"
                  >
                    <Button
                      data-variant="secondary"
                      v-if="matchingCourse(item.title, item.credits)"
                      type="button"
                      @click="
                        emit('addCourse', matchingCourse(item.title, item.credits)!.course_id)
                      "
                    >
                      帶到修課計畫
                    </Button>
                    <span v-else class="missing-course">尚無收錄課綱，請核對官方開課資訊。</span>
                  </template>
                </li>
              </ul>
            </UiDisclosure>
          </section>
        </div>
        <section v-if="gaps.unresolved.length" class="unresolved">
          <h4>仍需人工分類與核對</h4>
          <ul>
            <li v-for="(item, index) in gaps.unresolved" :key="`${item.category}:${index}`">
              <strong>{{ categoryNames[item.category] ?? item.category }}</strong>：{{
                item.reason
              }}
            </li>
          </ul>
        </section>
      </template>
    </template>
    <p v-else-if="!preferences.preferences">載入偏好後顯示適用年度的待確認項目。</p>
    <RouterLink to="/sources">查看公開資料來源與適用範圍</RouterLink>
  </section>
</template>

<style scoped>
.graduation-gaps {
  padding-top: 0;
}
.graduation-gaps h3 {
  margin: 0 0 8px;
  font-size: var(--text-xl);
}
.graduation-gaps h4 {
  margin: 0;
  font-size: var(--text-lg);
}
.graduation-gaps > p:first-of-type,
.gaps-pending-note {
  max-width: 72ch;
  color: var(--muted);
  font-size: var(--text-md);
}
.gap-categories {
  margin-top: 24px;
  border-bottom: 1px solid var(--rule);
}
.gap-categories > section {
  padding: 20px 0 8px;
  border-top: 1px solid var(--rule);
}
.gap-category-heading {
  display: grid;
  grid-template-columns: minmax(120px, 0.6fr) minmax(0, 1.5fr) 12rem;
  align-items: baseline;
  gap: 8px 20px;
}
.gap-category-heading p {
  color: var(--muted);
  font-size: var(--text-md);
  font-variant-numeric: tabular-nums;
}
.gap-categories > section {
  --state: var(--warning);
  --state-soft: var(--warning-soft);
}
.gap-categories > section[data-state="met"] {
  --state: var(--success);
  --state-soft: var(--success-soft);
}
.gap-category-heading strong {
  color: var(--ink);
  font-weight: 700;
}
/* uispace badge; only the state colour is ours. */
.gap-state {
  justify-self: end;
  align-self: start;
  height: 24px;
  border-color: color-mix(in oklab, var(--state) 30%, transparent);
  background: var(--state-soft);
  box-shadow: none;
  color: var(--state);
}
.gap-state svg {
  width: 14px;
  height: 14px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.gap-meter {
  grid-column: 2 / -1;
  --meter-fill: var(--state);
  --meter-track: var(--state-soft);
}
.gap-categories :deep(.ui-disclosure-trigger) {
  width: fit-content;
  min-height: 44px;
  padding: 12px 0;
  color: var(--muted);
  font-size: var(--text-sm);
  cursor: pointer;
}
@media (hover: hover) and (pointer: fine) {
  .gap-categories :deep(.ui-disclosure-trigger):hover {
    color: var(--ink);
  }
}
.gap-categories ul {
  padding: 0;
  margin: 0 0 12px;
  list-style: none;
}
.gap-categories li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px 20px;
  padding: 8px 20px;
  background: var(--surface);
  border-bottom: 1px solid var(--rule);
  font-size: var(--text-md);
}
.gap-course-copy {
  display: grid;
  gap: 2px;
}
.gap-course-copy strong {
  font-weight: 700;
}
.gap-course-copy span,
.missing-course {
  color: var(--muted);
  font-size: var(--text-sm);
}
.missing-course {
  max-width: 22ch;
}
.unresolved {
  margin-top: 28px;
}
.unresolved h4 {
  font-size: var(--text-md);
}
.unresolved ul {
  margin: 10px 0 0;
  padding-left: 20px;
  color: var(--muted);
  font-size: var(--text-md);
}
.unresolved li + li {
  margin-top: 8px;
}
.unresolved strong {
  color: var(--ink);
  font-weight: 700;
}
/* A figure never wraps away from its unit. */
.credit-pair {
  white-space: nowrap;
}
.next-action {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-top: 24px;
  padding: 12px 24px;
  color: var(--ink);
  background: var(--surface-subtle);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  font-size: var(--text-md);
}
.next-action svg {
  flex: none;
  width: 20px;
  height: 20px;
  margin-top: 4px;
  fill: none;
  stroke: var(--accent);
}
.graduation-gaps > a {
  display: inline-block;
  margin-top: 16px;
  color: var(--accent);
  font-size: var(--text-sm);
}
.graduation-gaps .error {
  color: var(--query-error);
}
.graduation-gaps button {
  flex-shrink: 0;
  min-height: 42px;
  padding: var(--control-padding-block) var(--control-padding-inline);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  font-weight: 700;
  cursor: pointer;
  transition:
    border-color var(--dur-fast) var(--ease-out),
    background var(--dur-fast) var(--ease-out),
    scale 160ms var(--ease-out);
}
@media (hover: hover) and (pointer: fine) {
  .graduation-gaps button:hover {
    border-color: var(--accent);
    background: var(--accent-soft);
  }
}
.graduation-gaps :is(a, button):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
@media (max-width: 900px) {
  .gap-category-heading {
    grid-template-columns: 1fr auto;
  }
  .gap-category-heading p,
  .gap-meter {
    grid-column: 1 / -1;
  }
}
@media (max-width: 560px) {
  .gap-categories li {
    align-items: flex-start;
    flex-direction: column;
    padding: 12px;
  }
  .missing-course {
    max-width: none;
  }
  .next-action {
    padding: 14px 16px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .graduation-gaps button {
    transition: none;
  }
}
</style>
