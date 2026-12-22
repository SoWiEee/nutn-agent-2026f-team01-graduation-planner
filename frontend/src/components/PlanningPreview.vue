<script setup lang="ts">
import { formatDate } from "../formatDate";
import { Button } from "@ui-sdk/vue/button";
import { Field, FieldDescription, FieldLabel } from "@ui-sdk/vue/field";
import { Textarea } from "@ui-sdk/vue/textarea";
import { Checkbox, CheckboxIndicator } from "@ui-sdk/vue/checkbox";
import { Radio, RadioGroup, RadioIndicator } from "@ui-sdk/vue/radio";
import { Tabs, TabsIndicator, TabsList, TabsPanel, TabsTab } from "@ui-sdk/vue/tabs";

import { defineAsyncComponent, computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { decideAgentMemoryProposal, getAgentMemory } from "../api";
import type {
  AgentMemoryResult,
  AdvisorChatResponse,
  CentralAgentResponse,
  Course,
  InterestMatchesResponse,
  StudentRecordsResponse,
} from "../types";
import { runAdvisorTurn } from "../advisorWorkflow";
import GeminiModeSwitch from "./GeminiModeSwitch.vue";
import ExpandableTextarea from "./ExpandableTextarea.vue";
const AdvisorSort = defineAsyncComponent(() => import("./AdvisorSort.vue"));
const RecordManager = lazyBlock(() => import("./RecordManager.vue"), "40rem");
const UserPreferences = defineAsyncComponent(() => import("./UserPreferences.vue"));
const GraduationGaps = defineAsyncComponent(() => import("./GraduationGaps.vue"));
import OverviewDashboard from "./OverviewDashboard.vue";
import { lazyBlock } from "../lazyBlock";
import StudyTaskBoard from "./StudyTaskBoard.vue";
const StudentBenchmark = defineAsyncComponent(() => import("./StudentBenchmark.vue"));
const SafetyEval = defineAsyncComponent(() => import("./SafetyEval.vue"));
import { useDisplayModeStore } from "../stores/displayMode";
import {
  advisorGoalDraft as handoffGoal,
  chatMemoryChanges,
  STATED_PREFERENCE,
  setExplorationGoal,
} from "../stores/planSelection";
import UiDisclosure from "./UiDisclosure.vue";
import UiMeter from "./UiMeter.vue";
const evaluationOpened = ref(false);
const displayMode = useDisplayModeStore();
const route = useRoute();
const router = useRouter();
const taskHandoff = ref<string | null>(null);
const actionDraft = ref("");
function openExplorationTask(text: string) {
  actionDraft.value = advisorResponse.value?.action ?? "";
  taskHandoff.value = text;
  void router.push({ path: "/overview", hash: "#study-task-heading" });
}

const props = defineProps<{
  page: "overview" | "graduation" | "advisor";
  overviewActive?: boolean;
  courses: Course[];
  loading: boolean;
  error: string;
  studentRecords: StudentRecordsResponse | null;
  studentRecordsLoading: boolean;
  studentRecordsError: string;
  initialExploration?: string;
  initialTeam?: CentralAgentResponse;
  autoRun?: boolean;
}>();

const emit = defineEmits<{
  compareCourses: [courseIDs: string[], goal: string];
  retry: [];
  recordsChanged: [];
  addCourse: [courseID: string];
  addCourses: [courseIDs: string[], goal: string];
  newConversation: [];
  focusAgent: [text?: string];
}>();

const recordRevision = ref(0);
const recordManager = ref<InstanceType<typeof RecordManager> | null>(null);
const mappedPendingCount = computed(
  () =>
    props.studentRecords?.records.filter(
      (record) => record.record_status === "unknown" && record.curriculum_match !== null,
    ).length ?? 0,
);
// The graduation page is three tabs; the old in-page anchors (#record-manager-heading …) still
// work, they pick the tab that holds that heading.
type GraduationTab = "records" | "gaps" | "preferences";
const tabForHash: Record<string, GraduationTab> = {
  "#record-manager-heading": "records",
  "#gaps-heading": "gaps",
  "#preferences-heading": "preferences",
};
const recordsReady = computed(
  () =>
    props.studentRecords?.status === "imported" &&
    !!props.studentRecords.summary.record_count &&
    !props.studentRecords.summary.pending_status_count,
);
// Open on the records tab until every imported status is marked, then on the comparison.
const graduationTab = ref<GraduationTab>(
  tabForHash[route.hash] ?? (recordsReady.value ? "gaps" : "records"),
);
const graduationTabChosen = ref(route.hash in tabForHash);
watch(recordsReady, (ready) => {
  if (!graduationTabChosen.value) graduationTab.value = ready ? "gaps" : "records";
});
watch(
  () => route.hash,
  async (hash) => {
    const tab = tabForHash[hash];
    if (!tab) return;
    graduationTab.value = tab;
    graduationTabChosen.value = true;
    await nextTick();
    document.querySelector(hash)?.scrollIntoView({ block: "start" });
  },
);
function chooseGraduationTab(value: unknown) {
  graduationTab.value = value as GraduationTab;
  graduationTabChosen.value = true;
}
const creditAreaNames: Record<string, string> = {
  professional_required: "專業必修",
  professional_elective: "專業選修",
  college_core: "院核心",
  general_education_core: "通識核心",
  general_education_elective: "通識領域選修",
  free_elective: "自由選修",
};
// The four credit areas sit above the tabs, so the page answers "how much is left" before
// any tool is chosen. The numbers only count records the student marked as passed.
const creditAreas = computed(() =>
  props.studentRecords?.status === "imported"
    ? Object.entries(props.studentRecords.progress ?? {})
        .filter(([, value]) => value.required_credits > 0)
        .map(([key, value]) => ({
          key,
          name: creditAreaNames[key] ?? key,
          done: value.completed_credits,
          required: value.required_credits,
          left: Math.max(value.required_credits - value.completed_credits, 0),
        }))
    : [],
);
async function showPendingRecords() {
  chooseGraduationTab("records");
  await nextTick();
  recordManager.value?.showPendingRecords();
}
const memoryActionError = ref("");
const memoryActionNotice = ref("");
const agentMemory = ref<AgentMemoryResult | null>(null);
const agentMemoryError = ref("");
const agentMemoryLoading = ref(false);
const memoryDecisionLoading = ref(false);
const pendingMemoryProposal = ref<AgentMemoryResult | null>(null);
const memorySessionId = ref<string>();
const chatSessionId = ref<string>();
const memoryInterpretLoading = ref(false);
const advisorTurns = ref<{ role: string; text: string }[]>([]);
function rememberTurn(role: string, text: string) {
  advisorTurns.value = [...advisorTurns.value, { role, text }].slice(-6);
}
function startNewConversation() {
  if (
    explorationLoading.value ||
    memoryInterpretLoading.value ||
    pendingMemoryProposal.value ||
    memoryDecisionLoading.value
  )
    return;
  memorySessionId.value = undefined;
  chatSessionId.value = undefined;
  advisorTurns.value = [];
  comparisonSelection.value = [];
  explorationError.value = "";
  memoryActionError.value = "";
  explorationText.value = "";
  topic.value = "";
  explorationMatches.value = null;
  advisorResponse.value = null;
  explorationSummary.value = null;
  excludedCourseIds.value = [];
  sortMode.value = "relevance";
  handoffGoal.value = "";
  setExplorationGoal(null);
  emit("newConversation");
  memoryActionNotice.value = "已開始新對話；保留已批准的興趣，不沿用上一輪對話。";
  void refreshAgentMemory();
}
function recordsChanged() {
  recordRevision.value += 1;
  emit("recordsChanged");
}
async function refreshAgentMemory() {
  agentMemoryLoading.value = true;
  agentMemoryError.value = "";
  try {
    agentMemory.value = await getAgentMemory();
  } catch (cause) {
    agentMemoryError.value = cause instanceof Error ? cause.message : "無法讀取偏好記憶。";
  } finally {
    agentMemoryLoading.value = false;
  }
}

function formatProposalExpiry(value: number | string | null | undefined) {
  if (value === null || value === undefined) return "";
  const date = new Date(typeof value === "number" ? value * 1000 : value);
  return Number.isNaN(date.getTime()) ? "" : formatDate(date.toISOString());
}

const topics = [
  { value: "interest", label: "興趣" },
  { value: "skills", label: "想培養的能力" },
  { value: "coursecomparison", label: "課綱主題" },
] as const;
type Topic = (typeof topics)[number]["value"];
const topic = ref<Topic | "">("");
const explorationText = ref("");
const explorationSummary = ref<{
  topic: string;
  text: string;
  memory: string;
  mode: "gemini" | "offline";
} | null>(null);
const explorationMatches = ref<InterestMatchesResponse | null>(null);
const advisorResponse = ref<AdvisorChatResponse | null>(null);
const comparisonSelection = ref<string[]>([]);
function toggleComparison(id: string, checked: boolean) {
  comparisonSelection.value = checked
    ? [...comparisonSelection.value, id]
    : comparisonSelection.value.filter((value) => value !== id);
}
const excludedCourseIds = ref<string[]>([]);
const sortMode = ref<"relevance" | "required" | "credits">("relevance");

const visibleMatches = computed(() => {
  // Past-offering electives have no syllabus to plan from; the Agent bar names them instead.
  const matches = (explorationMatches.value?.matches ?? []).filter(
    (match) => !excludedCourseIds.value.includes(match.course_id) && !match.past_terms,
  );
  if (sortMode.value === "relevance") return matches;
  return [...matches].sort((a, b) =>
    sortMode.value === "credits"
      ? a.credits - b.credits
      : Number(/必修|required/i.test(b.category)) - Number(/必修|required/i.test(a.category)),
  );
});
const explorationLoading = ref(false);
const explorationError = ref("");
const explorationCancelled = ref(false);
const explorationElapsed = ref(0);
let explorationRequest: AbortController | undefined;
let explorationTimer: ReturnType<typeof setInterval> | undefined;
onUnmounted(() => {
  explorationRequest?.abort();
  clearInterval(explorationTimer);
});

function cancelExploration() {
  explorationRequest?.abort();
}

const geminiInterestEnabled = computed({
  get: () => displayMode.geminiFor("advisor"),
  set: (value: boolean) => displayMode.setGemini("advisor", value),
});
const pendingExploration = ref("");
// A student who has no direction yet gets areas to pick from; searching the catalog
// for "不知道要修什麼" only matches generic required courses.
const startAreas = ["互動與電腦圖學", "人工智慧與機器學習", "資料分析與資料庫", "網路與系統"];
const undecided = /不確定|不知道|還沒決定|沒有方向|沒想法|迷惘/;
const needsArea = ref(false);

function runOrAskArea(team?: CentralAgentResponse) {
  const text = explorationText.value;
  if (!team?.answer && undecided.test(text) && !startAreas.some((area) => text.includes(area))) {
    needsArea.value = true;
    return;
  }
  needsArea.value = false;
  void summarizeExploration(team);
}

function chooseArea(area: string) {
  needsArea.value = false;
  explorationText.value = `我對${area}有興趣，可以先修哪些課？`;
  void summarizeExploration();
}

const canSummarize = computed(
  () => Boolean(explorationText.value.trim()) && explorationText.value.length <= 500,
);
onMounted(() => {
  if (props.page === "advisor") void refreshAgentMemory();
});
watch(
  () => props.page,
  (page) => {
    if (page === "advisor") void refreshAgentMemory();
  },
);
watch(chatMemoryChanges, () => void refreshAgentMemory());
watch([topic, explorationText], () => {
  memoryActionError.value = "";
  memoryActionNotice.value = "";
});

watch(
  () => props.initialExploration,
  (value) => {
    if (!value) return;
    if (props.autoRun && !explorationLoading.value) {
      applyExploration(value);
      runOrAskArea(props.initialTeam);
    } else if (explorationLoading.value || explorationSummary.value)
      pendingExploration.value = value;
    else applyExploration(value);
  },
);

function teamAsAdvisorReply(team: CentralAgentResponse): AdvisorChatResponse {
  const matches = (team.matches ?? []).filter((match) => !match.past_terms);
  return {
    status: team.answer ? "answered" : "offline_fallback",
    session_id: team.session_id ?? "",
    answer: team.answer ?? "",
    goal: team.goal,
    action: team.action,
    matches: {
      mode: "gemini_enterprise",
      method: "central_agent_team",
      catalog_terms: [...new Set(matches.map((match) => match.term))],
      matches,
      notice: team.notice ?? "",
    },
    skill_version: "",
    instruction_sha256: "",
    intent: team.intent ?? "explore",
  };
}

function applyExploration(value: string) {
  chatSessionId.value = undefined;
  memorySessionId.value = undefined;
  advisorTurns.value = [];
  needsArea.value = false;
  topic.value = "";
  explorationText.value = value;
  explorationMatches.value = null;
  advisorResponse.value = null;
  comparisonSelection.value = [];
  explorationSummary.value = null;
  explorationError.value = "";
  excludedCourseIds.value = [];
  sortMode.value = "relevance";
  handoffGoal.value = "";
  setExplorationGoal(null);
}

function excludeCourse(id: string) {
  excludedCourseIds.value = [...excludedCourseIds.value, id];
  comparisonSelection.value = comparisonSelection.value.filter((value) => value !== id);
}

function usePendingExploration() {
  if (!pendingExploration.value || explorationLoading.value) return;
  applyExploration(pendingExploration.value);
  pendingExploration.value = "";
  // User mode has no composer to edit, so the newer request runs right away.
  if (props.autoRun) runOrAskArea(props.initialTeam);
  else void nextTick(() => document.getElementById("exploration-text")?.focus());
}

async function summarizeExploration(team?: CentralAgentResponse) {
  if (!canSummarize.value || explorationLoading.value) return;
  const message = explorationText.value.trim();
  const currentTopic = topics.find((item) => item.value === topic.value)?.label || "自由輸入";
  explorationLoading.value = true;
  explorationCancelled.value = false;
  explorationElapsed.value = 0;
  const started = performance.now();
  clearInterval(explorationTimer);
  explorationTimer = setInterval(() => {
    explorationElapsed.value = Math.floor((performance.now() - started) / 1000);
  }, 1000);
  explorationRequest = new AbortController();
  // In user mode the request came from the chat, which already offers a stated preference there.
  const manageMemory =
    !(props.autoRun && STATED_PREFERENCE.test(message)) &&
    geminiInterestEnabled.value &&
    (topic.value === "interest" || !topic.value) &&
    !memoryInterpretLoading.value &&
    !pendingMemoryProposal.value;
  if (manageMemory) memoryInterpretLoading.value = true;
  explorationError.value = "";
  memoryActionError.value = "";
  memoryActionNotice.value = "";
  explorationSummary.value = null;
  explorationMatches.value = null;
  advisorResponse.value = null;
  comparisonSelection.value = [];
  excludedCourseIds.value = [];
  sortMode.value = "relevance";
  handoffGoal.value = team ? team.goal?.trim() || "" : message;
  rememberTurn("你", message);
  await runAdvisorTurn(
    message,
    geminiInterestEnabled.value,
    manageMemory,
    memorySessionId.value,
    chatSessionId.value,
    {
      memory(result) {
        agentMemory.value = result;
        memorySessionId.value = result.session_id;
        memoryInterpretLoading.value = false;
        if (result.status === "pending_approval" && result.proposal_id) {
          pendingMemoryProposal.value = result;
        } else {
          memoryActionNotice.value = result.message || "這次未變更記憶，課程探索照常進行。";
        }
      },
      memoryError(cause) {
        memoryInterpretLoading.value = false;
        memoryActionError.value =
          cause instanceof Error ? cause.message : "記憶判讀暫時無法使用，課程探索照常進行。";
      },
      chat(result: AdvisorChatResponse) {
        advisorResponse.value = result;
        if (result.goal) handoffGoal.value = result.goal;
        chatSessionId.value = result.session_id;
        rememberTurn("Agent", result.answer);
      },
      matches(result, interest) {
        explorationSummary.value = {
          topic: currentTopic,
          text: message,
          memory: interest,
          mode: geminiInterestEnabled.value ? "gemini" : "offline",
        };
        // This page plans from syllabi; past-offering electives stay in the Agent bar.
        explorationMatches.value = {
          ...result,
          matches: result.matches.filter((match) => !match.past_terms),
        };
        explorationLoading.value = false;
        clearInterval(explorationTimer);
        if (!geminiInterestEnabled.value)
          rememberTurn("本機搜尋", `找到 ${result.matches.length} 門候選課程。`);
      },
      searchError(cause) {
        explorationLoading.value = false;
        clearInterval(explorationTimer);
        if (cause instanceof DOMException && cause.name === "AbortError") {
          explorationCancelled.value = true;
          return;
        }
        explorationError.value =
          cause instanceof Error ? cause.message : "課程比對暫時無法載入。記憶提案仍可另行處理。";
      },
    },
    // Only a fully integrated reply is reused; a partial one is asked again so the advisor can retry.
    team?.status === "integrated" && geminiInterestEnabled.value
      ? teamAsAdvisorReply(team)
      : undefined,
    explorationRequest.signal,
  );
}

async function decideMemoryProposal(approved: boolean) {
  const proposal = pendingMemoryProposal.value;
  if (!proposal?.proposal_id || memoryDecisionLoading.value) return;
  memoryDecisionLoading.value = true;
  memoryActionError.value = "";
  try {
    const result = await decideAgentMemoryProposal(proposal.proposal_id, approved);
    agentMemory.value = result;
    if (result.session_id) memorySessionId.value = result.session_id;
    pendingMemoryProposal.value = null;
    memoryActionNotice.value = approved
      ? proposal.action === "revoke"
        ? "已批准撤回；新一輪 Agent 對話將讀不到這項興趣。"
        : proposal.action === "update"
          ? "已批准更正；新一輪 Agent 對話會使用更新後的興趣。"
          : "已批准新增；新一輪 Agent 對話會使用這項興趣。"
      : "已拒絕提案，偏好記憶沒有變更。";
    if (!approved) void refreshAgentMemory();
  } catch (cause) {
    pendingMemoryProposal.value = null;
    memoryActionError.value =
      cause instanceof Error ? cause.message : "偏好記憶未更新。請重新讀取後再試。";
    void refreshAgentMemory();
  } finally {
    memoryDecisionLoading.value = false;
  }
}
</script>

<template>
  <div class="planning-preview" :class="`preview-${page}`">
    <template v-if="page === 'overview'">
      <OverviewDashboard v-if="overviewActive !== false" @focus-agent="emit('focusAgent')" />
      <div v-if="overviewActive !== false" class="notes-entry">
        <RouterLink to="/advisor">探索筆記</RouterLink><span>記下興趣、下一步與回顧</span>
      </div>
      <StudyTaskBoard
        :courses="courses"
        v-if="overviewActive !== false"
        :handoff="taskHandoff"
        :suggestion="actionDraft"
        @handoff-consumed="taskHandoff = null"
        @resume="emit('focusAgent', $event)"
      />
      <UiDisclosure
        v-if="overviewActive !== false && displayMode.developerMode"
        class="dev-evaluation"
        @update:open="evaluationOpened = $event"
        summary="開發驗收與評估"
      >
        <p>學生流程、模型表現與安全測試的執行證據。</p>
        <StudentBenchmark v-if="evaluationOpened" />
        <SafetyEval v-if="evaluationOpened" />
      </UiDisclosure>
      <p v-if="loading" class="overview-status" role="status">
        <span data-slot="spinner" data-size="sm" aria-hidden="true"
          ><span data-slot="spinner-ring"></span></span
        >正在載入課程資料…
      </p>
      <div
        v-else-if="error"
        class="overview-status"
        role="alert"
        data-slot="alert"
        data-variant="destructive"
      >
        <p>課程資料載入失敗：{{ error }}</p>
        <Button data-variant="secondary" type="button" @click="emit('retry')">重新載入課程</Button>
      </div>
    </template>

    <template v-else-if="page === 'graduation'">
      <section aria-labelledby="graduation-heading">
        <h2 class="sr-only" id="graduation-heading">核對修課進度</h2>
        <p class="intro">依個人修課紀錄估算，正式畢業資格由學校認定。</p>
      </section>
      <dl v-if="creditAreas.length" class="credit-areas" aria-label="已回報通過學分">
        <div v-for="area in creditAreas" :key="area.key">
          <dt>{{ area.name }}</dt>
          <dd>
            <span class="credit-count"
              ><strong>{{ area.done }}</strong> / {{ area.required }} 學分</span
            >
            <span class="credit-left" :data-done="area.left === 0 || undefined">{{
              area.left ? `還差 ${area.left}` : "已達門檻"
            }}</span>
          </dd>
          <UiMeter
            :value="area.done"
            :max="area.required"
            :label="`${area.name}已回報通過學分`"
            :value-text="`${area.done} / ${area.required} 學分`"
          />
        </div>
      </dl>
      <p v-if="studentRecordsLoading" class="record-readiness" role="status">
        正在讀取本機修課紀錄…
      </p>
      <p v-else-if="studentRecordsError" class="record-readiness" data-state="error" role="alert">
        {{ studentRecordsError }} 請在「修課紀錄」重新載入。
      </p>
      <section
        v-else-if="
          studentRecords?.status === 'imported' &&
          studentRecords.summary.record_count &&
          studentRecords.summary.pending_status_count
        "
        class="record-readiness"
        data-state="pending"
        aria-labelledby="record-readiness-heading"
      >
        <h3 id="record-readiness-heading" class="sr-only">需要你確認的紀錄</h3>
        <p>
          <strong>{{ studentRecords.summary.pending_status_count }} 筆狀態待確認</strong>，其中
          {{ mappedPendingCount }} 筆屬於已對照的畢業要求；確認前不計入已通過學分。
        </p>
        <Button
          data-variant="secondary"
          data-tone="warning"
          type="button"
          @click="showPendingRecords"
        >
          查看待確認課程
        </Button>
      </section>
      <Tabs :value="graduationTab" class="graduation-tabs" @value-change="chooseGraduationTab">
        <TabsList aria-label="畢業進度">
          <TabsTab value="records">修課紀錄</TabsTab>
          <TabsTab value="gaps">要求對照</TabsTab>
          <TabsTab value="preferences">規劃偏好</TabsTab>
          <TabsIndicator />
        </TabsList>
        <TabsPanel value="records" keep-mounted>
          <RecordManager
            ref="recordManager"
            :mapped="studentRecords?.records ?? []"
            @records-changed="recordsChanged"
          />
        </TabsPanel>
        <TabsPanel value="gaps" keep-mounted>
          <GraduationGaps
            :refresh-key="recordRevision"
            :courses="courses"
            :records="studentRecords"
            @add-course="emit('addCourse', $event)"
          />
        </TabsPanel>
        <TabsPanel value="preferences" keep-mounted>
          <UserPreferences
            :reveal="route.hash === '#preferences-heading'"
            @changed="recordRevision += 1"
          />
        </TabsPanel>
      </Tabs>
    </template>

    <template v-else>
      <section aria-labelledby="advisor-heading">
        <div v-if="!autoRun" class="advisor-conversation-header">
          <h2 id="advisor-heading" class="sr-only">我的探索筆記</h2>
          <p class="intro">從想做的作品開始，記下興趣與下一步。</p>
          <Button
            data-variant="secondary"
            type="button"
            :disabled="
              explorationLoading ||
              memoryInterpretLoading ||
              !!pendingMemoryProposal ||
              memoryDecisionLoading
            "
            @click="startNewConversation"
          >
            新對話
          </Button>
        </div>

        <div v-if="pendingExploration" class="overview-agent-result" role="status">
          <p>我的首頁帶入了新的探索需求；目前的探索結果先保留。</p>
          <Button
            data-variant="secondary"
            type="button"
            :disabled="explorationLoading"
            @click="usePendingExploration"
          >
            改用新需求
          </Button>
        </div>
        <UiDisclosure
          v-if="!autoRun"
          class="advisor-test-tools"
          summary="開發測試 · 直接呼叫方向探索"
        >
          <form class="preview-form advisor-form" @submit.prevent="summarizeExploration()">
            <label for="exploration-text">你的想法</label>
            <ExpandableTextarea
              id="exploration-text"
              v-model="explorationText"
              label="你的想法"
              :maxlength="500"
              :rows="3"
              required
              aria-describedby="exploration-hint"
              :placeholder="
                topic === 'interest'
                  ? '例如：我喜歡 3D 圖學，想找能做出互動作品的課程'
                  : topic === 'skills'
                    ? '例如：我想培養做互動作品的能力，該先學什麼？'
                    : topic === 'coursecomparison'
                      ? '例如：哪些課程會教 OpenGL 或互動作品？'
                      : '直接寫你的問題，例如：我想做互動作品，該先看計算機圖學還是物件導向程式設計？'
              "
            />
            <p id="exploration-hint" class="field-hint">
              {{ explorationText.length }} / 500 字 · 僅在本頁暫存，重新整理後清除
            </p>
            <fieldset>
              <legend>想從哪個主題開始？（可略過）</legend>
              <RadioGroup
                class="topic-options"
                :value="topic || null"
                name="exploration-topic"
                aria-label="想從哪個主題開始？可略過"
                @value-change="
                  (value) => {
                    if (value === 'interest' || value === 'skills' || value === 'coursecomparison')
                      topic = value;
                  }
                "
              >
                <label v-for="item in topics" :key="item.value">
                  <Radio :value="item.value"><RadioIndicator /></Radio>
                  <span>{{ item.label }}</span>
                </label>
              </RadioGroup>
              <Button
                v-if="topic"
                class="topic-clear"
                data-variant="quiet"
                type="button"
                @click="topic = ''"
              >
                不使用主題捷徑
              </Button>
            </fieldset>
            <div class="advisor-submit-row">
              <div class="exploration-mode">
                <GeminiModeSwitch
                  :enabled="geminiInterestEnabled"
                  :disabled="
                    explorationLoading || memoryInterpretLoading || !!pendingMemoryProposal
                  "
                  @toggle="geminiInterestEnabled = !geminiInterestEnabled"
                />
                <p id="mode-help" class="field-hint">
                  {{
                    geminiInterestEnabled
                      ? "Gemini 協助解讀想法並依公開課綱排序；記憶新增、更正、撤回都需你批准。"
                      : "本機模式依課綱文字比對找課；開啟 Gemini 才會協助解讀想法。"
                  }}
                </p>
              </div>
              <Button
                data-variant="primary"
                type="submit"
                :disabled="!canSummarize || explorationLoading"
              >
                {{
                  explorationLoading
                    ? "Agent 正在處理…"
                    : geminiInterestEnabled
                      ? "用 Gemini 解讀並找課"
                      : "搜尋本機課綱文字"
                }}
              </Button>
            </div>
            <p v-if="memoryInterpretLoading || pendingMemoryProposal" class="field-hint">
              記憶仍在處理或等待決定，你可以繼續找課；這段期間不會另外新增記憶提案。
            </p>
            <UiDisclosure class="advisor-privacy" summary="資料如何使用？">
              <p>
                開啟 Gemini
                並送出後，問題、已確認興趣、公開課綱片段，以及候選課程的修課狀態（已通過、修課中或待確認）會送至
                Gemini；興趣記憶判讀也會使用已保存興趣與最多六則近期對話。短期對話只留在本機服務記憶體，15
                分鐘後到期；完整修課紀錄與成績不會附帶。學號、姓名、電話、email
                等個資會先遮蔽。記憶變更須另行批准。
              </p>
            </UiDisclosure>
          </form>
        </UiDisclosure>
      </section>

      <section
        v-if="autoRun && needsArea"
        class="advisor-areas"
        aria-labelledby="advisor-areas-heading"
      >
        <h3 id="advisor-areas-heading" tabindex="-1">最近想做出什麼？</h3>
        <p>可以從玩過的遊戲、想做的網站聊起，或挑一個方向看看相關課程。</p>
        <ul>
          <li v-for="area in startAreas" :key="area">
            <Button data-variant="secondary" type="button" @click="chooseArea(area)">{{
              area
            }}</Button>
          </li>
        </ul>
      </section>
      <section
        v-if="advisorTurns.length && (!autoRun || !initialTeam)"
        class="advisor-conversation"
        aria-label="這輪課程探索對話"
        aria-live="polite"
      >
        <h3>這輪對話</h3>
        <ol>
          <li v-for="(turn, index) in advisorTurns" :key="index">
            <strong>{{ turn.role }}</strong>
            <p>{{ turn.text }}</p>
          </li>
        </ol>
      </section>
      <section v-if="autoRun && !initialTeam" class="advisor-agent-link" aria-label="回覆 Agent">
        <Button
          data-variant="quiet"
          type="button"
          @click="emit('focusAgent', explorationText ? `關於「${explorationText}」，` : undefined)"
        >
          {{ advisorTurns.length ? "繼續討論" : "和顧問聊聊想學的事" }}
        </Button>
      </section>
      <section
        v-if="
          explorationLoading ||
          explorationSummary ||
          explorationMatches ||
          explorationError ||
          advisorTurns.length ||
          explorationCancelled
        "
        class="advisor-result"
        aria-labelledby="advisor-result-heading"
        :aria-busy="explorationLoading"
      >
        <h3 id="advisor-result-heading" tabindex="-1">
          {{
            explorationSummary?.mode === "gemini"
              ? advisorResponse?.status === "offline_fallback"
                ? "課綱文字搜尋結果"
                : advisorResponse?.intent === "explore"
                  ? "我的探索方向"
                  : "課程與下一步"
              : "本機課綱文字搜尋結果"
          }}<template v-if="explorationMatches">
            {{
              explorationMatches.matches.length
                ? "· " + explorationMatches.matches.length + " 門"
                : ""
            }}</template
          >
        </h3>
        <p v-if="explorationMatches" class="sr-only" role="status">
          找到 {{ explorationMatches.matches.length }} 門有課綱文字證據的課程。
        </p>
        <div v-if="explorationLoading" class="advisor-waiting">
          <p role="status">
            {{ geminiInterestEnabled ? "Agent 正在整理回答與課綱候選" : "正在搜尋課綱" }} ·
            <span aria-hidden="true">已等待 {{ explorationElapsed }} 秒</span>
          </p>
          <Button data-variant="secondary" type="button" @click="cancelExploration">取消</Button>
        </div>
        <div v-else-if="explorationCancelled || explorationError" class="advisor-waiting">
          <p :role="explorationError ? 'alert' : 'status'">
            {{ explorationError || "已取消這次查詢。" }}
          </p>
          <Button data-variant="secondary" type="button" @click="summarizeExploration()">
            重試
          </Button>
        </div>
        <p v-if="pendingMemoryProposal" role="status">
          Agent 提出了記憶變更。<a href="#memory-proposal-heading">檢視提案並決定</a>
        </p>
        <div v-if="explorationSummary" class="preview-complete">
          <p v-if="autoRun" class="advisor-next" role="status">
            {{
              !handoffGoal.trim()
                ? "先找方向 · 說說最近一次讓你想繼續做下去的事。"
                : !visibleMatches.length
                  ? "試一小步 · 記下目標，安排這週的練習。"
                  : comparisonSelection.length > 1
                    ? "比較取捨 · 看看哪門課更符合你的目標。"
                    : "選擇課程 · 可以試排看看，也可以先記下目標。"
            }}
          </p>
          <div class="goal-sheet">
            <Field>
              <FieldLabel>我的學習目標</FieldLabel>
              <Textarea
                id="advisor-handoff-goal"
                v-model="handoffGoal"
                maxlength="500"
                rows="2"
                placeholder="例如：想做互動作品，優先看有實作成果的課程"
              />
              <FieldDescription>這是草稿，確認保存後才能在下次接續。</FieldDescription>
            </Field>
            <p v-if="advisorResponse?.action">
              <strong>可以先試</strong> {{ advisorResponse.action }}
            </p>
          </div>
          <Button
            data-variant="secondary"
            type="button"
            :disabled="!handoffGoal.trim()"
            @click="openExplorationTask(handoffGoal.trim())"
          >
            記下目標與下一步
          </Button>
          <UiDisclosure class="exploration-input-summary">
            <template #summary>回看提問</template>
            <p class="verbatim">{{ explorationSummary.text }}</p>
          </UiDisclosure>
          <p v-if="explorationSummary.memory" class="memory-ranking-note">
            已確認興趣：{{ explorationSummary.memory }}。
          </p>
          <div v-if="advisorResponse?.status === 'offline_fallback'" class="advisor-waiting">
            <p class="memory-ranking-note">Gemini 這次沒有回覆，以下是課綱文字搜尋結果。</p>
            <Button
              data-variant="secondary"
              type="button"
              :disabled="explorationLoading"
              @click="summarizeExploration()"
            >
              再問一次 Gemini
            </Button>
          </div>
          <p v-if="explorationMatches">
            {{ explorationMatches.notice }}
            <span v-if="explorationMatches.catalog_terms.length"
              >課綱學期：{{ explorationMatches.catalog_terms.join("、") }}。</span
            >
          </p>
          <div
            v-if="explorationMatches && explorationMatches.matches.length > 1"
            class="advisor-result-controls"
          >
            <AdvisorSort v-model="sortMode" />
            <p>依課綱證據與已知類別、學分排序；未提供工作量與教師評分，不作排序依據。</p>
          </div>
          <div v-if="excludedCourseIds.length" class="advisor-excluded">
            <p>本輪排除 {{ excludedCourseIds.length }} 門課程：</p>
            <Button
              v-for="id in excludedCourseIds"
              :key="id"
              data-variant="secondary"
              type="button"
              @click="excludedCourseIds = excludedCourseIds.filter((value) => value !== id)"
            >
              還原
              {{ explorationMatches?.matches.find((match) => match.course_id === id)?.title || id }}
            </Button>
          </div>
          <UiDisclosure
            v-if="displayMode.developerMode && explorationMatches"
            class="advisor-dev-details"
            summary="Dev · 本次課程搜尋與模型紀錄"
          >
            <dl>
              <div>
                <dt>方法</dt>
                <dd>{{ explorationMatches.method }}</dd>
              </div>
              <div>
                <dt>模式</dt>
                <dd>{{ explorationMatches.mode }}</dd>
              </div>
              <div v-if="explorationMatches.semantic_rewrite">
                <dt>語意改寫</dt>
                <dd>{{ explorationMatches.semantic_rewrite.status }}</dd>
              </div>
              <div v-if="explorationMatches.semantic_verification">
                <dt>理由核對</dt>
                <dd>
                  {{ explorationMatches.semantic_verification.status }} ·
                  {{ explorationMatches.semantic_verification.claim_count }} 項主張
                </dd>
              </div>
              <div v-if="explorationMatches.usage">
                <dt>模型 Token（輸入／輸出／總計）</dt>
                <dd>
                  {{ explorationMatches.usage.input_tokens ?? "—" }}／{{
                    explorationMatches.usage.output_tokens ?? "—"
                  }}／{{ explorationMatches.usage.total_tokens ?? "—" }}
                </dd>
              </div>
            </dl>
          </UiDisclosure>
          <p
            v-if="
              explorationMatches &&
              !explorationMatches.matches.length &&
              !initialTeam?.excluded?.length &&
              !initialTeam?.matches?.length &&
              advisorResponse?.intent !== 'explore'
            "
          >
            已收錄課綱沒有找到可核對的候選；這不代表系上沒有相關課程。
          </p>
          <article v-for="match in visibleMatches" :key="match.course_id" class="interest-match">
            <h4>{{ match.title }}</h4>
            <label class="comparison-choice">
              <Checkbox
                :checked="comparisonSelection.includes(match.course_id)"
                :aria-label="`將${match.title}選入比較或規劃`"
                :disabled="
                  comparisonSelection.length >= 4 && !comparisonSelection.includes(match.course_id)
                "
                @checked-change="(checked) => toggleComparison(match.course_id, checked === true)"
                ><CheckboxIndicator>✓</CheckboxIndicator></Checkbox
              >
              選入比較或規劃
            </label>
            <p class="interest-meta">
              {{ match.credits }} 學分 · {{ match.category }} · 課綱學期 {{ match.term }}
            </p>
            <p v-if="match.explanation">
              <strong>推薦理由：</strong>{{ match.explanation.reason }} ·
              {{ match.explanation.evidence_locator }}
            </p>
            <p v-else>排序依據：課綱文字與本輪需求的相關性；本課沒有另附模型理由。</p>
            <a :href="match.url" target="_blank" rel="noopener noreferrer">官方課綱來源</a>
            <Button data-variant="secondary" type="button" @click="excludeCourse(match.course_id)">
              本輪排除這門課
            </Button>
            <UiDisclosure class="interest-evidence">
              <template #summary>查看課綱證據 · {{ match.evidence.length }} 段</template>
              <ul>
                <li v-for="(item, index) in match.evidence" :key="`${match.course_id}-${index}`">
                  {{ item.text }} <small>（{{ item.locator }}）</small>
                </li>
              </ul>
            </UiDisclosure>
          </article>
          <div
            v-if="explorationMatches && explorationMatches.matches.length"
            class="comparison-handoff"
          >
            <p>
              選 1–4 門規劃，或 2–4 門比較。已選
              {{ comparisonSelection.length }} / 4 門。
            </p>
            <Button
              data-variant="secondary"
              type="button"
              :disabled="comparisonSelection.length < 2 || !handoffGoal.trim()"
              @click="emit('compareCourses', [...comparisonSelection], handoffGoal.trim())"
            >
              比較已選課程
            </Button>
            <Button
              data-variant="secondary"
              type="button"
              :disabled="comparisonSelection.length < 1 || !handoffGoal.trim()"
              @click="emit('addCourses', [...comparisonSelection], handoffGoal.trim())"
            >
              {{
                comparisonSelection.length
                  ? "帶 " + comparisonSelection.length + " 門去試排"
                  : "先選擇想試排的課"
              }}
            </Button>
          </div>
        </div>
        <p v-else-if="!explorationLoading && !explorationError && !pendingMemoryProposal">
          {{
            autoRun
              ? "說說想學什麼，符合的課程與課綱證據會列在這裡。"
              : "送出想法後，符合的課程與課綱證據會列在這裡。"
          }}
        </p>
      </section>

      <section class="advisor-memory" aria-labelledby="advisor-memory-heading">
        <div class="advisor-memory-header">
          <div>
            <h3 id="advisor-memory-heading">已確認的課程興趣</h3>
          </div>
          <Button
            data-variant="secondary"
            type="button"
            :disabled="agentMemoryLoading || memoryDecisionLoading"
            @click="refreshAgentMemory"
          >
            {{ agentMemoryLoading ? "正在讀取…" : "重新讀取" }}
          </Button>
        </div>
        <p class="field-hint">
          顧問會依這些興趣推薦和排序課程。想更正或撤回，直接在對話裡告訴顧問。
        </p>
        <p
          v-if="agentMemoryError"
          role="alert"
          data-slot="alert"
          data-variant="destructive"
          class="memory-error"
        >
          {{ agentMemoryError }}
        </p>
        <p v-if="memoryInterpretLoading" role="status">
          Agent 正在判讀記憶意圖；課程探索會獨立完成。
        </p>
        <p v-if="memoryActionNotice" role="status" class="memory-notice">
          {{ memoryActionNotice }}
        </p>
        <p
          v-if="memoryActionError"
          role="alert"
          data-slot="alert"
          data-variant="destructive"
          class="memory-error"
        >
          {{ memoryActionError }}
        </p>
        <dl v-if="agentMemory" class="advisor-memory-record">
          <div class="current-interest">
            <dt class="sr-only">目前偏好</dt>
            <dd>
              <ul v-if="agentMemory.interests?.length" class="memory-interest-list">
                <li v-for="item in agentMemory.interests" :key="item.id">{{ item.value }}</li>
              </ul>
              <template v-else>{{ agentMemory.interest || "尚未保存課程興趣" }}</template>
            </dd>
          </div>
          <div v-if="displayMode.developerMode && agentMemory.memory">
            <dt>記憶資料</dt>
            <dd>
              <UiDisclosure class="memory-metadata" summary="查看來源與版本">
                <p>
                  {{ agentMemory.memory.type }} ·
                  {{
                    agentMemory.memory.source === "agent_confirmed" ? "Agent 核准保存" : "偏好設定"
                  }}
                  · {{ agentMemory.memory.owner }} · v{{ agentMemory.memory.version }} ·
                  {{ agentMemory.memory.expires_at ?? "無自動期限" }}
                </p>
              </UiDisclosure>
            </dd>
          </div>
        </dl>
        <p v-else-if="agentMemoryLoading" role="status">
          <span data-slot="spinner" data-size="sm" aria-hidden="true"
            ><span data-slot="spinner-ring"></span></span
          >Agent 正在讀取已確認的興趣…
        </p>

        <Transition name="memory-decision">
          <div
            v-if="pendingMemoryProposal"
            class="memory-proposal"
            role="group"
            aria-labelledby="memory-proposal-heading"
          >
            <p class="proposal-status">等待你的決定 · 批准前不會更動記憶</p>
            <h4 id="memory-proposal-heading" tabindex="-1">
              {{
                pendingMemoryProposal.action === "revoke"
                  ? "撤回偏好提案"
                  : pendingMemoryProposal.action === "update"
                    ? "更正偏好提案"
                    : "新增偏好提案"
              }}
            </h4>
            <p>{{ pendingMemoryProposal.message }}</p>
            <p v-if="pendingMemoryProposal.target_id">
              本次針對：{{
                pendingMemoryProposal.interests?.find(
                  (item) => item.id === pendingMemoryProposal?.target_id,
                )?.value || "既有興趣"
              }}
            </p>
            <dl class="advisor-memory-record">
              <div>
                <dt>變更前</dt>
                <dd>{{ pendingMemoryProposal.interest || "尚無偏好" }}</dd>
              </div>
              <div>
                <dt>批准後</dt>
                <dd>
                  {{
                    pendingMemoryProposal.candidate_interests
                      ? pendingMemoryProposal.candidate_interests
                          .map((item) => item.value)
                          .join("、") || "沒有已保存興趣"
                      : pendingMemoryProposal.candidate_interest || "沒有已保存興趣"
                  }}
                </dd>
              </div>
              <div v-if="pendingMemoryProposal.expires_at">
                <dt>提案期限</dt>
                <dd>{{ formatProposalExpiry(pendingMemoryProposal.expires_at) }}</dd>
              </div>
              <div v-if="displayMode.developerMode">
                <dt>Dev · 基準版本與動作</dt>
                <dd>v{{ pendingMemoryProposal.version }} · {{ pendingMemoryProposal.action }}</dd>
              </div>
            </dl>
            <div class="memory-proposal-actions">
              <Button
                data-variant="primary"
                type="button"
                :disabled="memoryDecisionLoading"
                @click="decideMemoryProposal(true)"
              >
                {{
                  memoryDecisionLoading
                    ? "處理中…"
                    : pendingMemoryProposal.action === "revoke"
                      ? "批准並刪除記憶"
                      : pendingMemoryProposal.action === "update"
                        ? "批准並更新記憶"
                        : "批准並新增記憶"
                }}
              </Button>
              <Button
                data-variant="secondary"
                type="button"
                :disabled="memoryDecisionLoading"
                @click="decideMemoryProposal(false)"
              >
                拒絕提案
              </Button>
            </div>
          </div>
        </Transition>
      </section>
      <StudyTaskBoard
        :courses="courses"
        :handoff="taskHandoff"
        :suggestion="actionDraft"
        @handoff-consumed="taskHandoff = null"
        @resume="emit('focusAgent', $event)"
      />
    </template>
  </div>
</template>

<style scoped>
.goal-sheet {
  padding: 1rem 1.2rem;
  margin-block: 0.75rem;
  border-inline-start: 3px solid currentColor;
  background: color-mix(in srgb, currentColor 4%, transparent);
}
.goal-sheet textarea {
  width: 100%;
  line-height: 1.6;
}

.planning-preview {
  color: var(--ink);
  font-family: var(--font-body);
  font-size: var(--text-md);
  max-width: none;
}

.preview-graduation .intro {
  max-width: 72ch;
}
.graduation-tabs {
  margin-top: 24px;
}
.credit-areas {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 9.5rem), 1fr));
  gap: 16px 24px;
  margin: 20px 0 0;
  padding: 16px 0;
  border-block: 1px solid var(--rule);
}
.credit-areas > div {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.credit-areas dt {
  color: var(--muted);
  font-size: var(--text-sm);
}
.credit-areas dd {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 8px;
  margin: 0;
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}
.credit-areas dd strong {
  font: 700 var(--text-lg) / var(--leading-tight) var(--font-data);
}
.credit-areas .credit-left {
  margin-left: auto;
  color: var(--muted);
}
.credit-areas .credit-left[data-done] {
  color: var(--success);
}
.credit-areas .ui-meter {
  --meter-height: 6px;
}
.graduation-tabs [data-slot="tabs-list"] {
  width: fit-content;
  margin-bottom: 8px;
}
.graduation-tabs [data-slot="tabs-tab"] {
  min-height: 32px;
  padding: 4px 14px;
  font-size: var(--text-sm);
}
.graduation-tabs [data-slot="tabs-tab"]:not([data-selected]) {
  color: var(--muted);
}
.graduation-tabs [data-slot="tabs-panel"]:focus-visible {
  outline: none;
}
.preview-graduation :deep([id]) {
  scroll-margin-top: 100px;
}
.planning-preview section + section {
  margin-top: 36px;
}
.student-record-group + .student-record-group {
  margin-top: 24px;
}
.student-record-group h4 {
  margin: 16px 0 8px;
  font-size: var(--text-md);
}
.student-record-table-scroll {
  overflow-x: auto;
}
.student-record-table-scroll table {
  width: 100%;
  border-collapse: collapse;
}
.student-record-table-scroll th,
.student-record-table-scroll td {
  padding: 8px 12px;
  border-bottom: 1px solid var(--rule);
  text-align: left;
}
.student-record-table-scroll th:last-child,
.student-record-table-scroll td:last-child {
  width: 6rem;
  text-align: right;
}
.planning-preview h2,
.planning-preview h3 {
  font-family: var(--font-title);
  line-height: var(--leading-tight);
  margin: 0 0 12px;
  color: var(--ink);
}
.planning-preview h2 {
  font-size: var(--text-2xl);
  letter-spacing: -0.02em;
}
.preview-advisor #advisor-heading {
  word-break: keep-all;
  text-wrap: balance;
  font-family: var(--font-editorial);
  font-weight: 700;
}
.planning-preview h3 {
  font-size: var(--text-lg);
}
.planning-preview p {
  max-width: 72ch;
  margin: 0;
  line-height: var(--leading-body);
}
.planning-preview p + p {
  margin-top: 12px;
}
.planning-preview .intro {
  color: var(--muted);
  margin-bottom: 24px;
}
.advisor-example {
  display: block;
  margin-top: 4px;
  color: var(--ink);
}
.planning-preview .form-note {
  color: var(--muted);
  margin-bottom: 16px;
}
.planning-preview a {
  color: var(--accent);
  text-underline-offset: 3px;
}
@media (hover: hover) and (pointer: fine) {
  .planning-preview a:hover {
    text-decoration-thickness: 2px;
  }
}
.planning-preview :is(a, button, input, textarea):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.planning-preview button {
  font: inherit;
  cursor: pointer;
  transition:
    background-color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out),
    scale 160ms var(--ease-out);
}
.planning-preview button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.planning-preview [data-variant="primary"] {
  margin-left: 0;
}
.planning-preview [data-variant="secondary"] {
  margin-top: 12px;
}

.preview-overview {
  max-width: 1180px;
  margin: 8px auto 0;
}
.preview-overview section + section {
  margin-top: 24px;
}
.overview-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 16px 24px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--surface);
}
.overview-hero-copy {
  min-width: 0;
}
.planning-preview .overview-hero h2 {
  margin: 0 0 6px;
  font-family: var(--font-editorial);
  font-weight: 700;
  font-size: clamp(1.375rem, 2vw, 1.75rem);
  line-height: var(--leading-tight);
  letter-spacing: -0.02em;
}
.overview-hero-copy > p {
  max-width: 72ch;
  font-size: var(--text-md);
  color: var(--muted);
}
.overview-agent-result {
  grid-column: 1 / -1;
  padding-top: 14px;
  border-top: 1px solid var(--rule);
}
.overview-agent-result:not(:empty) {
  animation: overview-result 180ms var(--ease-out);
}
@keyframes overview-result {
  from {
    opacity: 0.55;
  }
}
.overview-agent-result [data-variant="secondary"] + [data-variant="secondary"] {
  margin-left: 8px;
}
.overview-status {
  color: var(--muted);
  font-size: var(--text-sm);
}

.metric-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 0;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  corner-shape: superellipse(1.5);
  background: var(--surface);
}
.metric-strip div {
  padding: 16px 16px;
}
.metric-strip div + div {
  border-left: 1px solid var(--rule);
}
.metric-strip div:nth-child(3n + 1) {
  border-left: 0;
}
.metric-strip div:nth-child(n + 4) {
  border-top: 1px solid var(--rule);
}
.metric-strip dt {
  color: var(--muted);
  font-size: var(--text-sm);
}
.metric-strip dd {
  margin: 4px 0 0;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.split-section {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 32px;
}
.preview-form {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}
.advisor-waiting,
.advisor-follow-up {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
}
.advisor-waiting p {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
.advisor-follow-up {
  margin-top: 12px;
}
.advisor-follow-up input {
  flex: 1 1 16rem;
  min-width: 0;
  min-height: 44px;
  box-sizing: border-box;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  padding: 10px 12px;
  font: inherit;
}
.advisor-follow-up input::placeholder {
  color: var(--muted);
}
.preview-form label,
.preview-form legend {
  font-weight: 700;
}
.preview-form input[type="text"],
.preview-form :deep(textarea) {
  box-sizing: border-box;
  width: 100%;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  padding: 10px 12px;
  font: inherit;
}
.preview-form input[type="text"] {
  max-width: 16rem;
  min-height: 44px;
}
.preview-form :deep(textarea) {
  min-height: 104px;
}
.preview-form input::placeholder,
.preview-form :deep(textarea::placeholder) {
  color: var(--muted);
}
.preview-form .field-hint {
  margin: -4px 0 12px;
  color: var(--muted);
  font-size: var(--text-sm);
}
.preview-form [aria-invalid="true"] {
  border-color: var(--accent);
}
.preview-result {
  border-left: 1px solid var(--rule);
  padding-left: 24px;
  align-self: start;
}
.preview-result p + p,
.advisor-result p + p {
  margin-top: 12px;
}
.preview-complete {
  animation: preview-confirm var(--dur-fast) var(--ease-out);
}
@keyframes preview-confirm {
  from {
    opacity: 0.65;
  }
}
.verbatim {
  display: block;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  margin-top: 4px;
}
.readiness ul {
  list-style: none;
  padding: 0;
  margin: 0;
  border-top: 1px solid var(--rule);
}
.readiness li {
  display: grid;
  grid-template-columns: 11rem minmax(0, 1fr);
  gap: 16px;
  padding: 14px 0;
  border-bottom: 1px solid var(--rule);
}
.readiness li span,
.scope-note {
  color: var(--muted);
}
.readiness .scope-note {
  margin-top: 16px;
}
.record-readiness {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  margin: 16px 0 0;
  padding: 12px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  color: var(--muted);
  font-size: var(--text-sm);
}
/* The loading line holds the height of the pending-records notice that usually replaces it. */
.record-readiness[role="status"] {
  min-height: 5.625rem;
}
.record-readiness p,
.record-readiness [data-variant]:not(#v) {
  margin: 0;
}
.record-readiness[data-state="pending"] strong {
  color: var(--warning);
}
.record-readiness[data-state="error"] {
  color: var(--query-error);
}
.topic-clear {
  margin-top: 8px;
}
.comparison-choice {
  display: flex;
  align-items: center;
  gap: 8px;
  width: fit-content;
  min-height: 44px;
  font-size: var(--text-sm);
  color: var(--accent);
}
.comparison-choice :deep([data-slot="checkbox"]) {
  display: inline-grid;
  place-items: center;
  width: 18px;
  height: 18px;
  min-height: 18px;
  padding: 0;
  border: 1px solid var(--accent);
  border-radius: 4px;
  background: var(--surface);
  color: var(--action-ink);
  font-size: var(--text-xs);
}
.comparison-choice :deep([data-slot="checkbox"][data-checked]) {
  background: var(--accent);
}
.comparison-handoff {
  margin-top: 20px;
  padding-block: 16px;
  border-block: 1px solid var(--rule);
}
.comparison-handoff p {
  margin-bottom: 12px;
}
.comparison-handoff label {
  display: block;
  margin-bottom: 8px;
  font-weight: 700;
}
.comparison-handoff textarea {
  box-sizing: border-box;
  width: 100%;
  max-width: 72ch;
  min-height: 72px;
  padding: 10px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  resize: none;
}
.comparison-handoff [data-variant="secondary"] + [data-variant="secondary"] {
  margin-left: 8px;
}
.advisor-conversation-header {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.advisor-conversation-header > button {
  flex: none;
  white-space: nowrap;
}
.advisor-conversation {
  padding-block: 16px;
  border-top: 1px solid var(--rule);
  color: var(--muted);
  font-size: var(--text-sm);
}
.advisor-conversation h3 {
  margin: 0;
  color: var(--ink);
  font-size: var(--text-lg);
}
.advisor-conversation ol {
  padding-left: 24px;
}
.advisor-conversation li {
  margin-top: 12px;
}
.advisor-conversation p {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  max-width: 72ch;
  color: var(--ink);
  font-size: var(--text-md);
  line-height: var(--leading-body);
}
.advisor-result-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  margin-top: 16px;
}
.advisor-result-controls p {
  flex-basis: 100%;
  color: var(--muted);
  font-size: var(--text-sm);
}
.advisor-excluded {
  margin-top: 16px;
}
.advisor-excluded [data-variant="secondary"] {
  margin: 8px 8px 0 0;
}
.advisor-agent-link [data-variant="quiet"]:not(#v) {
  margin-inline-start: -8px;
}
.memory-interest-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
  white-space: normal;
}
.memory-interest-list li {
  padding: 4px 12px;
  border-radius: var(--radius-pill);
  background: var(--accent-soft);
  color: var(--ink);
  font-size: var(--text-sm);
}
.advisor-form {
  max-width: 72ch;
}
.advisor-form fieldset {
  border: 0;
  padding: 0;
  margin: 0 0 8px;
  min-width: 0;
}
.advisor-form legend {
  margin-bottom: 10px;
}
.advisor-form fieldset > .field-hint {
  margin: -4px 0 10px;
}
.advisor-areas ul {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
}
.advisor-areas p {
  margin: 4px 0 0;
  color: var(--muted);
}
.topic-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.topic-options label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 8px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  font-weight: 400;
  cursor: pointer;
  transition:
    background-color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out);
}
.topic-options label:has([data-checked]) {
  background: var(--accent-soft);
  border-color: var(--accent);
}
.topic-options label:has([data-slot="radio"]:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.topic-options label :deep([data-slot="radio"]) {
  display: inline-grid;
  place-items: center;
  width: 18px;
  height: 18px;
  min-height: 18px;
  padding: 0;
  border: 1px solid var(--accent);
  border-radius: 50%;
  background: var(--surface);
  color: var(--action-ink);
}
.topic-options label :deep([data-slot="radio"][data-checked]) {
  background: var(--accent);
}
.topic-options label :deep([data-slot="radio-indicator"]) {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}
.advisor-result {
  border-top: 1px solid var(--rule);
  padding-top: 24px;
}
.advisor-result a {
  display: inline-block;
  margin-top: 8px;
  font-weight: 700;
}
.advisor-result > h3 {
  margin-bottom: 16px;
}
.advisor-dev-details {
  margin: 16px 0;
  padding: 14px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
}
.advisor-dev-details :deep(.ui-disclosure-trigger) {
  cursor: pointer;
  font-weight: 700;
}
.advisor-dev-details dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 10px 16px;
  margin: 14px 0 0;
}
.advisor-dev-details dt {
  color: var(--muted);
}
.advisor-dev-details dd {
  margin: 0;
}
.advisor-memory {
  margin-top: 16px;
  padding: 20px 0 0;
  border-top: 1px solid var(--rule);
}
.advisor-memory-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.advisor-memory-header h3 {
  margin: 0;
  font: 700 var(--text-xl)/var(--leading-tight) var(--font-title);
}
.advisor-memory > .field-hint {
  max-width: 76ch;
  margin: 12px 0 16px;
  color: var(--muted);
  font-size: var(--text-sm);
  line-height: var(--leading-body);
}
.advisor-memory-record {
  display: grid;
  gap: 12px;
  margin: 0;
}
.advisor-memory-record > div {
  display: grid;
  grid-template-columns: minmax(100px, 0.3fr) minmax(0, 1fr);
  gap: 12px;
}
.advisor-memory-record dt {
  color: var(--muted);
  font-size: var(--text-sm);
}
.advisor-memory-record dd {
  min-width: 0;
  margin: 0;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
.memory-proposal {
  margin-top: 20px;
  padding: 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--warning-soft);
}
.memory-proposal h4 {
  margin: 0 0 8px;
  font: 700 var(--text-lg)/var(--leading-tight) var(--font-title);
}
.memory-proposal > p {
  margin: 0 0 16px;
}
.memory-proposal .advisor-memory-record {
  margin-top: 16px;
  padding-block: 12px;
  border-block: 1px solid var(--rule);
}
.memory-proposal-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 16px;
}
.memory-proposal-actions button,
.advisor-memory-header button {
  min-height: var(--control-height);
}
.memory-error {
  color: var(--query-error);
}
.memory-ranking-note {
  padding: 10px 12px;
  border: 1px solid var(--rule);
  background: var(--accent-soft);
}
.exploration-input-summary,
.interest-evidence {
  color: var(--muted);
  font-size: var(--text-sm);
}
.exploration-input-summary :deep(.ui-disclosure-trigger),
.interest-evidence :deep(.ui-disclosure-trigger) {
  width: fit-content;
  min-height: 44px;
  padding: 12px 0;
  cursor: pointer;
}
.exploration-input-summary :deep(.ui-disclosure-trigger):focus-visible,
.interest-evidence :deep(.ui-disclosure-trigger):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.exploration-input-summary .verbatim {
  max-width: 72ch;
  margin: 0 0 14px;
  padding: 12px;
  border-radius: var(--radius-sm);
  background: var(--accent-soft);
  color: var(--ink);
}
.interest-match {
  padding: 20px 0;
  border-bottom: 1px solid var(--rule);
}
.interest-match:first-of-type {
  margin-top: 16px;
  border-top: 1px solid var(--rule);
}
.interest-match h4 {
  margin: 0 0 4px;
  font: 700 var(--text-lg)/var(--leading-tight) var(--font-title);
}
.interest-match .interest-meta {
  color: var(--muted);
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}
.interest-match p:has(strong) {
  margin-top: 12px;
  font-size: var(--text-sm);
}
.interest-evidence {
  margin-top: 8px;
}
.interest-evidence ul {
  max-width: 72ch;
  margin: 0;
  padding: 0 0 0 16px;
  line-height: var(--leading-body);
}
.interest-evidence li + li {
  margin-top: 10px;
}
.interest-evidence small {
  color: var(--muted);
}

.advisor-submit-row {
  width: 100%;
  margin-top: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
}
.advisor-submit-row > [data-variant="primary"] {
  flex: 0 0 auto;
  align-self: flex-start;
  margin-top: 0;
}
.advisor-submit-row .exploration-mode {
  min-width: 0;
}
.advisor-submit-row .field-hint {
  max-width: 56ch;
  margin: 8px 0 0;
}
.advisor-privacy {
  width: 100%;
  color: var(--muted);
  font-size: var(--text-xs);
  border-top: 1px solid var(--rule);
  padding-top: 12px;
}
.advisor-privacy :deep(.ui-disclosure-trigger),
.memory-metadata :deep(.ui-disclosure-trigger) {
  cursor: pointer;
  width: fit-content;
  text-underline-offset: 4px;
}
.advisor-privacy p {
  max-width: 70ch;
  margin: 8px 0 0;
}
.memory-metadata {
  font-size: var(--text-xs);
  color: var(--muted);
}
.memory-metadata p {
  margin: 8px 0 0;
}
.memory-proposal .proposal-status {
  color: var(--warning);
  font-size: var(--text-xs);
  font-weight: 700;
  margin: 0 0 12px;
}
.memory-proposal h4 {
  font-size: var(--text-xl);
}
.memory-proposal .advisor-memory-record dd {
  font-weight: 700;
}
.memory-proposal .advisor-memory-record > div {
  padding-block: 4px;
}
.memory-decision-enter-active {
  transition:
    opacity 180ms var(--ease-out),
    clip-path 220ms var(--ease-out);
}
.memory-decision-enter-from {
  opacity: 0;
  clip-path: inset(0 0 12% 0);
}
.memory-decision-enter-to {
  opacity: 1;
  clip-path: inset(0);
}
.preview-advisor :is(textarea, input) {
  caret-color: var(--accent);
}
.preview-advisor ::selection {
  background: var(--accent-soft);
  color: var(--ink);
}
@media (prefers-reduced-motion: reduce) {
  .memory-decision-enter-active {
    transition: none;
  }
}

@media (min-width: 961px) {
  .preview-graduation .split-section {
    max-width: 960px;
    margin: 24px 0 0;
    padding: 28px;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: var(--radius-md);
    corner-shape: superellipse(1.5);
  }
  .preview-graduation .readiness {
    max-width: 960px;
    margin: 28px 0 0;
  }
  .preview-advisor .advisor-form {
    max-width: none;
    padding: 24px;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: var(--radius-sm);
    corner-shape: superellipse(1.5);
  }
}

@media (max-width: 900px) {
  .overview-hero {
    align-items: flex-start;
    flex-direction: column;
  }
}

@media (max-width: 700px) {
  .preview-overview {
    margin-top: 0;
  }
  .preview-overview section + section {
    margin-top: 28px;
  }
  .advisor-memory-header {
    align-items: flex-start;
  }
  .advisor-memory-record > div {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }
  .memory-proposal-actions {
    flex-direction: column;
  }
  .memory-proposal-actions button {
    width: 100%;
  }
}

@media (max-width: 700px) {
  .planning-preview section + section {
    margin-top: 28px;
  }
  .metric-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .metric-strip div:nth-child(odd) {
    border-left: 0;
  }
  .metric-strip div:nth-child(even) {
    border-left: 1px solid var(--rule);
  }
  .metric-strip div:nth-child(n + 3) {
    border-top: 1px solid var(--rule);
  }
  .split-section {
    grid-template-columns: 1fr;
    gap: 20px;
  }
  .preview-result {
    border-left: 0;
    border-top: 1px solid var(--rule);
    padding: 20px 0 0;
  }
  .readiness li {
    grid-template-columns: 1fr;
    gap: 2px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .preview-complete {
    animation: none;
  }
  .overview-agent-result:not(:empty) {
    animation: none;
  }
  .topic-options label,
  .planning-preview button {
    transition: none;
  }
}
.dev-evaluation,
.advisor-test-tools {
  margin-block: 24px;
  padding: 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
}
.dev-evaluation > :deep(.ui-disclosure-trigger),
.advisor-test-tools > :deep(.ui-disclosure-trigger) {
  cursor: pointer;
  font-weight: 700;
}
.dev-evaluation:not([data-open]) {
  background: transparent;
}
.advisor-memory-record .current-interest {
  display: block;
}
.advisor-conversation-header .intro {
  margin: 0;
}
.advisor-agent-link {
  margin: 8px 0;
}
.notes-entry {
  display: flex;
  align-items: baseline;
  gap: 16px;
  margin: 24px 0 8px;
  flex-wrap: wrap;
  color: var(--muted);
  font-size: var(--text-sm);
}
.notes-entry a {
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--accent);
}
</style>
