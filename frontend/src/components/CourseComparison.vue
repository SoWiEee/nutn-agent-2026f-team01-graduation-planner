<script setup lang="ts">
import { downloadNotes } from "../download";
import { icons } from "../icons";
import { Button } from "@ui-sdk/vue/button";
import { Checkbox, CheckboxGroup, CheckboxIndicator } from "@ui-sdk/vue/checkbox";
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@ui-sdk/vue/collapsible";
import { Field, FieldLabel } from "@ui-sdk/vue/field";
import { Input } from "@ui-sdk/vue/input";
import { Textarea } from "@ui-sdk/vue/textarea";
import { computed, ref, watch } from "vue";
import { compareCourses } from "../api";
import { explorationGoal } from "../stores/planSelection";
import { comparisonGoal, comparisonIds, setComparisonContext } from "../stores/comparisonContext";
import { useDisplayModeStore } from "../stores/displayMode";
import type { Course, CourseComparisonResponse } from "../types";

const emit = defineEmits<{
  addCourse: [courseId: string];
  addCourses: [courseIds: string[], goal: string];
}>();
const props = defineProps<{ courses: Course[]; initialCourseIds?: string[]; autoRun?: boolean }>();
const displayMode = useDisplayModeStore();
const selected = ref<string[]>([...comparisonIds.value]);
const result = ref<CourseComparisonResponse | null>(null);
const loading = ref(false);
const error = ref("");
const optionsOpen = ref(false);
const goalDraft = ref(comparisonGoal.value || explorationGoal.value || "");
const pendingCourseIds = ref<string[]>([]);
// Earlier courses are compared by their own term's syllabus, so they are listed apart.
const search = ref("");
const courseGroups = computed(() => {
  const term = search.value.trim().toLowerCase();
  const shown = props.courses.filter(
    (course) =>
      `${course.title} ${course.title_en}`.toLowerCase().includes(term) ||
      selected.value.includes(course.course_id),
  );
  return [
    { label: "本學期的課", courses: shown.filter((course) => !course.past_terms) },
    {
      label: "本學期未開，用最近一次的課綱",
      courses: shown.filter((course) => course.past_terms),
    },
  ].filter((group) => group.courses.length);
});
const canCompare = computed(() => selected.value.length >= 2 && selected.value.length <= 4);
const selectedNames = computed(() =>
  selected.value.flatMap((id) => {
    const title = props.courses.find((course) => course.course_id === id)?.title;
    return title ? [title] : [];
  }),
);
watch(
  [selectedNames, goalDraft, selected],
  ([names, goal, ids]) => setComparisonContext(names, goal, ids),
  {
    immediate: true,
  },
);

let handledIds: string[] | undefined;
let queuedIds: string[] | undefined;
watch(
  [() => props.initialCourseIds, () => props.courses],
  ([ids, courses]) => {
    if (!ids?.length) {
      handledIds = undefined;
      queuedIds = undefined;
      return;
    }
    if (ids === handledIds || !courses.length) return;
    handledIds = ids;
    queuedIds = undefined;
    const uniqueIds = [...new Set(ids)];
    const valid =
      uniqueIds.length >= 2 &&
      uniqueIds.length <= 4 &&
      uniqueIds.every((id) => courses.some((course) => course.course_id === id));
    if (props.autoRun && valid && loading.value) {
      queuedIds = uniqueIds;
      return;
    }
    if (props.autoRun && valid) {
      pendingCourseIds.value = [];
      applyInitialCourses(uniqueIds);
      void runComparison();
      return;
    }
    if (selected.value.length || result.value) {
      pendingCourseIds.value = uniqueIds;
      return;
    }
    applyInitialCourses(uniqueIds);
  },
  { immediate: true },
);

watch(loading, (busy) => {
  if (busy || !queuedIds) return;
  const ids = queuedIds;
  queuedIds = undefined;
  pendingCourseIds.value = [];
  applyInitialCourses(ids);
  void runComparison();
});

function applyInitialCourses(ids: string[]) {
  goalDraft.value = explorationGoal.value ?? "";
  selected.value = ids
    .filter((id) => props.courses.some((course) => course.course_id === id))
    .slice(0, 4);
  selectionChanged();
  optionsOpen.value = true;
}

async function usePendingCourses() {
  if (!pendingCourseIds.value.length || loading.value) return;
  applyInitialCourses(pendingCourseIds.value);
  pendingCourseIds.value = [];
  if (canCompare.value) await runComparison();
}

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

function selectionChanged() {
  result.value = null;
  error.value = "";
}

async function runComparison() {
  if (!canCompare.value || loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    result.value = await compareCourses(selected.value);
    optionsOpen.value = false;
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "課程比較暫時無法載入。";
  } finally {
    loading.value = false;
  }
}

function evidenceFor(course: CourseComparisonResponse["courses"][number], aspect: string) {
  return course.evidence.find((item) => item.supported_aspects.includes(aspect));
}

/** A weekly plan is one long sentence; show each week on its own line. */
function byWeek(text: string) {
  return text.replace(/([：；])(?=第 \d+ 週)/g, "$1\n");
}

// One syllabus passage often supports several aspects; show it once under a merged label.
const aspectRows = computed(() => {
  const rows = new Map<string, { aspect: string; labels: string[] }>();
  for (const aspect of result.value?.aspects ?? []) {
    const key = JSON.stringify(
      (result.value?.courses ?? []).map((course) => evidenceFor(course, aspect)?.text ?? ""),
    );
    const label = aspectLabels[aspect] || aspect;
    const row = rows.get(key);
    if (row) row.labels.push(label);
    else rows.set(key, { aspect, labels: [label] });
  }
  return [...rows.values()];
});

type ComparedCourse = CourseComparisonResponse["courses"][number];
/** The earlier row that already shows this course's passage, so a long plan is not repeated. */
function shownIn(course: ComparedCourse, aspect: string) {
  const passage = evidenceFor(course, aspect)?.chunk_id;
  const first = aspectRows.value.find(
    (row) => evidenceFor(course, row.aspect)?.chunk_id === passage,
  );
  return passage && first && first.aspect !== aspect ? first.labels.join("、") : "";
}

/** One line per term: a course taught in several classes that term is still one run. */
function runs(course: ComparedCourse) {
  const byTerm = new Map<
    string,
    ComparedCourse["historical_offerings"][number] & { classes: number }
  >();
  for (const offering of course.historical_offerings) {
    const key = `${offering.term}-${offering.credits}`;
    const run = byTerm.get(key);
    if (!run) byTerm.set(key, { ...offering, classes: 1 });
    else {
      run.classes += 1;
      if (offering.same_code_as_current) Object.assign(run, offering);
    }
  }
  return [...byTerm.values()];
}

function exportComparison() {
  if (!result.value) return;
  downloadNotes(
    "課綱比較",
    result.value.courses.flatMap((course) => [
      course.title + " · " + course.credits + " 學分",
      course.source.url,
      ...aspectRows.value.map(({ aspect, labels }) => {
        const entry = evidenceFor(course, aspect);
        return (
          labels.join("、") +
          "：" +
          (entry ? entry.text + "（" + entry.locator + "）" : "目前收錄資料未涵蓋此面向")
        );
      }),
      "",
    ]),
  );
}

function requirementLabel(requirement?: string) {
  return requirement === "professional_required"
    ? "專業必修"
    : requirement === "professional_elective"
      ? "專業選修"
      : requirement;
}
defineExpose({ result, goalDraft, loading });
</script>

<template>
  <section class="course-comparison" aria-labelledby="course-comparison-heading">
    <h3 id="course-comparison-heading" tabindex="-1">並排比較官方課綱</h3>
    <p class="comparison-intro">
      選 2–4 門課並排看：教什麼、怎麼評分、算不算必修，以及哪些學期開過。
    </p>
    <div v-if="pendingCourseIds.length" class="comparison-handoff" role="status">
      <p>新帶入的課程</p>
      <Button data-variant="secondary" type="button" :disabled="loading" @click="usePendingCourses"
        >{{ pendingCourseIds.length >= 2 ? "比較" : "選取"
        }}{{
          pendingCourseIds
            .map((id) => courses.find((course) => course.course_id === id)?.title ?? id)
            .join("、")
        }}</Button
      >
    </div>
    <Field v-if="goalDraft || explorationGoal" class="comparison-goal">
      <FieldLabel>本次探索目標或選課條件</FieldLabel>
      <Textarea id="comparison-goal" v-model:value="goalDraft" maxlength="500" rows="2" />
    </Field>
    <Collapsible v-model:open="optionsOpen">
      <div class="comparison-actions">
        <CollapsibleTrigger class="comparison-toggle">
          <span>{{ optionsOpen ? "收合課程清單" : "選擇比較課程" }}</span>
          <span class="comparison-count">已選 {{ selected.length }} / 4 門</span>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronDown" /></svg>
          <span v-if="!optionsOpen && selectedNames.length" class="comparison-selected-names">
            已選：{{ selectedNames.join("、") }}
          </span>
        </CollapsibleTrigger>
        <Button
          class="comparison-submit"
          data-variant="primary"
          type="button"
          :disabled="!canCompare || loading"
          @click="runComparison"
        >
          {{ loading ? "正在整理比較資料…" : result ? "更新課程比較" : "建立課程比較" }}
        </Button>
      </div>
      <CollapsiblePanel class="comparison-picker">
        <div class="comparison-picker-inner">
          <p class="comparison-hint">最多選 4 門，至少選 2 門即可比較。</p>
          <Input
            v-model="search"
            class="comparison-search"
            type="search"
            maxlength="80"
            autocomplete="off"
            aria-label="搜尋要比較的課程"
            placeholder="輸入課程名稱"
          />
          <CheckboxGroup
            v-model:value="selected"
            class="comparison-options"
            aria-label="比較課程"
            @value-change="selectionChanged"
          >
            <div
              v-for="group in courseGroups"
              :key="group.label"
              class="comparison-group"
              role="group"
              :aria-label="group.label"
            >
              <p aria-hidden="true">{{ group.label }}</p>
              <label v-for="course in group.courses" :key="course.course_id">
                <Checkbox
                  :value="course.course_id"
                  :disabled="
                    loading || (!selected.includes(course.course_id) && selected.length >= 4)
                  "
                >
                  <CheckboxIndicator aria-hidden="true">✓</CheckboxIndicator>
                </Checkbox>
                <span
                  >{{ course.title }}<small v-if="course.past_terms">{{ course.term }}</small></span
                >
              </label>
            </div>
          </CheckboxGroup>
        </div>
      </CollapsiblePanel>
    </Collapsible>
    <p
      v-if="error"
      class="comparison-error"
      role="alert"
      data-slot="alert"
      data-variant="destructive"
    >
      {{ error }} 請稍後再試。
    </p>
    <p v-else-if="loading" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在讀取本機官方課程資料。
    </p>
    <div v-if="result" class="comparison-next">
      <p>目前比較：{{ result.courses.map((course) => course.title).join("、") }}</p>
      <div>
        <Button
          class="comparison-add"
          :disabled="loading"
          type="button"
          @click="
            emit(
              'addCourses',
              result.courses.map((course) => course.course_id),
              goalDraft.trim(),
            )
          "
        >
          {{ goalDraft || explorationGoal ? "確認目標並將" : "將" }}
          {{ result.courses.length }} 門帶到修課計畫
        </Button>
        <Button data-variant="quiet" type="button" :disabled="loading" @click="exportComparison"
          >下載課綱比較</Button
        >
      </div>
    </div>
    <div
      v-if="result"
      class="comparison-table-scroll"
      tabindex="0"
      role="region"
      aria-labelledby="course-comparison-heading"
    >
      <p class="comparison-scroll-hint">左右捲動表格可查看所有課程。</p>
      <table :style="{ minWidth: `${112 + result.courses.length * 220}px` }">
        <caption>
          公開課綱內容與 112 學年度課程表對照 ·
          {{ result.courses.length }}
          門課
        </caption>
        <thead>
          <tr>
            <th scope="col">比較項目</th>
            <th v-for="course in result.courses" :key="course.course_id" scope="col">
              {{ course.title }}
              <Button
                type="button"
                class="comparison-add-one"
                :aria-label="`只把${course.title}帶到修課計畫`"
                :disabled="loading"
                @click="
                  goalDraft.trim()
                    ? emit('addCourses', [course.course_id], goalDraft.trim())
                    : emit('addCourse', course.course_id)
                "
              >
                只排這門
              </Button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">學分、屬性與資料學期</th>
            <td v-for="course in result.courses" :key="course.course_id">
              {{ course.credits }} 學分 · {{ course.category }} · {{ course.term
              }}{{ course.past ? "（本學期未開）" : "" }}
              <p v-if="course.offered_credits && course.offered_credits !== course.credits">
                {{ course.term }} 開成 {{ course.offered_credits }} 學分，和課程表不同
              </p>
              <p>
                <a :href="course.source.url" target="_blank" rel="noopener noreferrer">官方課綱</a>
              </p>
            </td>
          </tr>
          <tr>
            <th scope="row">112 規則對照</th>
            <td v-for="course in result.courses" :key="course.course_id">
              <template v-if="course.rule_mapping.status === 'verified'">
                {{ course.rule_mapping.curriculum_title }} ·
                {{ requirementLabel(course.rule_mapping.requirement) }}
                <small v-if="displayMode.developerMode"
                  >代碼 {{ course.rule_mapping.curriculum_code }}</small
                >
                <p>
                  <a
                    :href="course.rule_mapping.citation?.url"
                    target="_blank"
                    rel="noopener noreferrer"
                    >{{ course.rule_mapping.citation?.title }} ·
                    {{ course.rule_mapping.citation?.locator }}</a
                  >
                </p>
              </template>
              <span v-else>尚無可驗證的 112 課程對照</span>
            </td>
          </tr>
          <tr>
            <th scope="row">歷年開課紀錄</th>
            <td v-for="course in result.courses" :key="course.course_id">
              <ul v-if="course.historical_offerings.length">
                <li v-for="offering in runs(course)" :key="`${offering.term}-${offering.credits}`">
                  <a :href="offering.detail_url" target="_blank" rel="noopener noreferrer">
                    {{ offering.term
                    }}<template v-if="displayMode.developerMode">
                      · {{ offering.course_code }}</template
                    >
                  </a>
                  <span v-if="offering.classes > 1">{{ offering.classes }} 班</span>
                  <span v-if="offering.credits && offering.credits !== course.credits"
                    >當時 {{ offering.credits }} 學分</span
                  >
                  <span v-else-if="!course.past">{{
                    offering.same_code_as_current
                      ? "與目前課程代碼相同"
                      : "名稱與學分相同，課程代碼不同"
                  }}</span>
                </li>
              </ul>
              <span v-else>涵蓋學期內沒有同名課程的紀錄</span>
            </td>
          </tr>
          <tr v-for="{ aspect, labels } in aspectRows" :key="aspect">
            <th scope="row">{{ labels.join("、") }}</th>
            <td v-for="course in result.courses" :key="course.course_id">
              <span v-if="shownIn(course, aspect)">同「{{ shownIn(course, aspect) }}」</span>
              <template v-else-if="evidenceFor(course, aspect)">
                <p class="comparison-evidence">
                  {{ byWeek(evidenceFor(course, aspect)!.text) }}
                </p>
                <small>{{ evidenceFor(course, aspect)?.locator }}</small>
                <p>
                  <a :href="course.source.url" target="_blank" rel="noopener noreferrer"
                    >查看官方來源</a
                  >
                </p>
              </template>
              <span v-else>目前收錄資料未涵蓋此面向</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="comparison-hint">
        歷年來源：<a :href="result.history_source.url" target="_blank" rel="noopener noreferrer">{{
          result.history_source.title
        }}</a
        >，涵蓋 {{ result.history_terms.join("、") }}。{{
          result.history_basis ===
          "exact title; other credits are marked; course codes remain distinct"
            ? "依課名比對，學分不同的會標出，課程代碼分開保留"
            : result.history_basis
        }}；歷史開課不代表未來確定開課或等同 112 規則採計。
      </p>
    </div>
  </section>
</template>

<style scoped>
.course-comparison {
  margin: 36px 0 28px;
  padding: 16px 28px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--surface);
  corner-shape: superellipse(1.5);
}
.course-comparison h3 {
  margin: 0 0 6px;
  font: 700 var(--text-xl)/var(--leading-tight) var(--font-title);
  letter-spacing: -0.02em;
}
.comparison-intro {
  max-width: 72ch;
  color: var(--muted);
  font-size: var(--text-md);
}
.comparison-toggle {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  flex: 1 1 300px;
  min-height: var(--control-height);
  gap: 12px;
  padding: var(--control-padding-block) var(--control-padding-inline);
  border: 1px solid var(--pencil-soft);
  border-radius: var(--radius-sketch);
  background: var(--surface-subtle);
  color: var(--ink);
  font: 700 var(--text-sm) var(--font-body);
  text-align: left;
  cursor: pointer;
}
.comparison-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 12px;
  margin-top: 20px;
}
@media (hover: hover) and (pointer: fine) {
  .comparison-toggle:hover,
  .comparison-toggle[aria-expanded="true"] {
    border-color: var(--accent);
    background: var(--accent-soft);
  }
}
.comparison-toggle:focus-visible,
.comparison-options label :deep([data-slot="checkbox"]:focus-visible),
.comparison-submit:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.comparison-count {
  margin-left: auto;
  color: var(--muted);
  font-weight: 400;
  font-variant-numeric: tabular-nums;
}
.comparison-selected-names {
  flex-basis: 100%;
  color: var(--muted);
  font-weight: 400;
  line-height: 1.5;
}
.comparison-toggle svg {
  width: 18px;
  height: 18px;
  flex: none;
  fill: none;
  stroke: currentColor;
  transition: transform var(--dur-fast) var(--ease-out);
}
.comparison-toggle[aria-expanded="true"] svg {
  transform: rotate(180deg);
}
.comparison-picker {
  height: var(--collapsible-panel-height);
  overflow: clip;
  transition: height 240ms var(--ease-out);
}
.comparison-picker:is([data-starting-style], [data-ending-style]) {
  height: 0;
}
.comparison-picker-inner {
  min-height: 0;
  overflow: hidden;
}
.comparison-picker-inner > .comparison-hint {
  margin: 16px 0 8px;
}
.comparison-options {
  display: grid;
  gap: 20px;
  padding-bottom: 12px;
}
.comparison-search {
  width: min(100% - 8px, 320px);
  margin: 4px 4px 16px;
}
.comparison-search:focus-within {
  outline-offset: 0;
}
.comparison-evidence {
  white-space: pre-line;
}
.comparison-group {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}
.comparison-group > p {
  grid-column: 1 / -1;
  margin: 0;
  font-weight: 700;
}
.comparison-group small {
  margin-left: 8px;
  font-weight: 400;
}
.comparison-options label {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  min-height: 40px;
  padding: 6px 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
  cursor: pointer;
  line-height: var(--leading-tight);
}
.comparison-options label:has([data-checked]) {
  border-color: var(--accent);
  background: var(--accent-soft);
  font-weight: 700;
}
.comparison-options label:has([data-disabled]):not(:has([data-checked])) {
  opacity: 0.55;
  cursor: not-allowed;
}
.comparison-options label :deep([data-slot="checkbox"]) {
  flex: none;
  width: 16px;
  height: 16px;
  padding: 0;
  border: 1px solid var(--rule);
  border-radius: 3px;
  background: var(--surface);
  color: var(--action-ink);
  font-size: var(--text-xs);
  line-height: 1;
}
.comparison-options label :deep([data-slot="checkbox"][data-checked]) {
  border-color: var(--accent);
  background: var(--accent);
}
.comparison-options span {
  overflow-wrap: anywhere;
}
.comparison-submit {
  min-height: var(--control-height);
  padding: var(--control-padding-block) var(--control-padding-inline);
  border: 1px solid var(--action);
  border-radius: var(--radius-sm);
  background: var(--action);
  color: var(--action-ink);
  font: 700 var(--text-sm) var(--font-body);
  cursor: pointer;
}
@media (hover: hover) and (pointer: fine) {
  .comparison-submit:not(:disabled):hover {
    background: var(--accent-hover);
    border-color: var(--accent-hover);
  }
}
.comparison-submit:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.comparison-hint,
.course-comparison small {
  color: var(--muted);
  font-size: var(--text-xs);
}
.comparison-error {
  color: var(--query-error);
}
.comparison-table-scroll {
  overflow-x: auto;
  margin-top: 24px;
  border-top: 1px solid var(--rule);
}
.comparison-scroll-hint {
  color: var(--muted);
  font-size: var(--text-xs);
}
.course-comparison table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: var(--text-sm);
}
.course-comparison caption {
  padding: 16px 0 12px;
  text-align: left;
  font: 700 var(--text-md)/1.5 var(--font-title);
}
.course-comparison th,
.course-comparison td {
  min-width: 190px;
  padding: 14px 12px;
  border-bottom: 1px solid var(--rule);
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
}
.course-comparison th {
  background: var(--surface-subtle);
  font-weight: 700;
}
.course-comparison thead th {
  color: var(--accent);
  background: var(--accent-soft);
  font-size: var(--text-md);
}
.course-comparison tbody tr:is(:hover, :focus-within) td {
  background: var(--surface-subtle);
}
.course-comparison th:first-child {
  width: 170px;
  min-width: 170px;
  white-space: normal;
}
.course-comparison p {
  margin: 8px 0 0;
}
.course-comparison td ul {
  margin: 0;
  padding-left: 16px;
}
.course-comparison td li + li {
  margin-top: 8px;
}
.course-comparison td li span {
  display: block;
  color: var(--muted);
  font-size: var(--text-xs);
}
.course-comparison a {
  color: var(--accent);
  text-underline-offset: 3px;
}
@media (max-width: 900px) {
  .comparison-group {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .course-comparison {
    padding: 16px;
  }
  .comparison-group {
    grid-template-columns: minmax(0, 1fr);
  }
  .course-comparison table {
    width: max-content;
    table-layout: auto;
  }
  .course-comparison th:first-child {
    width: 112px;
    min-width: 112px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .comparison-picker,
  .comparison-toggle svg {
    transition: none;
  }
}

.comparison-table-scroll th:first-child {
  position: sticky;
  left: 0;
  z-index: 1;
  background: var(--paper);
}
.comparison-table-scroll thead th:first-child {
  z-index: 2;
}
.comparison-add {
  min-height: var(--control-height);
  padding: var(--control-padding-block) var(--control-padding-inline);
  border: 1px solid var(--pencil-soft);
  border-radius: var(--radius-sketch);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
  transition:
    border-color var(--dur-fast) var(--ease-out),
    background var(--dur-fast) var(--ease-out),
    scale 160ms var(--ease-out);
}
.comparison-next {
  padding-top: 20px;
}
.comparison-next p {
  margin: 0 0 12px;
  color: var(--muted);
}
.comparison-next > div {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.comparison-next > .comparison-goal {
  display: grid;
  gap: 8px;
  max-width: 72ch;
  margin: 16px 0;
}
.comparison-goal label {
  font-weight: 700;
}
.comparison-goal textarea {
  min-height: 72px;
  padding: 10px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  resize: none;
}
@media (max-width: 600px) {
  .comparison-submit {
    width: 100%;
  }
}
@media (hover: hover) and (pointer: fine) {
  .comparison-add:hover {
    border-color: var(--accent);
    background: var(--accent-soft);
  }
}
.comparison-add-one {
  display: block;
  margin-top: 6px;
  padding: 2px 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--muted);
  font-size: var(--text-xs);
  font-weight: 400;
  cursor: pointer;
}
@media (hover: hover) and (pointer: fine) {
  .comparison-add-one:hover {
    border-color: var(--accent);
    color: var(--ink);
  }
}
@media (prefers-reduced-motion: reduce) {
  .comparison-add {
    transition: none;
  }
}
</style>

<style scoped>
.comparison-add {
  min-height: var(--control-height);
  display: block;
  margin-top: 0.75rem;
  padding: var(--control-padding-block) var(--control-padding-inline);
  font-size: var(--text-sm);
}

.course-comparison .comparison-intro {
  margin: 0;
  line-height: var(--leading-body);
}
.comparison-next {
  margin-top: 20px;
}
.comparison-add-one {
  display: block;
  margin-top: 8px;
}
.course-comparison th[scope="col"] {
  color: var(--ink);
}
.course-comparison td {
  line-height: var(--leading-body);
}
.comparison-table-scroll:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
</style>
