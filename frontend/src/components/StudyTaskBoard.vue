<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import {
  createStudyTask,
  deleteStudyTask,
  getMeta,
  listStudyTasks,
  transitionStudyTask,
} from "../api";
import type { Course, StudyTask } from "../types";

const router = useRouter();
const tasks = ref<StudyTask[]>([]);
const active = ref<StudyTask | null>(null);
const courses = ref<Course[]>([]);
const loading = ref(false);
const error = ref("");
const title = ref("");
const goal = ref("");
const kind = ref<StudyTask["kind"]>("directed");
const priority = ref<StudyTask["proposed_priority"]>("required_first");
const selected = ref<string[]>([]);
const courseQuery = ref("");
const actionText = ref("");
const reviewText = ref("");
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
    const [meta] = await Promise.all([getMeta(), reload()]);
    courses.value = meta.courses;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "學習任務暫時無法讀取。";
  }
});
function toggleCourse(id: string) {
  selected.value = selected.value.includes(id)
    ? selected.value.filter((value) => value !== id)
    : [...selected.value, id];
}
async function create() {
  if (loading.value || !title.value.trim() || !goal.value.trim()) return;
  loading.value = true;
  error.value = "";
  try {
    active.value = await createStudyTask({
      kind: kind.value,
      title: title.value.trim(),
      goal: goal.value.trim(),
      selected_course_ids: selected.value,
      proposed_priority: priority.value,
    });
    title.value = "";
    goal.value = "";
    selected.value = [];
    await reload();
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
  <section class="study-task-board" aria-labelledby="study-task-heading">
    <header>
      <h2 id="study-task-heading">持續學習任務</h2>
      <p>留下方向與下一步；優先順序由你確認後，才會帶入候選計畫。本機保存，不會自動選課。</p>
    </header>
    <p v-if="error" role="alert">{{ error }}</p>
    <div class="study-task-layout">
      <form class="study-task-editor" @submit.prevent="create">
        <h3>建立任務</h3>
        <label
          >任務方式
          <select v-model="kind">
            <option value="directed">已有方向</option>
            <option value="exploratory">仍在探索</option>
          </select>
        </label>
        <label
          >任務名稱<input
            v-model="title"
            maxlength="100"
            required
            placeholder="例如：比較圖學課程與學期安排"
        /></label>
        <label
          >目前想釐清或完成什麼
          <textarea
            v-model="goal"
            maxlength="500"
            required
            rows="2"
            placeholder="用自己的話記下方向、困惑或目標"
          ></textarea>
        </label>
        <fieldset>
          <legend>提議的排課優先順序（建立後還要確認）</legend>
          <label
            ><input v-model="priority" type="radio" value="required_first" />先排畢業要求候選</label
          >
          <label
            ><input
              v-model="priority"
              type="radio"
              value="selected_first"
            />先排我挑選的公開課程</label
          >
        </fieldset>
        <details>
          <summary>挑選公開課程（可留空，{{ selected.length }} 門）</summary>
          <label>搜尋課程<input v-model="courseQuery" type="search" placeholder="課名" /></label>
          <div class="study-task-courses">
            <label v-for="course in filteredCourses" :key="course.course_id">
              <input
                type="checkbox"
                :checked="selected.includes(course.course_id)"
                @change="toggleCourse(course.course_id)"
              />
              {{ course.title }} · {{ course.credits }} 學分
            </label>
            <p v-if="!filteredCourses.length">沒有符合的課程；清除搜尋即可看完整清單。</p>
          </div>
        </details>
        <button
          type="submit"
          class="primary-button"
          :disabled="loading || !title.trim() || !goal.trim()"
        >
          建立並等待確認
        </button>
      </form>
      <div class="study-task-resume">
        <h3>接續任務</h3>
        <p v-if="!tasks.length">尚未建立任務。</p>
        <ul v-else>
          <li v-for="task in tasks" :key="task.id">
            <button
              type="button"
              :aria-current="active?.id === task.id ? 'true' : undefined"
              :disabled="loading"
              @click="active = task"
            >
              <strong>{{ task.title }}</strong>
              <span>{{
                task.review
                  ? "已回顧"
                  : task.actions.length
                    ? "已保存行動"
                    : task.confirmed_priority
                      ? "優先順序已確認"
                      : "待確認優先順序"
              }}</span>
            </button>
          </li>
        </ul>
      </div>
    </div>
    <section v-if="active" class="study-task-active" aria-label="目前任務">
      <h3>{{ active.title }}</h3>
      <button type="button" class="secondary-button" :disabled="loading" @click="removeTask">
        刪除任務
      </button>
      <p>{{ active.goal }}</p>
      <p>
        任務方式：{{ active.kind === "directed" ? "已有方向" : "仍在探索" }} · 保存版本
        {{ active.revision }}
      </p>
      <p>挑選的公開課程：{{ courseNames.length ? courseNames.join("、") : "尚未挑選" }}</p>
      <p>
        排課優先：{{
          active.proposed_priority === "selected_first" ? "先排挑選課程" : "先排畢業要求"
        }}{{ active.confirmed_priority ? "（已確認）" : "（待確認）" }}
      </p>
      <button
        v-if="!active.confirmed_priority"
        type="button"
        class="primary-button"
        :disabled="loading"
        @click="transition('confirm')"
      >
        確認這個優先順序
      </button>
      <template v-else>
        <button type="button" class="secondary-button" @click="openPlan">
          帶到修課計畫建立候選
        </button>
        <p>即使排在前面，仍須符合歷年開課與學分限制；無法安排時會列出原因。計畫需另外人工保存。</p>
        <form
          v-if="!active.review && active.actions.length < 5"
          @submit.prevent="transition('add_action')"
        >
          <label
            >保存下一步學習行動<input
              v-model="actionText"
              maxlength="300"
              required
              placeholder="例如：核對圖學課綱的期末專題"
          /></label>
          <button type="submit" :disabled="loading || !actionText.trim()">保存行動</button>
        </form>
        <ol>
          <li v-for="(action, index) in active.actions" :key="index">{{ action }}</li>
        </ol>
        <form v-if="active.actions.length && !active.review" @submit.prevent="transition('review')">
          <label
            >回顧結果<textarea
              v-model="reviewText"
              maxlength="500"
              required
              rows="2"
              placeholder="這次行動後，你確認了什麼？下一步要調整嗎？"
            ></textarea>
          </label>
          <button type="submit" :disabled="loading || !reviewText.trim()">保存回顧</button>
        </form>
        <p v-if="active.review">回顧：{{ active.review }}</p>
      </template>
    </section>
  </section>
</template>

<style scoped>
.study-task-board {
  margin-top: 1.5rem;
  padding: 1.25rem;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--paper);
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
.study-task-editor label,
.study-task-active label {
  display: grid;
  gap: 0.3rem;
}
.study-task-editor input:not([type="checkbox"]):not([type="radio"]),
.study-task-editor textarea,
.study-task-editor select,
.study-task-active input,
.study-task-active textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 0.55rem 0.8rem;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--paper);
  color: var(--ink);
  font: inherit;
}
.study-task-editor fieldset {
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
}
.study-task-editor fieldset label,
.study-task-courses label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
.study-task-courses {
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
.study-task-resume button {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  min-width: 0;
  text-align: left;
}
.study-task-resume button strong {
  min-width: 0;
  overflow-wrap: anywhere;
}
.study-task-active {
  border-top: 1px solid var(--rule);
  margin-top: 1rem;
  padding-top: 1rem;
}
.study-task-active form {
  display: grid;
  gap: 0.5rem;
}
.study-task-board button {
  width: fit-content;
  padding: 0.55rem 1.1rem;
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.study-task-board button:focus-visible,
.study-task-board input:focus-visible,
.study-task-board textarea:focus-visible,
.study-task-board select:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
@media (max-width: 720px) {
  .study-task-layout {
    grid-template-columns: 1fr;
  }
}
</style>
