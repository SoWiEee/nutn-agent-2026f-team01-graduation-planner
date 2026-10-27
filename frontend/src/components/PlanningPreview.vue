<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { findInterestMatches, routeAgentRequest } from "../api";
import type {
  AgentRouteChoice,
  AgentRouteResponse,
  Course,
  InterestMatchesResponse,
  StudentRecordsResponse,
} from "../types";
import { usePreferencesStore } from "../stores/preferences";
import GeminiModeSwitch from "./GeminiModeSwitch.vue";
import ExpandableTextarea from "./ExpandableTextarea.vue";
import RecordManager from "./RecordManager.vue";
import UserPreferences from "./UserPreferences.vue";
import GraduationGaps from "./GraduationGaps.vue";

const props = defineProps<{
  page: "overview" | "graduation" | "advisor";
  courses: Course[];
  loading: boolean;
  error: string;
  studentRecords: StudentRecordsResponse | null;
  studentRecordsLoading: boolean;
  studentRecordsError: string;
  initialExploration?: string;
}>();

const emit = defineEmits<{
  retry: [];
  recordsChanged: [];
  addCourse: [courseID: string];
  routeAgent: [
    handoff: { choice: AgentRouteChoice; question: string; course?: string; courses?: string[] },
  ];
}>();

const preferencesStore = usePreferencesStore();
const recordRevision = ref(0);
const savedInterestError = ref("");
const savedInterestNotice = ref("");
function recordsChanged() {
  recordRevision.value += 1;
  emit("recordsChanged");
}
async function seedSavedInterest() {
  savedInterestError.value = "";
  savedInterestNotice.value = "";
  try {
    await preferencesStore.load();
    explorationText.value = preferencesStore.preferences?.interest ?? "";
    topic.value = "interest";
  } catch (cause) {
    savedInterestError.value = cause instanceof Error ? cause.message : "無法載入已保存的興趣。";
  }
}

async function rememberInterest() {
  const interest = explorationText.value.trim();
  if (topic.value !== "interest" || !interest || preferencesStore.loading) return;
  savedInterestError.value = "";
  savedInterestNotice.value = "";
  try {
    await preferencesStore.saveInterest(interest);
    savedInterestNotice.value = "已保存為日後探索偏好；可在「畢業進度」的規劃偏好中修改或清除。";
  } catch (cause) {
    savedInterestError.value = cause instanceof Error ? cause.message : "無法保存這項探索偏好。";
  }
}

const topics = [
  { value: "interest", label: "興趣" },
  { value: "skills", label: "想培養的能力" },
  { value: "coursecomparison", label: "課程內容" },
] as const;
type Topic = (typeof topics)[number]["value"];
const topic = ref<Topic | "">("");
const explorationText = ref("");
const explorationSummary = ref<{ topic: string; text: string } | null>(null);
const explorationMatches = ref<InterestMatchesResponse | null>(null);
const explorationLoading = ref(false);
const explorationError = ref("");
const geminiInterestEnabled = ref(false);
const agentQuestion = ref("");
const agentRoute = ref<AgentRouteResponse | null>(null);
const agentRouteLoading = ref(false);
const agentRouteError = ref("");
const pendingExploration = ref("");
const canSummarize = computed(
  () => Boolean(topic.value && explorationText.value.trim()) && explorationText.value.length <= 500,
);
watch([topic, explorationText], () => {
  savedInterestError.value = "";
  savedInterestNotice.value = "";
});

watch(
  () => props.initialExploration,
  (value) => {
    if (!value) return;
    if (explorationLoading.value || explorationSummary.value) pendingExploration.value = value;
    else applyExploration(value);
  },
);

function applyExploration(value: string) {
  topic.value = "interest";
  explorationText.value = value;
  explorationMatches.value = null;
  explorationSummary.value = null;
  explorationError.value = "";
}

function usePendingExploration() {
  if (!pendingExploration.value || explorationLoading.value) return;
  applyExploration(pendingExploration.value);
  pendingExploration.value = "";
  void nextTick(() => document.getElementById("exploration-text")?.focus());
}

async function routeOverviewQuestion() {
  if (!agentQuestion.value.trim() || agentRouteLoading.value) return;
  agentRouteLoading.value = true;
  agentRouteError.value = "";
  agentRoute.value = null;
  try {
    agentRoute.value = await routeAgentRequest(agentQuestion.value.trim());
  } catch (cause) {
    agentRouteError.value = cause instanceof Error ? cause.message : "無法判斷需求，請稍後再試。";
  } finally {
    agentRouteLoading.value = false;
  }
}

function continueAgentRoute(choice: AgentRouteChoice) {
  emit("routeAgent", {
    choice,
    question: agentQuestion.value.trim(),
    course: agentRoute.value?.course?.course_id,
    courses: agentRoute.value?.courses?.map((course) => course.course_id),
  });
}

async function summarizeExploration() {
  if (!canSummarize.value || explorationLoading.value) return;
  explorationSummary.value = {
    topic: topics.find((item) => item.value === topic.value)?.label || "",
    text: explorationText.value,
  };
  explorationLoading.value = true;
  explorationError.value = "";
  explorationMatches.value = null;
  try {
    explorationMatches.value = await findInterestMatches(
      explorationText.value.trim(),
      geminiInterestEnabled.value ? "gemini_enterprise" : "offline",
    );
  } catch (error) {
    explorationError.value = error instanceof Error ? error.message : "課程比對暫時無法載入。";
  } finally {
    explorationLoading.value = false;
  }
}
</script>

<template>
  <div class="planning-preview" :class="`preview-${page}`">
    <template v-if="page === 'overview'">
      <section class="overview-hero" aria-labelledby="overview-guide-heading">
        <div class="overview-hero-copy">
          <h2 id="overview-guide-heading">整理畢業要求，<br />安排未來學期。</h2>
          <p>對照你提供的修課進度，參考課程與興趣，整理有根據的候選學期計畫。</p>
          <RouterLink class="overview-primary" to="/graduation">
            整理畢業進度 <span aria-hidden="true">↗</span>
          </RouterLink>
        </div>
        <div class="overview-planning" aria-labelledby="overview-planning-heading">
          <h3 id="overview-planning-heading">從現在，到下一學期</h3>
          <dl class="overview-planning-inputs">
            <div>
              <dt>畢業要求</dt>
              <dd>已整理的 112 入學規則</dd>
            </div>
            <div>
              <dt>目前進度</dt>
              <dd>你提供的修課狀態</dd>
            </div>
            <div>
              <dt>課程與興趣</dt>
              <dd>課綱、歷年開課與你的選擇</dd>
            </div>
          </dl>
          <p class="overview-planning-result">形成供你確認的候選學期計畫</p>
          <p class="overview-planning-note">未對照的要求會保留待確認；這不是正式畢業資格認定。</p>
        </div>
      </section>
      <section class="overview-agent" aria-labelledby="overview-agent-heading">
        <div>
          <h3 id="overview-agent-heading">用一句話開始</h3>
          <p>
            Agent 會先在本機判斷需求，再帶你進入對應流程；這一步不呼叫 Gemini，也不讀取修課紀錄。
          </p>
        </div>
        <form @submit.prevent="routeOverviewQuestion">
          <label for="overview-agent-question">你想處理什麼？</label>
          <ExpandableTextarea
            id="overview-agent-question"
            v-model="agentQuestion"
            label="Agent 導覽需求"
            :maxlength="500"
            :rows="2"
            :disabled="agentRouteLoading"
            required
            placeholder="例如：我已修的課，還有哪些畢業要求要確認？"
          />
          <button
            class="primary-button"
            type="submit"
            :disabled="agentRouteLoading || !agentQuestion.trim()"
          >
            {{ agentRouteLoading ? "正在判斷需求…" : "找出下一步" }}
          </button>
        </form>
        <p v-if="agentRouteError" role="alert">{{ agentRouteError }}</p>
        <div v-if="agentRoute" class="overview-agent-result" role="status" aria-live="polite">
          <p>{{ agentRoute.message }}</p>
          <p class="agent-route-trace">
            流程：{{ agentRoute.trace.phase }} · 結果：{{ agentRoute.trace.result }} ·
            {{
              agentRoute.trace.stop_origin === "router"
                ? "停止於路由，等待你選擇"
                : "等待你確認前往功能頁"
            }}
          </p>
          <button
            v-for="choice in agentRoute.status === 'routed'
              ? [agentRoute.choice!]
              : agentRoute.choices"
            :key="choice.intent"
            class="secondary-button"
            type="button"
            @click="continueAgentRoute(choice)"
          >
            {{ agentRoute.status === "routed" ? `前往${choice.label}` : `選擇${choice.label}` }}
          </button>
        </div>
      </section>
      <section class="overview-routes" aria-labelledby="overview-routes-heading">
        <div class="overview-routes-heading">
          <h3 id="overview-routes-heading">用這些工具繼續規劃</h3>
          <p>從課程資料到候選學期安排。</p>
        </div>
        <ul class="overview-route-list">
          <li>
            <RouterLink to="/courses"
              ><strong>比較系上課程</strong><span>查看已收錄課綱、學分與來源，並排比較課程。</span
              ><span aria-hidden="true">↗</span></RouterLink
            >
          </li>
          <li>
            <RouterLink to="/advisor"
              ><strong>探索課程方向</strong
              ><span>以興趣文字比對已收錄課綱，查看有來源的候選課程。</span
              ><span aria-hidden="true">↗</span></RouterLink
            >
          </li>
          <li>
            <RouterLink to="/plan"
              ><strong>安排候選學期</strong><span>依規則與歷年開課整理候選，標出待確認項目。</span
              ><span aria-hidden="true">↗</span></RouterLink
            >
          </li>
        </ul>
      </section>
      <section class="overview-status" aria-labelledby="overview-status-heading">
        <h3 id="overview-status-heading">關於目前的資料</h3>
        <p v-if="loading" role="status">正在載入課程資料…</p>
        <div v-else-if="error" role="alert">
          <p>課程資料載入失敗：{{ error }}</p>
          <button class="secondary-button" type="button" @click="emit('retry')">
            重新載入課程
          </button>
        </div>
        <p v-else>112 入學規則只支援部分對照；修課狀態須由你提供，未涵蓋的要求仍需自行確認。</p>
      </section>
    </template>

    <template v-else-if="page === 'graduation'">
      <section aria-labelledby="graduation-heading">
        <h2 id="graduation-heading">核對修課進度</h2>
        <p class="intro">
          先匯入並確認修課紀錄，再依 112 學年度部分規則查看待確認項目。這不是官方畢業資格認定。
        </p>
      </section>
      <nav class="graduation-sections" aria-label="畢業進度頁內導覽">
        <a href="#gaps-heading">待確認要求</a>
        <a href="#record-manager-heading">修課紀錄</a>
        <a href="#preferences-heading">規劃偏好</a>
      </nav>
      <GraduationGaps
        :refresh-key="recordRevision"
        :courses="courses"
        @add-course="emit('addCourse', $event)"
      />
      <RecordManager @records-changed="recordsChanged" />
      <UserPreferences @changed="recordRevision += 1" />
    </template>

    <template v-else>
      <section aria-labelledby="advisor-heading">
        <h2 id="advisor-heading">整理你的探索條件</h2>
        <p class="intro">
          以本機詞彙比對已收錄課綱，列出有文字證據的課程。可選擇用 Gemini
          排序；不會附帶修課紀錄或成績，也不保存探索內容。
        </p>
        <div v-if="pendingExploration" class="overview-agent-result" role="status">
          <p>總覽帶入了新的探索需求；目前的探索結果先保留。</p>
          <button
            class="secondary-button"
            type="button"
            :disabled="explorationLoading"
            @click="usePendingExploration"
          >
            改用新需求
          </button>
        </div>
        <form class="preview-form advisor-form" @submit.prevent="summarizeExploration">
          <fieldset>
            <legend>想從哪個主題開始？</legend>
            <div class="topic-options">
              <label v-for="item in topics" :key="item.value">
                <input
                  v-model="topic"
                  type="radio"
                  name="exploration-topic"
                  :value="item.value"
                  required
                />
                <span>{{ item.label }}</span>
              </label>
            </div>
          </fieldset>
          <button
            class="secondary-button"
            type="button"
            :disabled="explorationLoading"
            @click="seedSavedInterest"
          >
            載入已保存的興趣
          </button>
          <label for="exploration-text">你的想法</label>
          <ExpandableTextarea
            id="exploration-text"
            v-model="explorationText"
            label="你的想法"
            :maxlength="500"
            :rows="5"
            required
            aria-describedby="exploration-hint"
            placeholder="例如：想比較兩門課的內容與評量方式"
          />
          <p id="exploration-hint" class="field-hint">
            {{ explorationText.length }} / 500 字 · 僅在本頁暫存，重新整理後清除
          </p>
          <div v-if="topic === 'interest' && explorationText.trim()" class="interest-memory">
            <button
              class="secondary-button"
              type="button"
              :disabled="preferencesStore.loading || explorationLoading"
              @click="rememberInterest"
            >
              {{ preferencesStore.loading ? "正在保存…" : "保存為日後課程探索偏好" }}
            </button>
            <p class="field-hint">
              只有按下保存才會留到下次探索；你可以在「畢業進度」的規劃偏好中修改或清除。
            </p>
          </div>
          <p v-if="savedInterestNotice" role="status">{{ savedInterestNotice }}</p>
          <p v-if="savedInterestError" role="alert">{{ savedInterestError }}</p>
          <div class="exploration-mode">
            <GeminiModeSwitch
              :enabled="geminiInterestEnabled"
              :disabled="explorationLoading"
              @toggle="geminiInterestEnabled = !geminiInterestEnabled"
            />
            <p id="mode-help" class="field-hint">
              {{
                geminiInterestEnabled
                  ? "按下搜尋時，會將你的輸入和候選公開課綱片段送至 Google Cloud Gemini Enterprise；不會附帶修課紀錄或成績。"
                  : "本機模式只用詞彙比對，不會把探索文字送出。"
              }}
            </p>
          </div>
          <button
            class="primary-button"
            type="submit"
            :disabled="!canSummarize || explorationLoading"
          >
            {{
              explorationLoading
                ? "正在比對課綱…"
                : geminiInterestEnabled
                  ? "用 Gemini 排序課程"
                  : "尋找相關課程"
            }}
          </button>
        </form>
      </section>

      <section
        class="advisor-result"
        aria-labelledby="advisor-result-heading"
        :aria-busy="explorationLoading"
      >
        <h3 id="advisor-result-heading">
          課綱文字比對結果<template v-if="explorationMatches">
            · {{ explorationMatches.matches.length }} 門</template
          >
        </h3>
        <p v-if="explorationMatches" class="sr-only" role="status">
          找到 {{ explorationMatches.matches.length }} 門有課綱文字證據的課程。
        </p>
        <p v-if="explorationLoading" role="status">正在搜尋本機課綱索引…</p>
        <p v-else-if="explorationError" role="alert">{{ explorationError }}</p>
        <div v-if="explorationSummary" class="preview-complete">
          <details class="exploration-input-summary">
            <summary>本次探索條件 · {{ explorationSummary.topic }}</summary>
            <p class="verbatim">{{ explorationSummary.text }}</p>
          </details>
          <p v-if="explorationMatches">
            {{ explorationMatches.notice }} 課綱學期：{{
              explorationMatches.catalog_terms.join("、") || "無"
            }}。
          </p>
          <p v-if="explorationMatches && !explorationMatches.matches.length">
            已收錄課綱沒有找到文字重疊；這不代表系上沒有相關課程。
          </p>
          <article
            v-for="match in explorationMatches?.matches ?? []"
            :key="match.course_id"
            class="interest-match"
          >
            <h4>{{ match.title }}</h4>
            <p class="interest-meta">
              {{ match.credits }} 學分 · {{ match.category }} · 課綱學期 {{ match.term }}
            </p>
            <p v-if="match.explanation">
              <strong>Gemini 排序理由：</strong>{{ match.explanation.reason }} ·
              {{ match.explanation.evidence_locator }}
            </p>
            <a :href="match.url" target="_blank" rel="noopener noreferrer">官方課綱來源</a>
            <button
              class="secondary-button"
              type="button"
              @click="emit('addCourse', match.course_id)"
            >
              加入候選計畫
            </button>
            <details class="interest-evidence">
              <summary>查看課綱證據 · {{ match.evidence.length }} 段</summary>
              <ul>
                <li v-for="(item, index) in match.evidence" :key="`${match.course_id}-${index}`">
                  {{ item.text }} <small>（{{ item.locator }}）</small>
                </li>
              </ul>
            </details>
          </article>
          <RouterLink v-if="explorationMatches" to="/courses">前往並排比較課程</RouterLink>
        </div>
        <p v-else-if="!explorationLoading && !explorationError">
          選擇主題並輸入想法後，這裡會顯示詞彙匹配結果與課綱證據。
        </p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.planning-preview {
  color: var(--ink);
  font-family: var(--font-body);
  font-size: 16px;
  max-width: none;
}

.preview-graduation {
  max-width: 960px;
  margin-inline: auto;
}
.preview-graduation > section:first-child h2 {
  font-size: clamp(26px, 2.4vw, 32px);
  line-height: 1.35;
  letter-spacing: -0.025em;
}
.preview-graduation .intro {
  max-width: 72ch;
}
.graduation-sections {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
  margin: 24px 0 32px;
  border-bottom: 1px solid var(--rule);
}
.graduation-sections a {
  min-height: 44px;
  padding: 8px 0 12px;
  color: var(--muted);
  font-size: 14px;
  font-weight: 700;
  text-decoration: none;
  transition: color var(--dur-fast) var(--ease-out);
}
.graduation-sections a:first-child {
  color: var(--ink);
  border-bottom: 2px solid var(--ink);
}
.graduation-sections a:hover {
  color: var(--ink);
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
  margin: 18px 0 8px;
  font-size: 16px;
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
  line-height: 1.35;
  margin: 0 0 12px;
  color: var(--ink);
}
.planning-preview h2 {
  font-size: 24px;
}
.planning-preview h3 {
  font-size: 18px;
}
.planning-preview p {
  max-width: 72ch;
  margin: 0;
  line-height: 1.7;
}
.planning-preview p + p {
  margin-top: 12px;
}
.planning-preview .intro {
  color: var(--muted);
  margin-bottom: 24px;
}
.planning-preview .form-note {
  color: var(--muted);
  margin-bottom: 16px;
}
.planning-preview a {
  color: var(--accent);
  text-underline-offset: 3px;
}
.planning-preview a:hover {
  text-decoration-thickness: 2px;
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
    border-color var(--dur-fast) var(--ease-out);
}
.planning-preview .primary-button:not(:disabled):hover {
  background: var(--accent);
  border-color: var(--accent);
}
.planning-preview button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.planning-preview .primary-button,
.planning-preview .secondary-button {
  border-radius: var(--radius-sm);
  padding: 10px 16px;
  min-height: 44px;
}
.planning-preview .primary-button {
  margin-left: 0;
  border: 1px solid var(--action);
  background: var(--action);
  color: var(--action-ink);
}
.planning-preview .secondary-button {
  border: 1px solid var(--rule);
  background: var(--surface);
  color: var(--ink);
  margin-top: 12px;
}

.preview-overview {
  max-width: 1180px;
  margin: 8px auto 0;
}
.preview-overview section + section {
  margin-top: 36px;
}
.overview-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
  min-height: 440px;
  overflow: hidden;
  border-radius: 16px;
  corner-shape: superellipse(1.5);
  background: var(--surface);
}
.overview-hero-copy {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  padding: clamp(32px, 4vw, 64px);
}
.planning-preview .overview-hero h2 {
  margin: 0 0 28px;
  font-size: clamp(38px, 4vw, 56px);
  line-height: 1.18;
  letter-spacing: -0.03em;
}
.overview-hero-copy > p {
  max-width: 34ch;
  font-size: 17px;
  color: var(--muted);
}
.planning-preview .overview-primary {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 32px;
  min-width: 180px;
  min-height: 48px;
  margin-top: 36px;
  padding: 10px 16px 10px 20px;
  border-radius: 12px;
  corner-shape: superellipse(1.5);
  background: var(--action);
  color: var(--action-ink);
  font-weight: 700;
  text-decoration: none;
  transition: background var(--dur-fast) var(--ease-out);
}
.overview-primary span {
  font-size: 21px;
  font-weight: 400;
  line-height: 1;
  transition: transform var(--dur-fast) var(--ease-out);
}
.overview-primary:is(:hover, :focus-visible) span {
  transform: translate(3px, -3px);
}
.overview-planning {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: clamp(28px, 3vw, 44px);
  background: var(--accent-soft);
}
.planning-preview .overview-planning h3 {
  margin-bottom: 14px;
  font-size: 22px;
}
.overview-planning-inputs {
  margin: 0 0 22px;
}
.overview-planning-inputs div {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: 12px;
  padding: 10px 0;
}
.overview-planning-inputs dt {
  font-weight: 700;
}
.overview-planning-inputs dd {
  margin: 0;
  color: var(--muted);
}
.planning-preview .overview-planning-result {
  margin-top: auto;
  padding: 18px 20px;
  background: var(--action);
  color: var(--action-ink);
  font-size: 18px;
  font-weight: 700;
}
.planning-preview .overview-planning-note {
  margin-top: 14px;
  color: var(--muted);
  font-size: 13px;
}
.overview-agent {
  display: grid;
  grid-template-columns: minmax(220px, 0.8fr) minmax(0, 1.2fr);
  gap: 18px 32px;
  align-items: start;
  padding: clamp(22px, 3vw, 34px);
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--surface);
}
.planning-preview .overview-agent h3 {
  margin-bottom: 8px;
  font-size: 21px;
}
.overview-agent > div:first-child p,
.agent-route-trace {
  color: var(--muted);
  font-size: 14px;
}
.overview-agent form {
  display: grid;
  gap: 10px;
}
.overview-agent form label {
  font-weight: 700;
}
.overview-agent form .primary-button {
  justify-self: start;
}
.overview-agent-result {
  grid-column: 2;
  padding-top: 14px;
  border-top: 1px solid var(--rule);
}
.overview-agent-result .agent-route-trace {
  margin-top: 6px;
  font-size: 12px;
}
.overview-agent-result .secondary-button + .secondary-button {
  margin-left: 8px;
}
.overview-routes {
  padding: 12px 4px 0;
}
.overview-routes-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 12px;
}
.planning-preview .overview-routes h3 {
  font-size: 24px;
  letter-spacing: -0.025em;
}
.overview-routes-heading p {
  color: var(--muted);
  font-size: 14px;
}
.overview-route-list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.overview-route-list a {
  display: grid;
  grid-template-columns: minmax(0, 230px) minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px;
  min-height: 76px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--rule);
  color: var(--ink);
  text-decoration: none;
  transition: background var(--dur-fast) var(--ease-out);
}
.overview-route-list li:first-child a {
  border-top: 1px solid var(--rule);
}
.overview-route-list a:hover {
  background: var(--surface);
}
.overview-route-list strong {
  font-size: 17px;
}
.overview-route-list a > span:nth-child(2) {
  color: var(--muted);
  font-size: 14px;
}
.overview-route-list a > span:last-child {
  font-size: 20px;
}
.overview-status {
  display: flex;
  align-items: baseline;
  gap: 24px;
  padding: 24px 28px;
  border-radius: 12px;
  corner-shape: superellipse(1.5);
  background: var(--accent-soft);
}
.planning-preview .overview-status h3 {
  flex: 0 0 160px;
  margin: 0;
  font-size: 16px;
}
.overview-status p {
  color: var(--muted);
  font-size: 14px;
}

.metric-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 0;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  corner-shape: superellipse(1.5);
  background: var(--surface);
}
.metric-strip div {
  padding: 15px 18px;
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
  font-size: 14px;
}
.metric-strip dd {
  margin: 5px 0 0;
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
  gap: 9px;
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
  margin: -3px 0 12px;
  color: var(--muted);
  font-size: 14px;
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
  margin-top: 5px;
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
.topic-options label:has(input:checked) {
  background: var(--accent-soft);
  border-color: var(--accent);
}
.topic-options label:has(input:focus-visible) {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.topic-options input {
  accent-color: var(--accent);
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
.exploration-input-summary,
.interest-evidence {
  color: var(--muted);
  font-size: 14px;
}
.exploration-input-summary summary,
.interest-evidence summary {
  width: fit-content;
  min-height: 44px;
  padding: 11px 0;
  cursor: pointer;
}
.exploration-input-summary summary:focus-visible,
.interest-evidence summary:focus-visible {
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
  font: 700 18px/1.4 var(--font-title);
}
.interest-match .interest-meta {
  color: var(--muted);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
.interest-match p:has(strong) {
  margin-top: 12px;
  font-size: 14px;
}
.interest-evidence {
  margin-top: 8px;
}
.interest-evidence ul {
  max-width: 72ch;
  margin: 0;
  padding: 0 0 0 18px;
  line-height: 1.7;
}
.interest-evidence li + li {
  margin-top: 10px;
}
.interest-evidence small {
  color: var(--muted);
}
@media (min-width: 961px) {
  .preview-graduation .split-section {
    max-width: 960px;
    margin: 24px auto 0;
    padding: 28px;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: var(--radius-md);
    corner-shape: superellipse(1.5);
  }
  .preview-graduation .readiness {
    max-width: 960px;
    margin: 28px auto 0;
  }
  .preview-advisor {
    max-width: 960px;
    margin: 24px auto 0;
  }
  .preview-advisor > section:first-child > h2 {
    margin-bottom: 8px;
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
    grid-template-columns: minmax(0, 1fr);
  }
  .overview-agent {
    grid-template-columns: minmax(0, 1fr);
  }
  .overview-agent-result {
    grid-column: 1;
  }
  .overview-hero-copy {
    min-height: 360px;
  }
  .overview-planning {
    min-height: 0;
  }
}

@media (max-width: 700px) {
  .preview-overview {
    margin-top: 0;
  }
  .overview-hero-copy {
    min-height: 0;
    padding: 32px 24px 36px;
  }
  .preview-overview section + section {
    margin-top: 28px;
  }
  .planning-preview .overview-hero h2 {
    font-size: clamp(34px, 9vw, 46px);
  }
  .overview-planning {
    padding: 28px 24px;
  }
  .overview-routes-heading,
  .overview-status {
    display: block;
  }
  .overview-routes-heading p {
    margin-top: 4px;
  }
  .overview-route-list a {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 4px 12px;
  }
  .overview-route-list a > span:nth-child(2) {
    grid-column: 1;
  }
  .overview-route-list a > span:last-child {
    grid-column: 2;
    grid-row: 1 / 3;
  }
  .overview-status {
    padding: 22px;
  }
  .overview-status p {
    margin-top: 8px;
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
  .overview-primary span {
    transition: none;
  }
  .preview-complete {
    animation: none;
  }
  .topic-options label,
  .planning-preview button {
    transition: none;
  }
}
</style>
