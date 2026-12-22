<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { Input } from "@ui-sdk/vue/input";
import { Checkbox, CheckboxGroup, CheckboxIndicator } from "@ui-sdk/vue/checkbox";
import { Radio, RadioGroup, RadioIndicator } from "@ui-sdk/vue/radio";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@ui-sdk/vue/select";
import { computed, nextTick, ref, watch } from "vue";
import { planningWorkflow } from "../api";
import type { AskExecutor, Course, PlanningSupplement, PlanningWorkflowResponse } from "../types";
import ExpandableTextarea from "./ExpandableTextarea.vue";
import UiDisclosure from "./UiDisclosure.vue";

const props = defineProps<{
  developerMode: boolean;
  courses: Course[];
  initialQuestion?: string;
  autoRun?: boolean;
}>();
const examples = ["幫我規劃下一學期的候選課程", "查詢112入學的畢業規則", "計算機圖學的課綱內容"];
const question = ref("");
const executor = ref<AskExecutor>("manual");
const response = ref<PlanningWorkflowResponse | null>(null);
const busy = ref(false);
const error = ref("");
const entryYear = ref("");
const courseId = ref("");
const completedCourseIds = ref<string[]>([]);
const noCourseExclusions = ref(false);
const maxCredits = ref("");
const pendingInitialQuestion = ref("");

watch(
  () => props.initialQuestion,
  (value) => {
    if (!value) return;
    if (props.autoRun && !busy.value) {
      reset();
      question.value = value;
      void submitStart();
      return;
    }
    if (busy.value || response.value) {
      pendingInitialQuestion.value = value;
      return;
    }
    response.value = null;
    question.value = value;
    error.value = "";
    entryYear.value = "";
    courseId.value = "";
    completedCourseIds.value = [];
    noCourseExclusions.value = false;
    maxCredits.value = "";
    void nextTick(() => document.getElementById("planning-question")?.focus());
  },
  // The assistant loads on the first /plan visit, after the routed question is already set.
  { immediate: true },
);

function usePendingQuestion() {
  const value = pendingInitialQuestion.value;
  if (!value || busy.value) return;
  reset();
  question.value = value;
  pendingInitialQuestion.value = "";
  if (props.autoRun) void submitStart();
}

const paused = computed(
  () => response.value?.status === "needs_input" && !!response.value.session_id,
);
const canResume = computed(
  () =>
    paused.value &&
    response.value!.questions.every(({ kind }) => {
      if (kind === "year") return /^[1-9][0-9]{2}$/.test(entryYear.value);
      if (kind === "course") return !!courseId.value;
      if (kind === "credits") return /^(?:[3-9]|1[0-9]|2[0-4])$/.test(maxCredits.value);
      return kind !== "courses" || noCourseExclusions.value || completedCourseIds.value.length > 0;
    }),
);

function optionsFor(questionItem: PlanningWorkflowResponse["questions"][number]) {
  return (
    questionItem.options ??
    props.courses.map((course) => ({ value: course.course_id, label: course.title }))
  );
}

function reset() {
  if (busy.value) return;
  response.value = null;
  pendingInitialQuestion.value = "";
  question.value = "";
  executor.value = "manual";
  error.value = "";
  entryYear.value = "";
  courseId.value = "";
  completedCourseIds.value = [];
  noCourseExclusions.value = false;
  maxCredits.value = "";
  void nextTick(() => document.getElementById("planning-question")?.focus());
}

async function submitStart() {
  if (busy.value || response.value || !question.value.trim()) return;
  busy.value = true;
  error.value = "";
  let focusFollowup = false;
  try {
    response.value = await planningWorkflow({
      question: question.value.trim(),
      executor: executor.value,
    });
    focusFollowup = response.value.status === "needs_input" && !!response.value.session_id;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "請求失敗，請稍後重試。";
  } finally {
    busy.value = false;
  }
  if (focusFollowup) await focusNextQuestion();
}

async function submitResume() {
  if (busy.value || !canResume.value || !response.value?.session_id) return;
  const supplements: PlanningSupplement = {};
  for (const { field } of response.value.questions) {
    if (field === "entry_year") supplements.entry_year = Number(entryYear.value);
    if (field === "course_id") supplements.course_id = courseId.value;
    if (field === "completed_course_ids")
      supplements.completed_course_ids = [...completedCourseIds.value];
    if (field === "max_credits") supplements.max_credits = Number(maxCredits.value);
  }
  busy.value = true;
  error.value = "";
  let focusFollowup = false;
  try {
    response.value = await planningWorkflow({ session_id: response.value.session_id, supplements });
    if (response.value.status === "needs_input") {
      entryYear.value = "";
      courseId.value = "";
      completedCourseIds.value = [];
      noCourseExclusions.value = false;
      maxCredits.value = "";
      focusFollowup = !!response.value.session_id;
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "補充資料未送出，請重試。";
  } finally {
    busy.value = false;
  }
  if (focusFollowup) await focusNextQuestion();
}

async function focusNextQuestion() {
  await nextTick();
  document
    .querySelector<HTMLElement>(
      "#planning-followup input, #planning-followup [data-slot='select-trigger']",
    )
    ?.focus();
}
</script>

<template>
  <section class="planning-assistant" aria-labelledby="planning-assistant-heading">
    <div class="assistant-heading">
      <div>
        <h2 id="planning-assistant-heading" tabindex="-1">規劃與規則查詢</h2>
        <p>
          {{
            autoRun
              ? "在左邊的課程顧問描述需求；需要條件時會在這裡逐步詢問，再整理有來源的候選結果。"
              : "描述需求後，依提示補充條件，即可查看附來源的候選結果。"
          }}
        </p>
      </div>
      <Button
        v-if="response"
        data-variant="secondary"
        type="button"
        :disabled="busy"
        @click="reset"
      >
        重新開始
      </Button>
    </div>
    <div v-if="pendingInitialQuestion" class="assistant-handoff" role="status">
      <p>我的首頁帶入了新需求；目前顯示的規劃結果先保留。</p>
      <Button data-variant="secondary" type="button" :disabled="busy" @click="usePendingQuestion">
        改用新需求重新開始
      </Button>
    </div>

    <p v-if="autoRun && busy && !response" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在查詢…
    </p>
    <form v-if="!response && !autoRun" class="assistant-form" @submit.prevent="submitStart">
      <label for="planning-question">你的問題</label>
      <ExpandableTextarea
        id="planning-question"
        v-model="question"
        label="規劃問題"
        :maxlength="500"
        :rows="3"
        :disabled="busy"
        required
        placeholder="例如：幫我規劃下一學期的候選課程"
      />
      <div class="examples" aria-label="問題範例">
        <Button
          data-variant="secondary"
          v-for="example in examples"
          :key="example"
          type="button"
          :disabled="busy"
          @click="question = example"
        >
          {{ example }}
        </Button>
      </div>
      <fieldset v-if="developerMode" class="executor-choice" :disabled="busy">
        <legend>執行方式（Dev）</legend>
        <RadioGroup
          :value="executor"
          name="planning-executor"
          aria-label="執行方式"
          @value-change="(value) => (executor = value === 'langgraph' ? 'langgraph' : 'manual')"
        >
          <label
            ><Radio value="manual"><RadioIndicator /></Radio> 手動流程</label
          >
          <label
            ><Radio value="langgraph"><RadioIndicator /></Radio> LangGraph</label
          >
        </RadioGroup>
      </fieldset>
      <Button data-variant="primary" type="submit" :disabled="busy || !question.trim()">
        {{ busy ? "正在查詢…" : "開始查詢" }}
      </Button>
    </form>

    <div v-if="response" class="assistant-result">
      <p class="status-message" role="status" aria-live="polite">{{ response.message }}</p>
      <form
        v-if="paused"
        id="planning-followup"
        class="assistant-form followup"
        aria-label="補充規劃條件"
        @submit.prevent="submitResume"
      >
        <template v-for="(item, index) in response.questions" :key="item.field">
          <div v-if="item.kind === 'year'" class="field">
            <label :for="`planning-answer-${index}`">{{ item.label }}</label>
            <Input
              :id="`planning-answer-${index}`"
              v-model="entryYear"
              type="text"
              inputmode="numeric"
              pattern="[1-9][0-9]{2}"
              maxlength="3"
              required
              :disabled="busy"
              placeholder="民國入學年度"
            />
            <p class="hint">目前僅有 112 入學規則的部分已核對資料。</p>
          </div>
          <div v-else-if="item.kind === 'credits'" class="field">
            <label :for="`planning-answer-${index}`">{{ item.label }}</label>
            <Input
              :id="`planning-answer-${index}`"
              v-model="maxCredits"
              type="number"
              min="3"
              max="24"
              step="1"
              required
              :disabled="busy"
              placeholder="3–24"
            />
          </div>
          <div v-else-if="item.kind === 'course'" class="field">
            <Select
              :items="optionsFor(item)"
              :value="courseId || null"
              required
              :disabled="busy"
              placeholder="請選擇課程"
              @value-change="(value) => (courseId = value ?? '')"
            >
              <SelectLabel>{{ item.label }}</SelectLabel>
              <SelectTrigger :id="`planning-answer-${index}`"
                ><SelectValue /><span aria-hidden="true">▾</span></SelectTrigger
              >
              <SelectContent class="assistant-select-content">
                <SelectItem
                  v-for="option in optionsFor(item)"
                  :key="option.value"
                  :value="option.value"
                  >{{ option.label }}</SelectItem
                >
              </SelectContent>
            </Select>
          </div>
          <fieldset
            v-else-if="item.kind === 'courses'"
            class="field course-choices"
            :disabled="busy"
          >
            <legend>{{ item.label }}</legend>
            <p class="hint">
              只勾選你自行確認已修畢的課程，用於排除候選；若不提供自述，選「本次不排除任何課程」。這不是完整修課紀錄，也不計算已得學分。
            </p>
            <CheckboxGroup
              v-model:value="completedCourseIds"
              :disabled="busy"
              aria-label="已修畢課程"
              @value-change="noCourseExclusions = false"
            >
              <label v-for="option in optionsFor(item)" :key="option.value">
                <Checkbox :value="option.value"><CheckboxIndicator>✓</CheckboxIndicator></Checkbox>
                {{ option.label }}
              </label>
            </CheckboxGroup>
            <label
              ><Checkbox
                :checked="noCourseExclusions"
                @checked-change="
                  (checked) => {
                    noCourseExclusions = checked === true;
                    if (checked) completedCourseIds = [];
                  }
                "
                ><CheckboxIndicator>✓</CheckboxIndicator></Checkbox
              >本次不排除任何課程</label
            >
          </fieldset>
        </template>
        <Button data-variant="primary" type="submit" :disabled="busy || !canResume">
          {{ busy ? "正在整理…" : "送出補充條件" }}
        </Button>
      </form>

      <template v-if="response.result">
        <ul v-if="response.result.summary?.length" class="summary-list">
          <li v-for="line in response.result.summary" :key="line">{{ line }}</li>
        </ul>
        <div v-if="response.result.courses?.length" class="table-wrap">
          <table>
            <caption>
              候選課程（目前收錄的
              {{ courses.length }}
              門課）
            </caption>
            <thead>
              <tr>
                <th scope="col">課程</th>
                <th scope="col">學分</th>
                <th scope="col">建議理由</th>
                <th scope="col">來源</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="course in response.result.courses" :key="course.course_id">
                <th scope="row">{{ course.title }}</th>
                <td class="number">{{ course.credits }}</td>
                <td>{{ course.reason }}</td>
                <td>
                  <a :href="course.source.url" target="_blank" rel="noopener noreferrer">{{
                    course.source.title
                  }}</a
                  ><small
                    >{{ course.source.version
                    }}{{ course.source.locator ? ` · ${course.source.locator}` : "" }}</small
                  >
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="response.result.total_credits != null" class="credit-total">
          候選合計 {{ response.result.total_credits }} 學分<template
            v-if="response.result.credit_limit != null"
          >
            · 你提供的上限 {{ response.result.credit_limit }} 學分</template
          >
        </p>
        <div v-if="response.result.warnings.length" class="warnings">
          <h3>仍需確認</h3>
          <ul>
            <li v-for="warning in response.result.warnings" :key="warning">{{ warning }}</li>
          </ul>
        </div>
        <UiDisclosure v-if="response.result.sources.length" class="sources workflow-trace">
          <template #summary>公開來源 · {{ response.result.sources.length }} 筆</template>
          <ul>
            <li v-for="source in response.result.sources" :key="`${source.url}-${source.locator}`">
              <a :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }}</a>
              <span> · {{ source.version }}{{ source.locator ? ` · ${source.locator}` : "" }}</span>
            </li>
          </ul>
        </UiDisclosure>
      </template>
      <p class="scope-note">
        規則依 112 入學年度資料部分核對；候選課程限目前收錄的 115-1
        課綱，不代表正式畢業資格或其他學期開課。
      </p>
    </div>

    <p v-if="error" class="error-message" role="alert" data-slot="alert" data-variant="destructive">
      {{ error }}。輸入已保留，可重試或重新開始。
    </p>
    <p class="memory-note">
      資料留在本機服務，不送往模型。此流程暫存在記憶體中約 15
      分鐘；重整會清除頁面狀態，服務重啟會清除流程。
    </p>

    <UiDisclosure v-if="developerMode && response" class="workflow-trace" summary="執行紀錄（Dev）">
      <dl>
        <div>
          <dt>執行方式</dt>
          <dd>{{ response.orchestration.executor }}</dd>
        </div>
        <div>
          <dt>版本</dt>
          <dd>{{ response.orchestration.framework_version ?? "不適用" }}</dd>
        </div>
        <div>
          <dt>執行編號</dt>
          <dd>{{ response.orchestration.run_id }}</dd>
        </div>
        <div>
          <dt>停止原因</dt>
          <dd>{{ response.orchestration.stop_reason }}</dd>
        </div>
        <div>
          <dt>耗時</dt>
          <dd>{{ response.orchestration.elapsed_ms }} ms</dd>
        </div>
        <div>
          <dt>暫停／恢復</dt>
          <dd>
            {{ response.orchestration.pause_count }}／{{ response.orchestration.resume_count }}
          </dd>
        </div>
        <div>
          <dt>模型請求／重試</dt>
          <dd>{{ response.orchestration.model_requests }}／{{ response.orchestration.retries }}</dd>
        </div>
      </dl>
      <div class="table-wrap">
        <table>
          <caption>
            節點順序
          </caption>
          <thead>
            <tr>
              <th scope="col">節點</th>
              <th scope="col">狀態</th>
              <th scope="col">耗時</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(node, index) in response.orchestration.nodes" :key="index">
              <td>{{ node.name }}</td>
              <td>{{ node.status }}</td>
              <td>{{ node.elapsed_ms }} ms</td>
            </tr>
          </tbody>
        </table>
      </div>
    </UiDisclosure>
  </section>
</template>

<style scoped>
.planning-assistant {
  margin-bottom: 32px;
  padding: 24px;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
  corner-shape: superellipse(1.5);
  color: var(--ink);
}
.assistant-heading {
  display: flex;
  justify-content: space-between;
  align-items: start;
  gap: 16px;
}
h2 {
  margin: 0 0 6px;
  font-size: var(--text-2xl);
}
h3 {
  margin: 20px 0 8px;
  font-size: var(--text-md);
}
p {
  margin: 0;
  max-width: 72ch;
  line-height: var(--leading-body);
}
.assistant-heading p,
.hint,
.memory-note,
.scope-note {
  color: var(--muted);
  font-size: var(--text-sm);
}
.assistant-form {
  display: grid;
  justify-items: start;
  gap: 10px;
  max-width: 72ch;
  margin-top: 20px;
}
.assistant-form > label,
.field > label,
.course-choices legend {
  font-weight: 700;
}
.assistant-form :deep(.expandable-field) {
  width: 100%;
}
.assistant-form :deep(textarea),
.field > input,
.field [data-slot="select-trigger"] {
  width: 100%;
  min-height: 44px;
  box-sizing: border-box;
  padding: 10px 12px;
  font: inherit;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  caret-color: var(--accent);
}
.assistant-form :deep(textarea) {
  min-height: 96px;
  resize: none;
}
.assistant-form :deep(textarea)::placeholder,
.field > input::placeholder {
  color: var(--muted);
}
.field {
  width: min(100%, 32rem);
  display: grid;
  gap: 8px;
}
.field > input {
  max-width: 12rem;
}
.examples {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
button {
  min-height: 42px;
  font: inherit;
  cursor: pointer;
  border-radius: var(--radius-sm);
}
.examples button,
.executor-choice,
.course-choices {
  padding: 0;
  margin: 4px 0;
  border: 0;
}
.executor-choice label,
.course-choices label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  margin-right: 16px;
}
.course-choices label {
  display: flex;
}
.executor-choice :deep([data-slot="radio"]),
.course-choices :deep([data-slot="checkbox"]) {
  display: inline-grid;
  place-items: center;
  flex: 0 0 18px;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 1px solid var(--accent);
  background: var(--surface);
  color: var(--action-ink);
  font-size: var(--text-xs);
}
.executor-choice :deep([data-slot="radio"]) {
  border-radius: 50%;
}
.course-choices :deep([data-slot="checkbox"]) {
  border-radius: 4px;
}
.executor-choice :deep([data-slot="radio"][data-checked]),
.course-choices :deep([data-slot="checkbox"][data-checked]) {
  background: var(--accent);
}
.executor-choice :deep([data-slot="radio-indicator"]) {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}
.assistant-select-content {
  max-height: 240px;
  overflow: auto;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-float);
}
.assistant-select-content [data-slot="select-item"] {
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.assistant-select-content [data-highlighted] {
  background: var(--accent-soft);
}
.field [data-slot="select-trigger"] {
  display: flex;
  justify-content: space-between;
  align-items: center;
  text-align: left;
}
.field [data-slot="select-label"] {
  font-weight: 700;
}
.assistant-result {
  margin-top: 20px;
}
.status-message {
  font-weight: 700;
}
.followup {
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}
.summary-list,
.warnings ul,
.sources ul {
  margin: 12px 0 0;
  padding-left: 24px;
  line-height: var(--leading-body);
}
.table-wrap {
  max-width: 100%;
  margin-top: 20px;
  overflow-x: auto;
}
table {
  width: 100%;
  min-width: 600px;
  border-collapse: collapse;
  font-size: var(--text-sm);
}
caption {
  text-align: left;
  margin-bottom: 8px;
  color: var(--muted);
}
th,
td {
  padding: 10px 12px;
  text-align: left;
  vertical-align: top;
  border-bottom: 1px solid var(--rule);
}
td small {
  display: block;
  color: var(--muted);
}
.number,
.credit-total,
.workflow-trace dd {
  font-variant-numeric: tabular-nums;
}
.credit-total {
  margin-top: 16px;
  font-weight: 700;
}
.scope-note {
  margin-top: 20px;
}
.memory-note {
  margin-top: 16px;
}
.error-message {
  margin-top: 16px;
  color: var(--query-error);
}
.workflow-trace {
  margin-top: 24px;
  padding-top: 16px;
  border-top: 1px solid var(--rule);
  font-size: var(--text-sm);
}
.workflow-trace :deep(.ui-disclosure-trigger) {
  min-height: 44px;
  padding: 10px 0;
  cursor: pointer;
}
.workflow-trace dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 10px 20px;
}
.workflow-trace dl > div {
  min-width: 0;
}
.workflow-trace dt {
  color: var(--muted);
}
.workflow-trace dd {
  margin: 2px 0 0;
  overflow-wrap: anywhere;
}
a {
  color: var(--accent);
  text-underline-offset: 3px;
}
:is(button, a, input, select):focus-visible,
:deep(textarea:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
@media (max-width: 640px) {
  .planning-assistant {
    padding: 20px;
  }
  .assistant-heading {
    flex-wrap: wrap;
  }
}

.planning-assistant .status-message {
  line-height: var(--leading-body);
}
.planning-assistant .scope-note,
.planning-assistant .memory-note {
  line-height: var(--leading-body);
}
</style>
