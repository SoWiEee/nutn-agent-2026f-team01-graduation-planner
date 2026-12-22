<script setup lang="ts">
import { formatDay } from "../formatDate";
import { downloadNotes } from "../download";
import { taskUpdate } from "../stores/taskUpdates";
import { Button } from "@ui-sdk/vue/button";
import { Checkbox, CheckboxGroup, CheckboxIndicator } from "@ui-sdk/vue/checkbox";
import { Input } from "@ui-sdk/vue/input";
import { Radio, RadioGroup, RadioIndicator } from "@ui-sdk/vue/radio";
import {
  SegmentedControl,
  SegmentedControlIndicator,
  SegmentedControlItem,
} from "@ui-sdk/vue/segmented-control";
import { Textarea } from "@ui-sdk/vue/textarea";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  createStudyTask,
  deleteStudyTask,
  getMeta,
  listStudyTasks,
  transitionStudyTask,
} from "../api";
import type { Course, StudyTask } from "../types";
import UiDisclosure from "./UiDisclosure.vue";

const props = defineProps<{ handoff?: string | null; suggestion?: string; courses?: Course[] }>();
const emit = defineEmits<{ handoffConsumed: []; resume: [prompt: string] }>();

const router = useRouter();
const route = useRoute();
const tasks = ref<StudyTask[]>([]);
const active = ref<StudyTask | null>(null);
const standaloneCourses = ref<Course[]>([]);
const courses = computed(() => props.courses ?? standaloneCourses.value);
const loading = ref(false);
const error = ref("");
const title = ref("");
// The title field is a ui-sdk Input; focus it through its id when a draft opens.
const titleInput = {
  focus: () => document.getElementById("study-task-title")?.focus(),
};
const kindOptions = [
  { value: "directed", label: "已有方向" },
  { value: "exploratory", label: "仍在探索" },
] as const;
function chooseKind(value: unknown) {
  if (value === "directed" || value === "exploratory") kind.value = value;
}
function choosePriority(value: unknown) {
  if (value === "required_first" || value === "selected_first") priority.value = value;
}
const goal = ref("");
const kind = ref<StudyTask["kind"]>("directed");
const priority = ref<StudyTask["proposed_priority"]>("required_first");
const selected = ref<string[]>([]);
const courseQuery = ref("");
const actionText = ref("");
const suggestedAction = ref("");
const reviewText = ref("");
const creating = ref(false);
const notice = ref("");
watch(
  () => props.handoff,
  (value) => {
    if (value?.trim()) {
      goal.value = value.slice(0, 500);
      suggestedAction.value =
        props.suggestion || `先試做「${value.slice(0, 100)}」的一小部分，記下成果和想再試的地方。`;
      title.value = value.trim().slice(0, 24);
      kind.value = "exploratory";
      selected.value = [];
      priority.value = "required_first";
      creating.value = true;
      emit("handoffConsumed");
    }
  },
  { immediate: true },
);
watch(
  () => route.query.task_id,
  (id) => {
    if (typeof id === "string")
      active.value = tasks.value.find((task) => task.id === id) ?? active.value;
  },
);
const filteredCourses = computed(() =>
  courses.value.filter((course) =>
    `${course.title} ${course.title_en}`
      .toLowerCase()
      .includes(courseQuery.value.toLowerCase().trim()),
  ),
);
const courseNames = computed(
  () =>
    active.value?.selected_course_ids.map(
      (id) => courses.value.find((course) => course.course_id === id)?.title ?? id,
    ) ?? [],
);

async function reload() {
  const result = await listStudyTasks();
  tasks.value = result.tasks.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  if (active.value) active.value = tasks.value.find((task) => task.id === active.value?.id) ?? null;
}
onMounted(async () => {
  try {
    await Promise.all([
      reload(),
      props.courses
        ? undefined
        : getMeta().then((meta) => {
            standaloneCourses.value = meta.courses;
          }),
    ]);
    active.value =
      tasks.value.find((task) => task.id === route.query.task_id) ?? tasks.value[0] ?? null;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "學習任務暫時無法讀取。";
  }
});
function resumeLearning(task: StudyTask) {
  const action = task.actions.at(-1);
  const prompt = [
    "我的目標是" + task.goal.slice(0, 160),
    action && "最近的行動：" + action.slice(0, 110),
    task.review && "回顧：" + task.review.slice(0, 140),
    task.review ? "請依這次感受幫我調整學習方向。" : "我下一步可以試什麼？",
  ]
    .filter(Boolean)
    .join("。");
  emit("resume", prompt);
}
const searchNotes = ref("");
const visibleTasks = computed(() =>
  tasks.value.filter((t) =>
    [t.title, t.goal, ...t.actions, t.review ?? ""]
      .join(" ")
      .toLowerCase()
      .includes(searchNotes.value.trim().toLowerCase()),
  ),
);
function selectTask(task: StudyTask) {
  active.value = task;
  notice.value = "";
  actionText.value = "";
  reviewText.value = "";
}
watch(taskUpdate, (change) => {
  if (!change?.task || change.source !== "chat") return;
  const updated = change.task;
  tasks.value = [updated, ...tasks.value.filter((t) => t.id !== updated.id)];
  if (active.value?.id === updated.id) active.value = updated;
  else if (!creating.value && !actionText.value && !reviewText.value) selectTask(updated);
});
async function create() {
  if (loading.value || !title.value.trim() || !goal.value.trim()) return;
  loading.value = true;
  error.value = "";
  try {
    active.value = await createStudyTask({
      kind: kind.value,
      title: title.value.trim(),
      goal: goal.value.trim(),
      selected_course_ids: kind.value === "directed" ? selected.value : [],
      proposed_priority: kind.value === "directed" ? priority.value : "required_first",
    });
    title.value = "";
    goal.value = "";
    selected.value = [];
    actionText.value = kind.value === "exploratory" ? suggestedAction.value : "";
    suggestedAction.value = "";
    reviewText.value = "";
    courseQuery.value = "";
    priority.value = "required_first";
    creating.value = false;
    notice.value = "任務已建立，可以直接保存下一步行動。";
    taskUpdate.value = { source: "board", id: active.value.id, task: active.value };
    searchNotes.value = "";
    await reload();
    if (route.query.task_id) {
      await router.replace({
        path: "/overview",
        query: { task_id: active.value!.id },
        hash: "#study-task-heading",
      });
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "任務未建立。";
  } finally {
    loading.value = false;
  }
}
async function transition(operation: "confirm" | "add_action" | "review") {
  if (!active.value || loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    active.value = await transitionStudyTask(active.value.id, {
      expected_revision: active.value.revision,
      operation,
      ...(operation === "confirm"
        ? {}
        : { text: operation === "review" ? reviewText.value : actionText.value }),
    } as Parameters<typeof transitionStudyTask>[1]);
    if (operation === "add_action") actionText.value = "";
    if (operation === "review") reviewText.value = "";
    notice.value =
      operation === "add_action"
        ? "行動已保存。"
        : operation === "review"
          ? "回顧已保存。"
          : "排課優先順序已確認。";
    taskUpdate.value = { source: "board", id: active.value.id, task: active.value };
    searchNotes.value = "";
    await reload();
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "更新未完成；請重新載入任務。";
  } finally {
    loading.value = false;
  }
}
async function removeTask() {
  const task = active.value;
  if (!task || loading.value || !window.confirm(`要永久刪除「${task.title}」及其行動與回顧嗎？`))
    return;
  loading.value = true;
  error.value = "";
  try {
    await deleteStudyTask(task.id, task.revision);
    tasks.value = tasks.value.filter((item) => item.id !== task.id);
    taskUpdate.value = { source: "board", id: task.id, task: null };
    active.value = null;
    actionText.value = "";
    reviewText.value = "";
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "任務未刪除。";
  } finally {
    loading.value = false;
  }
}

function openPlan() {
  if (active.value?.confirmed_priority) {
    void router.push({ path: "/plan", query: { task_id: active.value.id } });
  }
}
</script>

<template>
  <section class="study-task-board" aria-label="持續學習任務">
    <header>
      <h2 id="study-task-heading">我的學習任務</h2>
      <Button
        v-if="!creating"
        type="button"
        data-variant="secondary"
        @click="
          creating = true;
          nextTick(() => titleInput?.focus());
          notice = '';
        "
      >
        建立新任務
      </Button>
    </header>
    <p v-if="error" role="alert" data-slot="alert" data-variant="destructive">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <div class="study-task-layout">
      <form v-if="creating" class="study-task-editor" @submit.prevent="create">
        <h3>建立任務</h3>
        <div class="study-task-kind">
          <span id="study-task-kind-label">任務方式</span>
          <SegmentedControl
            aria-labelledby="study-task-kind-label"
            :value="kind"
            @value-change="chooseKind"
          >
            <SegmentedControlIndicator />
            <SegmentedControlItem
              v-for="option in kindOptions"
              :key="option.value"
              :value="option.value"
              >{{ option.label }}</SegmentedControlItem
            >
          </SegmentedControl>
        </div>
        <label
          >任務名稱<Input
            id="study-task-title"
            v-model="title"
            maxlength="100"
            required
            placeholder="例如：比較圖學課程與學期安排"
        /></label>
        <label
          >目前想釐清或完成什麼
          <Textarea
            v-model="goal"
            maxlength="500"
            required
            rows="2"
            placeholder="用自己的話記下方向、困惑或目標"
          />
        </label>
        <UiDisclosure v-if="kind === 'directed'" summary="選課與排課設定（選填）">
          <RadioGroup
            class="study-task-priority"
            aria-label="排課優先順序（建立後確認）"
            :value="priority"
            name="study-task-priority"
            @value-change="choosePriority"
          >
            <span aria-hidden="true">排課優先順序（建立後確認）</span>
            <label
              ><Radio value="required_first"><RadioIndicator /></Radio>先排畢業要求候選</label
            >
            <label
              ><Radio value="selected_first"><RadioIndicator /></Radio>先排我挑選的公開課程</label
            >
          </RadioGroup>
          <UiDisclosure>
            <template #summary>挑選公開課程（可留空，{{ selected.length }} 門）</template>
            <label>搜尋課程<Input v-model="courseQuery" type="search" placeholder="課名" /></label>
            <CheckboxGroup
              v-model:value="selected"
              class="study-task-courses"
              aria-label="挑選公開課程"
            >
              <label v-for="course in filteredCourses" :key="course.course_id">
                <Checkbox :value="course.course_id"><CheckboxIndicator /></Checkbox>
                {{ course.title }} · {{ course.credits }} 學分
              </label>
              <p v-if="!filteredCourses.length">沒有符合的課程；清除搜尋即可看完整清單。</p>
            </CheckboxGroup>
          </UiDisclosure>
        </UiDisclosure>
        <div class="study-task-editor-actions">
          <Button
            type="submit"
            data-variant="primary"
            :disabled="loading || !title.trim() || !goal.trim()"
          >
            建立任務
          </Button>
          <Button
            data-variant="secondary"
            type="button"
            @click="
              creating = false;
              suggestedAction = '';
            "
          >
            取消
          </Button>
        </div>
      </form>
      <div v-if="tasks.length || !creating" class="study-task-resume">
        <p v-if="!tasks.length" data-slot="empty">
          <span data-slot="empty-title">尚未建立任務</span>
          <span data-slot="empty-description">記下一個想試試看的目標，之後可以回來接續。</span>
        </p>
        <label v-if="tasks.length > 1" class="journal-search"
          >搜尋任務<Input v-model="searchNotes" type="search" placeholder="目標、行動或回顧"
        /></label>
        <p v-if="tasks.length && !visibleTasks.length" role="status" data-slot="empty">
          沒有符合的任務
        </p>
        <ul v-if="visibleTasks.length" class="journal-history">
          <li v-for="task in visibleTasks" :key="task.id">
            <Button
              data-variant="secondary"
              type="button"
              :aria-current="active?.id === task.id ? 'true' : undefined"
              :disabled="loading"
              @click="selectTask(task)"
            >
              <span class="entry-summary"
                ><strong :title="task.title">{{ task.title }}</strong>
                <time :datetime="task.updated_at">{{ formatDay(task.updated_at) }}</time>
                <span>{{
                  task.review
                    ? "已回顧"
                    : task.actions.length
                      ? "已保存行動"
                      : task.confirmed_priority
                        ? "順序已確認"
                        : task.kind === "exploratory"
                          ? "探索中"
                          : "順序待確認"
                }}</span></span
              >
            </Button>
          </li>
        </ul>
      </div>
    </div>
    <section v-if="active" class="study-task-active" aria-label="目前任務">
      <header class="study-task-active-header">
        <h3>{{ active.title }}</h3>
        <Button
          type="button"
          data-variant="secondary"
          data-tone="danger"
          :disabled="loading"
          @click="removeTask"
        >
          刪除任務
        </Button>
      </header>
      <p v-if="active.goal !== active.title">{{ active.goal }}</p>
      <Button type="button" data-variant="secondary" @click="resumeLearning(active)"
        >和顧問接著聊</Button
      >
      <ol class="journal-steps" aria-label="學習歷程">
        <li>目標已記錄</li>
        <li :class="{ pending: !active.actions.length }">
          {{ active.actions.length ? active.actions.length + " 項行動" : "安排下一步" }}
        </li>
        <li :class="{ pending: !active.review }">{{ active.review ? "已回顧" : "待回顧" }}</li>
      </ol>
      <p>
        任務方式：{{ active.kind === "directed" ? "已有方向" : "仍在探索" }} · 保存版本
        {{ active.revision }}
      </p>
      <p v-if="active.kind === 'directed' || courseNames.length">
        挑選的公開課程：{{ courseNames.length ? courseNames.join("、") : "尚未挑選" }}
      </p>
      <form
        v-if="!active.review && active.actions.length < 5"
        @submit.prevent="transition('add_action')"
      >
        <label
          >保存下一步學習行動<Input
            v-model="actionText"
            maxlength="300"
            required
            placeholder="例如：核對圖學課綱的期末專題"
        /></label>
        <Button data-variant="primary" type="submit" :disabled="loading || !actionText.trim()"
          >保存行動</Button
        >
      </form>
      <ol v-if="active.actions.length">
        <li v-for="(action, index) in active.actions" :key="index">{{ action }}</li>
      </ol>
      <form v-if="active.actions.length && !active.review" @submit.prevent="transition('review')">
        <label
          >回顧結果<Textarea
            v-model="reviewText"
            maxlength="500"
            required
            rows="2"
            placeholder="這次行動後，你確認了什麼？下一步要調整嗎？"
          />
        </label>
        <Button data-variant="primary" type="submit" :disabled="loading || !reviewText.trim()"
          >保存回顧</Button
        >
      </form>
      <blockquote v-if="active.review" class="journal-reflection">
        回顧：{{ active.review }}
      </blockquote>
      <Button
        v-if="active.actions.length || active.review"
        type="button"
        data-variant="quiet"
        @click="
          downloadNotes('探索筆記', [
            active.title,
            active.goal,
            ...active.actions.map((a) => '行動：' + a),
            active.review ? '回顧：' + active.review : '',
          ])
        "
        >下載探索筆記</Button
      >
      <Button
        v-if="active.review && !creating"
        type="button"
        data-variant="secondary"
        @click="
          title = '';
          goal = active.review;
          priority = 'required_first';
          kind = 'exploratory';
          selected = [];
          suggestedAction = '';
          creating = true;
          nextTick(() => titleInput?.focus());
          notice = '已將回顧帶入新草稿，確認建立後才保存。';
        "
        >從回顧開始下一次探索</Button
      >
      <UiDisclosure
        v-if="active.kind === 'exploratory' && !active.confirmed_priority"
        summary="準備開始排課"
      >
        <p>
          排課優先：{{
            active.proposed_priority === "selected_first" ? "先排挑選課程" : "先排畢業要求"
          }}
        </p>
        <Button
          type="button"
          data-variant="secondary"
          :disabled="loading"
          @click="transition('confirm')"
        >
          確認這個優先順序
        </Button>
      </UiDisclosure>
      <div v-if="active.kind === 'directed' && !active.confirmed_priority">
        <h4>建立候選計畫前確認排課優先順序</h4>
        <p>
          排課優先：{{
            active.proposed_priority === "selected_first" ? "先排挑選課程" : "先排畢業要求"
          }}
        </p>
        <Button
          type="button"
          data-variant="secondary"
          :disabled="loading"
          @click="transition('confirm')"
        >
          確認這個優先順序
        </Button>
      </div>
      <template v-else-if="active.confirmed_priority">
        <p>排課優先順序已確認。</p>
        <Button type="button" data-variant="secondary" @click="openPlan">
          帶到修課計畫建立候選
        </Button>
        <p>排課仍受歷年開課與學分限制。無法安排時會列出原因；請另行保存計畫。</p>
      </template>
    </section>
  </section>
</template>

<style scoped>
.study-task-board {
  margin-top: 28px;
  padding-top: 20px;
  border-top: 1px solid var(--rule);
  container-type: inline-size;
}
.study-task-board > header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.study-task-board > header h2 {
  margin: 0;
  font-size: var(--text-xl);
}
.study-task-board > header button {
  flex-shrink: 0;
}
.study-task-layout > :only-child {
  grid-column: 1/-1;
}
.study-task-resume > p {
  margin: 0;
  color: var(--muted);
}
.journal-history {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 228px), 1fr));
  gap: 8px;
}
.study-task-resume .journal-history li {
  margin: 0;
}
@container (max-width:600px) {
  .study-task-board .study-task-layout {
    grid-template-columns: minmax(0, 1fr);
  }
}
.study-task-board header p,
.study-task-active p {
  color: var(--muted);
}
.study-task-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(14rem, 1fr);
  gap: 1.5rem;
}
.study-task-editor,
.study-task-resume,
.study-task-active {
  display: grid;
  align-content: start;
  gap: 0.75rem;
}
:is(.study-task-editor, .study-task-active)
  label:not(:has([data-slot="checkbox"], [data-slot="radio"])) {
  display: grid;
  gap: 0.3rem;
}
.study-task-editor-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 4px;
}
.study-task-editor-actions > * {
  margin: 0;
  justify-self: auto;
}
.study-task-kind {
  display: grid;
  justify-items: start;
  gap: 0.3rem;
  font-size: var(--text-sm);
  font-weight: 500;
}
.study-task-priority {
  display: grid;
  gap: 0.5rem;
  padding-block: 4px;
}
.study-task-priority > span {
  color: var(--muted);
  font-size: var(--text-sm);
}
.study-task-courses {
  display: grid;
  gap: 0.5rem;
  max-height: 12rem;
  overflow: auto;
}
.study-task-resume ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
.study-task-resume li + li {
  margin-top: 0.4rem;
}
.study-task-board .journal-history button {
  width: 100%;
  height: 100%;
  align-items: start;
  white-space: normal;
  text-align: start;
  min-width: 0;
}
.study-task-board .journal-history [data-variant]:not(#v) {
  align-items: start;
}
.entry-summary {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: center;
  width: 100%;
  gap: 4px 8px;
  white-space: nowrap;
}
.entry-summary strong {
  display: -webkit-box;
  grid-column: 1/-1;
  overflow: hidden;
  overflow-wrap: anywhere;
  white-space: normal;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.entry-summary span {
  font-size: var(--text-xs);
  color: var(--muted);
}
.journal-history li:has([aria-current="true"]) {
  background: var(--accent-soft);
  border-radius: var(--radius-sm);
}
.study-task-active {
  border-top: 1px solid var(--rule);
  margin-top: 1rem;
  padding-top: 1rem;
}
.study-task-active-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.study-task-active-header button {
  flex-shrink: 0;
}
.study-task-board h3 {
  margin: 0;
  font-size: var(--text-lg);
}
.study-task-active form {
  display: grid;
  gap: 0.5rem;
}
/* Only the action buttons; switches, radios and disclosure triggers size themselves. */
/* :where keeps this below the task cards' own width: 100%. */
:where(.study-task-board) button[data-slot="button"] {
  width: fit-content;
}
.study-task-board button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
@media (max-width: 720px) {
  .study-task-layout {
    grid-template-columns: 1fr;
  }
}
.journal-search {
  display: grid;
  gap: 6px;
  margin-block: 12px;
}

.journal-history time {
  color: var(--muted);
  font-size: var(--text-xs);
}
.journal-steps {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  list-style: none;
  padding: 0;
  color: var(--accent);
  font-size: var(--text-sm);
}
.journal-steps li::before {
  content: "";
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 6px;
  border: 1px solid currentColor;
  background: currentColor;
}
.journal-steps .pending {
  color: var(--muted);
}
.journal-steps .pending::before {
  background: transparent;
}
.journal-reflection {
  margin: 16px 0;
  padding: 12px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
