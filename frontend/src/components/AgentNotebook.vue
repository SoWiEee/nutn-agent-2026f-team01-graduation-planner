<script setup lang="ts">
import { taskUpdate } from "../stores/taskUpdates";
import { computed, ref, watch } from "vue";
import { Button } from "@ui-sdk/vue/button";
import {
  createStudyTask,
  getStudyTask,
  listStudyTasks,
  request,
  transitionStudyTask,
} from "../api";
import type { StudyTask } from "../types";

const props = defineProps<{ geminiEnabled: boolean }>();
const tasks = ref<StudyTask[]>([]);
const selected = ref<StudyTask | null>(null);
const opened = ref(false);
const busy = ref(false);
const error = ref("");
const notice = ref("");
const answer = ref("");
const discussion = ref("");
const proposal = ref<{
  text: string;
  operation: "create" | "add_action" | "review";
  task: StudyTask | null;
} | null>(null);
const priority = computed(() =>
  selected.value?.confirmed_priority === "selected_first"
    ? "興趣課程優先"
    : selected.value?.confirmed_priority === "required_first"
      ? "必修優先"
      : "尚未確認",
);

watch(taskUpdate, (change) => {
  if (!change || change.source !== "board") return;
  tasks.value = tasks.value.filter((t) => t.id !== change.id);
  if (change.task) tasks.value.unshift(change.task);
  if (selected.value?.id === change.id) {
    selected.value = change.task;
    proposal.value = null;
    discussion.value = "";
    answer.value = "";
    notice.value = change.task ? "已同步最新筆記。" : "這則筆記已刪除。";
  }
});
async function reload() {
  tasks.value = (await listStudyTasks()).tasks;
}
// Fill the "接續探索" picker whenever a chat command opens the panel.
watch(opened, async (isOpen) => {
  if (!isOpen) return;
  try {
    await reload();
  } catch {
    error.value = "探索清單暫時無法讀取，請稍後再試。";
  }
});

async function select(id: string) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  proposal.value = null;
  discussion.value = "";
  answer.value = "";
  try {
    selected.value = id ? await getStudyTask(id) : null;
    opened.value = true;
  } catch {
    selected.value = null;
    error.value = "這項探索暫時無法讀取，請重新選擇。";
  } finally {
    busy.value = false;
  }
}

async function resume(text: string) {
  selected.value = null;
  busy.value = true;
  try {
    await reload();
    const matches = tasks.value.filter((task) => text.includes(task.title));
    busy.value = false;
    if (matches.length === 1) await select(matches[0]!.id);
    else notice.value = "請選擇要接續的探索。";
  } catch {
    error.value = "探索清單暫時無法讀取，請稍後再試。";
  } finally {
    busy.value = false;
  }
}

function handle(text: string): boolean {
  const note = text.match(
    /^(?:請|幫我|請幫我)?(?:記下|記住|記錄(?!回顧)|保存筆記|儲存筆記|探索筆記)[：:，、\s]*(.+)$/s,
  );
  const action = text.match(
    /^(?:請|幫我|請幫我)?(?:加入行動|保存行動|下一步行動)[：:，、\s]*(.+)$/s,
  );
  const review = text.match(/^(?:請|幫我|請幫我)?(?:保存回顧|記錄回顧|我的回顧)[：:，、\s]*(.+)$/s);
  const resumeRequest = /(?:接續|繼續|回到).*(?:探索|任務|上次)|(?:上次|之前).*(?:探索|任務)/.test(
    text,
  );
  const followup = selected.value && /^(?:接著|繼續|下一步|依照|根據|幫我想)/.test(text);
  if (!note && !action && !review && !resumeRequest && !followup) return false;
  opened.value = true;
  if (busy.value) {
    notice.value = "正在處理，請等這次完成後再送出。";
    return true;
  }
  error.value = "";
  notice.value = "";
  discussion.value = "";
  answer.value = "";
  proposal.value = null;
  if (note || action || review) {
    const content = (note?.[1] ?? action?.[1] ?? review?.[1] ?? "").trim();
    if (content.length > (action ? 300 : 500)) {
      error.value = "內容太長，請分成較短的筆記或行動。";
      return true;
    }
    if ((action || review) && !selected.value) {
      notice.value = "請先選擇要加入行動或回顧的探索，再送出一次。";
      return true;
    }
    proposal.value = {
      text: content,
      operation: note ? "create" : action ? "add_action" : "review",
      task: note ? null : selected.value,
    };
  } else if (resumeRequest) {
    void resume(text);
  } else {
    discussion.value = text;
  }
  return true;
}

async function approve() {
  if (busy.value || !proposal.value) return;
  const draft = proposal.value;
  busy.value = true;
  error.value = "";
  try {
    if (draft.operation === "create") {
      await reload();
      const existing = tasks.value.find(
        (task) => task.kind === "exploratory" && task.goal === draft.text,
      );
      if (existing) {
        selected.value = existing;
        proposal.value = null;
        notice.value = "這則探索筆記已保存，已為你接續。";
        return;
      }
    } else if (draft.operation === "add_action" && draft.task?.actions.includes(draft.text)) {
      proposal.value = null;
      notice.value = "這項行動已保存。";
      return;
    }
    selected.value =
      draft.operation === "create"
        ? await createStudyTask({
            kind: "exploratory",
            title: draft.text.slice(0, 60),
            goal: draft.text,
            selected_course_ids: [],
            proposed_priority: "required_first",
          })
        : await transitionStudyTask(draft.task!.id, {
            expected_revision: draft.task!.revision,
            operation: draft.operation,
            text: draft.text,
          });
    proposal.value = null;
    taskUpdate.value = { source: "chat", task: selected.value, id: selected.value.id };
    notice.value = "已保存到這台電腦，下次可從探索清單接續。";
    await reload();
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "保存未完成，請重新讀取探索後再試。";
  } finally {
    busy.value = false;
  }
}
function reject() {
  proposal.value = null;
  discussion.value = "";
  notice.value = "已拒絕，保存的內容沒有變更。";
}
function leave() {
  if (busy.value) return;
  selected.value = null;
  proposal.value = null;
  discussion.value = "";
  answer.value = "";
  notice.value = "";
  opened.value = false;
}
async function discuss() {
  if (busy.value || !selected.value || !discussion.value || !props.geminiEnabled) return;
  busy.value = true;
  error.value = "";
  try {
    const result = await request<{ answer: string }>("/api/agent/task-discuss", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: discussion.value,
        task_id: selected.value.id,
        expected_revision: selected.value.revision,
        consent: true,
      }),
    });
    answer.value = result.answer;
    discussion.value = "";
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "暫時無法接續討論，請稍後再試。";
  } finally {
    busy.value = false;
  }
}
defineExpose({
  handle,
  busy,
  proposal,
  close: () => {
    opened.value = false;
    selected.value = null;
    notice.value = "";
    error.value = "";
  },
});
</script>

<template>
  <!-- Opens only when a chat command (記下、加入行動、接續……) needs it; saved notes live on the 探索筆記 page. -->
  <section v-if="opened" class="agent-notebook" aria-label="探索筆記與接續">
    <div class="notebook-body" :aria-busy="busy">
      <label
        >接續探索
        <select
          :value="selected?.id ?? ''"
          :disabled="busy"
          @change="select(($event.target as HTMLSelectElement).value)"
        >
          <option value="">選擇已保存的探索</option>
          <option v-for="task in tasks" :key="task.id" :value="task.id">{{ task.title }}</option>
        </select>
      </label>
      <div v-if="selected" class="notebook-context">
        <h3>{{ selected.title }}</h3>
        <dl>
          <dt>目標</dt>
          <dd>{{ selected.goal }}</dd>
          <dt>已確認優先條件</dt>
          <dd>{{ priority }}</dd>
          <dt>已保存行動</dt>
          <dd>
            <ul v-if="selected.actions.length">
              <li v-for="(action, index) in selected.actions" :key="index">{{ action }}</li>
            </ul>
            <span v-else>尚無行動</span>
          </dd>
          <dt>回顧</dt>
          <dd>{{ selected.review || "尚無回顧" }}</dd>
        </dl>
      </div>
      <div v-if="proposal" class="notebook-proposal" role="group" aria-label="待批准的探索筆記">
        <h3>
          {{
            proposal.operation === "create"
              ? "保存新的探索筆記"
              : proposal.operation === "add_action"
                ? "加入下一步行動"
                : "保存探索回顧"
          }}
        </h3>
        <p>{{ proposal.text }}</p>
        <p v-if="proposal.task">加入「{{ proposal.task.title }}」</p>
        <div class="notebook-actions">
          <Button data-variant="secondary" :disabled="busy" @click="approve">批准保存</Button
          ><Button data-variant="secondary" :disabled="busy" @click="reject">拒絕</Button>
        </div>
      </div>
      <div v-if="discussion" class="notebook-proposal" role="group" aria-label="接續討論確認">
        <h3>帶入這項探索與 Gemini 討論</h3>
        <p>{{ discussion }}</p>
        <p>這次會將上方的目標、已確認優先條件、行動與回顧送給 Gemini。</p>
        <p v-if="!geminiEnabled">請先啟用 Gemini，再批准這次討論。</p>
        <div class="notebook-actions">
          <Button data-variant="secondary" :disabled="busy || !geminiEnabled" @click="discuss"
            >同意並接續討論</Button
          ><Button data-variant="secondary" :disabled="busy" @click="reject">取消</Button>
        </div>
      </div>
      <p v-if="answer" class="notebook-answer" aria-live="polite">{{ answer }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
      <p v-if="error" role="alert" data-slot="alert" data-variant="destructive">{{ error }}</p>
      <Button data-variant="secondary" :disabled="busy" @click="leave">關閉</Button>
    </div>
  </section>
</template>

<style scoped>
.agent-notebook {
  padding: 4px 0;
}
.notebook-body {
  display: grid;
  gap: 0.8rem;
  margin-top: 0.75rem;
  overflow-wrap: anywhere;
}
.notebook-body label {
  display: grid;
  gap: 0.4rem;
}
.notebook-body select {
  width: 100%;
  min-width: 0;
  padding: 0.5rem;
  border-radius: var(--radius-sm);
  color: inherit;
  background: var(--surface);
}
.notebook-body h3 {
  font-size: 1rem;
  margin: 0 0 0.5rem;
}
.notebook-body p {
  margin: 0.4rem 0;
  line-height: 1.6;
}
.notebook-context dl {
  margin: 0;
}
.notebook-context dt {
  font-size: 0.85rem;
  opacity: 0.75;
  margin-top: 0.6rem;
}
.notebook-context dd {
  margin: 0.2rem 0 0;
}
.notebook-context ul {
  padding-left: 1.2rem;
  margin: 0;
}
.notebook-proposal {
  padding: 0.75rem;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
}
.notebook-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 0.6rem;
}
.notebook-answer {
  white-space: pre-wrap;
}
</style>
