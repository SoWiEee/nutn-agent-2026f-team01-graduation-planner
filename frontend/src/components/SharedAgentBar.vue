<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from "vue";
import { routeAgentRequest } from "../api";
import type { AgentRouteChoice, AgentRouteResponse } from "../types";
import { useDisplayModeStore } from "../stores/displayMode";

const displayMode = useDisplayModeStore();

const emit = defineEmits<{
  routeAgent: [
    handoff: { choice: AgentRouteChoice; question: string; course?: string; courses?: string[] },
  ];
}>();

const bar = ref<HTMLElement | null>(null);
const questionInput = ref<HTMLInputElement | null>(null);
const reopenButton = ref<HTMLButtonElement | null>(null);
const hidden = ref(false);
const expanded = ref(false);
const question = ref("");
const pendingQuestion = ref("");
const result = ref<AgentRouteResponse | null>(null);
const loading = ref(false);
const error = ref("");
const turns = ref<{ role: "user" | "agent"; text: string }[]>([]);
let previousScrollY = 0;

function onScroll() {
  const current = window.scrollY;
  if (current < 120 || current < previousScrollY - 8) hidden.value = false;
  else if (current > 160 && current > previousScrollY + 8 && !expanded.value) {
    hidden.value = true;
    if (bar.value?.contains(document.activeElement))
      void nextTick(() => reopenButton.value?.focus());
  }
  if (Math.abs(current - previousScrollY) > 8) previousScrollY = current;
}

onMounted(() => {
  previousScrollY = window.scrollY;
  window.addEventListener("scroll", onScroll, { passive: true });
});
onUnmounted(() => window.removeEventListener("scroll", onScroll));

async function reopen() {
  hidden.value = false;
  expanded.value = true;
  await nextTick();
  questionInput.value?.focus();
}

async function hideBar() {
  expanded.value = false;
  hidden.value = true;
  await nextTick();
  reopenButton.value?.focus();
}

async function toggleConversation() {
  expanded.value = !expanded.value;
  if (expanded.value) {
    await nextTick();
    questionInput.value?.focus();
  }
}

async function submit() {
  const text = question.value.trim();
  if (!text || loading.value) return;
  loading.value = true;
  error.value = "";
  result.value = null;
  const context = [...turns.value].reverse().find((turn) => turn.role === "user")?.text ?? "";
  try {
    const response = await routeAgentRequest(text, context);
    pendingQuestion.value = response.handoff_question ?? text;
    result.value = response;
    turns.value = [
      ...turns.value,
      { role: "user", text } as const,
      { role: "agent", text: response.message } as const,
    ].slice(-8);
    question.value = "";
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "無法判斷需求，請稍後再試。";
  } finally {
    loading.value = false;
  }
}

function follow(choice: AgentRouteChoice) {
  emit("routeAgent", {
    choice,
    question: result.value?.handoff_question ?? pendingQuestion.value,
    course: result.value?.course?.course_id,
    courses: result.value?.courses?.map((course) => course.course_id),
  });
  expanded.value = false;
}
</script>

<template>
  <section
    ref="bar"
    class="shared-agent-anchor"
    :class="{ 'is-hidden': hidden }"
    aria-label="跨頁 Agent 對話"
  >
    <button
      v-if="hidden"
      ref="reopenButton"
      class="shared-agent-reopen"
      type="button"
      aria-controls="shared-agent-conversation"
      :aria-expanded="false"
      @click="reopen"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v12H8l-4 3V5Zm4 5h8m-8 4h5" /></svg>
      開啟 Agent 對話
    </button>
    <div v-show="!hidden" class="shared-agent-shell">
      <div class="shared-agent-heading">
        <div>
          <strong>Agent 對話</strong>
          <span>說明需求，確認後前往課程、畢業進度或計畫。</span>
        </div>
        <div class="shared-agent-actions">
          <button
            class="shared-agent-toggle"
            type="button"
            aria-controls="shared-agent-conversation"
            :aria-expanded="expanded"
            @click="toggleConversation"
          >
            {{ expanded ? "收合對話" : "展開對話" }}
          </button>
          <button class="shared-agent-hide" type="button" @click="hideBar">隱藏</button>
        </div>
      </div>
      <div v-show="expanded" id="shared-agent-conversation" class="shared-agent-conversation">
        <p class="shared-agent-scope">目前會先依本機任務分流；選擇下一步後才會轉入對應功能。</p>
        <ol v-if="turns.length" class="shared-agent-turns" aria-label="本輪對話">
          <li v-for="(turn, index) in turns" :key="index" :class="`is-${turn.role}`">
            <strong>{{ turn.role === "user" ? "你" : "Agent" }}</strong>
            <p>{{ turn.text }}</p>
          </li>
        </ol>
        <div v-if="result" class="shared-agent-choices" aria-label="確認下一步">
          <button
            v-for="choice in result.status === 'routed' ? [result.choice!] : result.choices"
            :key="choice.intent"
            class="shared-agent-choice"
            type="button"
            @click="follow(choice)"
          >
            <strong>{{ choice.label }}</strong>
            <span>{{ choice.description }}</span>
            <span v-if="choice.specialist_label">負責分支：{{ choice.specialist_label }}</span>
          </button>
        </div>
        <details v-if="displayMode.developerMode && result" class="shared-agent-trace">
          <summary>Dev · 中央分派紀錄</summary>
          <p>
            Run {{ result.run_id || "—" }} · {{ result.trace.source || "local_rule_router" }} ·
            {{ result.trace.assignment_status || "等待使用者確認" }} ·
            專家：{{ result.trace.assigned_specialists?.join("、") || "—" }} ·
            Gemini 請求 {{ result.trace.model_requests }} 次 ·
            修課資料未讀取
          </p>
        </details>
        <form class="shared-agent-form" @submit.prevent="submit">
          <label for="shared-agent-question">想請 Agent 協助什麼？</label>
          <div>
            <input
              id="shared-agent-question"
              ref="questionInput"
              v-model="question"
              type="text"
              maxlength="500"
              placeholder="例如：想比較圖學與影像處理，再安排下學期"
              :disabled="loading"
            />
            <button type="submit" :disabled="loading || !question.trim()">
              {{ loading ? "正在判斷…" : "送出需求" }}
            </button>
          </div>
        </form>
        <p v-if="loading" role="status">正在判斷下一步…</p>
        <p v-if="error" class="shared-agent-error" role="alert">{{ error }}</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.shared-agent-anchor {
  position: sticky;
  top: 12px;
  z-index: 25;
  height: 72px;
  margin: 12px 28px 0;
}
.shared-agent-anchor.is-hidden {
  position: static;
  pointer-events: none;
}
.shared-agent-shell {
  max-width: 960px;
  margin-inline: auto;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  box-shadow: 0 10px 28px -18px #382f2866;
}
.shared-agent-heading,
.shared-agent-actions,
.shared-agent-form > div {
  display: flex;
  align-items: center;
  gap: 12px;
}
.shared-agent-heading {
  min-height: 64px;
  justify-content: space-between;
  padding: 8px 16px;
}
.shared-agent-heading > div:first-child {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 12px;
}
.shared-agent-heading strong { font-size: 16px; }
.shared-agent-heading span,
.shared-agent-scope { color: var(--muted); font-size: 13px; }
.shared-agent-actions { flex-shrink: 0; }
.shared-agent-actions button,
.shared-agent-reopen,
.shared-agent-choice,
.shared-agent-form button {
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  padding: 7px 12px;
}
.shared-agent-actions .shared-agent-toggle,
.shared-agent-form button {
  background: var(--action);
  border-color: var(--action);
  color: var(--action-ink);
}
.shared-agent-reopen {
  position: fixed;
  top: 76px;
  right: 28px;
  display: flex;
  align-items: center;
  gap: 8px;
  box-shadow: 0 8px 22px -14px #382f2866;
  pointer-events: auto;
}
.shared-agent-conversation { padding: 0 16px 16px; border-top: 1px solid var(--rule); }
.shared-agent-scope { margin: 12px 0; }
.shared-agent-turns { list-style: none; padding: 0; margin: 12px 0; max-height: 230px; overflow-y: auto; }
.shared-agent-turns li { padding: 8px 0; border-bottom: 1px solid var(--rule); }
.shared-agent-turns li strong { font-size: 13px; color: var(--accent); }
.shared-agent-turns li p { overflow-wrap: anywhere; }
.shared-agent-choices { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }
.shared-agent-choice { display: grid; text-align: left; min-width: 150px; }
.shared-agent-choice:hover { background: var(--accent-soft); }
.shared-agent-choice span { font-size: 12px; color: var(--muted); }
.shared-agent-form label { display: block; margin: 12px 0 6px; font-weight: 700; }
.shared-agent-form input { flex: 1; min-width: 0; padding: 8px 10px; border: 1px solid var(--rule); border-radius: var(--radius-sm); background: var(--paper); color: var(--ink); }
.shared-agent-form button:disabled { opacity: .6; cursor: not-allowed; }
.shared-agent-error { color: var(--query-error); margin-top: 8px; }
.shared-agent-trace { margin: 12px 0; color: var(--muted); font-size: 12px; }
.shared-agent-trace summary { cursor: pointer; font-weight: 700; }
.shared-agent-trace p { margin-top: 6px; overflow-wrap: anywhere; }
@media (max-width: 680px) {
  .shared-agent-anchor { margin-inline: 12px; height: 76px; }
  .shared-agent-heading { align-items: flex-start; }
  .shared-agent-heading > div:first-child span { display: none; }
  .shared-agent-actions { gap: 4px; }
  .shared-agent-reopen { right: 12px; }
  .shared-agent-form > div { flex-wrap: wrap; }
  .shared-agent-form input { flex-basis: 100%; }
}
@media (prefers-reduced-motion: no-preference) {
  .shared-agent-shell { animation: shared-agent-appear var(--dur-fast) var(--ease-out); }
  @keyframes shared-agent-appear { from { opacity: .75; transform: translateY(-4px); } }
}
</style>
