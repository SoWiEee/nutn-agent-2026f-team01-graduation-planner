<script setup lang="ts">
import { icons } from "./icons";
import { Button } from "@ui-sdk/vue/button";
import { Checkbox, CheckboxIndicator } from "@ui-sdk/vue/checkbox";
import { Input } from "@ui-sdk/vue/input";
import { Radio, RadioGroup } from "@ui-sdk/vue/radio";
import { Switch } from "@ui-sdk/vue/switch";
import { defineAsyncComponent, computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { storeToRefs } from "pinia";
import { useRoute, useRouter } from "vue-router";
import {
  agentComparisonCourseIds,
  agentHandoffMessage,
  agentHandoffPage,
  bumpStudentDataRevision,
  clearAgentHandoff,
  clearAgentHandoffMessage,
  queuePlanCourse,
  queuePlanCourses,
  setAgentComparisonCourseIds,
  setAgentHandoff,
  setExplorationGoal,
} from "./stores/planSelection";
import { askQuestion, getStudentRecords } from "./api";
import {
  generationFailureMessage,
  presentedAnswer,
  queryFeedbackState,
  summarizeUserGeneration,
  isCourseRefusal,
  visibleAnswerReason,
} from "./answerPresentation";
import { useCatalogStore } from "./stores/catalog";
import { useDraftStore } from "./stores/draft";
import { useDisplayModeStore } from "./stores/displayMode";
import { safeToolTrace } from "./toolTracePresentation";
import PlanningPreview from "./components/PlanningPreview.vue";
import SharedAgentBar from "./components/SharedAgentBar.vue";
import FavoriteCourses from "./components/FavoriteCourses.vue";
import { lazyBlock } from "./lazyBlock";
import { useFavoritesStore } from "./stores/favorites";
const PlanningAssistant = defineAsyncComponent(() => import("./components/PlanningAssistant.vue"));
import ExecutionInspector from "./components/ExecutionInspector.vue";
import { hasRun, inspectedRun } from "./executionTrace";
import SettingsMenu from "./components/SettingsMenu.vue";
import ExpandableTextarea from "./components/ExpandableTextarea.vue";
import GeminiModeSwitch from "./components/GeminiModeSwitch.vue";
import GenerationFailure from "./components/GenerationFailure.vue";
const OrchestrationPanel = defineAsyncComponent(
  () => import("./components/OrchestrationPanel.vue"),
);
const SourcesPanel = defineAsyncComponent(() => import("./components/SourcesPanel.vue"));
import CourseFilter from "./components/CourseFilter.vue";
const CourseComparison = defineAsyncComponent(() => import("./components/CourseComparison.vue"));
// Planner and its notes sit above the fold; hold the planner's height while its chunk loads.
const SemesterPlanner = lazyBlock(() => import("./components/SemesterPlanner.vue"), "34rem");
import type {
  AgentRouteChoice,
  AskExecutor,
  AskResponse,
  CentralAgentResponse,
  RetrievalCandidate,
  StudentRecordsResponse,
  ToolTrace,
} from "./types";
import UiDisclosure from "./components/UiDisclosure.vue";
import UiTooltip from "./components/UiTooltip.vue";
import { Toggle } from "@ui-sdk/vue/toggle";

const favorites = useFavoritesStore();
const catalog = useCatalogStore();
const { courses, examples, selectedCourse, selectedCourseId, loading, error } =
  storeToRefs(catalog);
const draft = useDraftStore();
const displayMode = useDisplayModeStore();
const { developerMode } = storeToRefs(displayMode);
const {
  savedDraft,
  semester,
  planNote,
  saving: savingDraft,
  toolCallStatus: draftToolCallStatus,
  toolCallState: draftToolCallState,
  resultMessage: draftResultMessage,
  evidenceStatus: draftEvidenceStatus,
  evidenceState: draftEvidenceState,
  toolTrace: draftToolTrace,
  traceOpen: draftTraceOpen,
  canSave: canSaveDraft,
} = storeToRefs(draft);

const pages = {
  courses: {
    title: "探索課程",
    description: "先了解課程會學什麼，再比較它是否適合自己的修課方向。",
  },
  overview: {
    title: "我的首頁",
    description: "整理畢業要求與修課進度，再安排後續學期。",
  },
  plan: {
    title: "修課計畫",
    description: "依修課紀錄試排未來學期，實際開課以校方公告為準。",
  },
  graduation: {
    title: "畢業進度",
    description: "對照入學年度的要求，確認還有哪些門檻。",
  },
  advisor: {
    title: "探索筆記",
    description: "從興趣與想培養的能力，找到值得探索的課程。",
  },
  sources: {
    title: "資料來源",
    description: "確認課程與規劃資訊從哪裡來，以及適用的範圍。",
  },
} as const;
type Page = keyof typeof pages;
const navigationPages: Page[] = ["overview", "courses", "plan", "graduation"];
const navigationIcons: Record<Page, string> = {
  overview: icons.home,
  graduation: icons.graduationCap,
  plan: icons.calendar,
  courses: icons.bookOpen,
  advisor: icons.compass,
  sources: icons.database,
};

const route = useRoute();
const router = useRouter();
function addCourseToPlan(id: string) {
  setExplorationGoal(null);
  queuePlanCourse(id);
  const title = courses.value.find((course) => course.course_id === id)?.title || "選取的課程";
  setAgentHandoff(`已帶入「${title}」。建立候選、確認安排後再保存。`, "plan");
  void router.push("/plan");
}
function addCoursesToPlan(ids: string[], goal: string) {
  queuePlanCourses(ids, goal);
  setAgentHandoff(
    `已帶入 ${ids.length} 門課程${goal ? "與你確認的探索目標" : ""}。建立候選、確認安排後再保存。`,
    "plan",
  );
  void router.push("/plan");
}
const previewRequest = ref(0);
function previewRecommended(id: string, goal: string) {
  queuePlanCourses([id], goal);
  previewRequest.value++;
  setAgentHandoff("試排預覽不會保存。請核對下方課程安排。", "plan");
  if (isMobile.value) closeMobileAgent(false);
  void router.push("/plan");
}
const agentPlanningQuestion = ref("");
const agentExplorationQuestion = ref("");
const agentExplorationTeam = ref<CentralAgentResponse>();
const plannerPanel = ref<InstanceType<typeof SemesterPlanner> | null>(null);
const comparisonPanel = ref<InstanceType<typeof CourseComparison> | null>(null);
const agentBar = ref<InstanceType<typeof SharedAgentBar> | null>(null);
const clearAdvisorHandoff = clearAgentHandoff;
const planningHelpOpen = ref(false);
const courseCatalogDetails = ref<InstanceType<typeof UiDisclosure> | null>(null);
// The catalog starts open until a course is chosen, and folds away whenever one is.
// Comparing is its own mode: the 48-row catalog would push the result far below the fold.
const comparingCourses = computed(() => route.hash === "#course-comparison-heading");
const courseCatalogOpen = ref(!selectedCourse.value && !comparingCourses.value);
watch([selectedCourse, comparingCourses], ([course, comparing]) => {
  courseCatalogOpen.value = !course && !comparing;
});
function canAutoCompare(ids: string[]) {
  const uniqueIds = [...new Set(ids)];
  return (
    !developerMode.value &&
    uniqueIds.length >= 2 &&
    uniqueIds.length <= 4 &&
    uniqueIds.every((id) => courses.value.some((course) => course.course_id === id))
  );
}
function openCourseCatalog() {
  if (!courseCatalogDetails.value) return;
  void courseCatalogDetails.value.reveal({ scroll: true });
  void router.push({ hash: "#course-catalog" });
}
async function compareCoursesFromAdvisor(ids: string[], goal: string) {
  setExplorationGoal(goal);
  setAgentComparisonCourseIds([]);
  await nextTick();
  setAgentComparisonCourseIds(ids);
  setAgentHandoff(
    canAutoCompare(ids)
      ? `已帶入 ${ids.length} 門課程，比較結果在下方。`
      : `已帶入 ${ids.length} 門課程。請確認選擇後建立比較。`,
    "courses",
  );
  await router.push({ path: "/courses", hash: "#course-comparison-heading" });
  await nextTick();
  document.getElementById("course-comparison-heading")?.focus({ preventScroll: true });
  document.getElementById("course-comparison-heading")?.scrollIntoView({ block: "start" });
}
/** Set while an answer that is already in the phone chat moves the page behind it. */
let keepAgentOpen = false;
async function followAgentRoute(handoff: {
  choice: AgentRouteChoice;
  question: string;
  course?: string;
  courses?: string[];
  team?: CentralAgentResponse;
  answered?: boolean;
}) {
  const { choice, question: routedQuestion } = handoff;
  // On a phone the chat covers the page, so it closes only when the result is on the page.
  const answeredInChat =
    choice.intent === "graduation_progress" ||
    (choice.intent === "course_question" && !!handoff.course) ||
    (choice.intent === "interest_exploration" && !!handoff.answered);
  const staysInChat = isMobile.value && !developerMode.value && answeredInChat;
  if (isMobile.value && !staysInChat) closeMobileAgent(false);
  const deliverAnswer = agentBar.value?.answerTarget(routedQuestion);
  // User mode answers through the top Agent; Dev keeps the old fill-then-submit flow for comparisons.
  const autoRun = !developerMode.value;
  agentPlanningQuestion.value = "";
  agentExplorationQuestion.value = "";
  agentExplorationTeam.value = handoff.team;
  setAgentComparisonCourseIds([]);
  await nextTick();
  const continuation = autoRun
    ? choice.intent === "course_question"
      ? handoff.course
        ? "正在依課綱回答。"
        : selectedCourse.value
          ? `確認要用「${selectedCourse.value.title}」回答後，按下方按鈕。`
          : "請選擇一門課，再按「回答剛才的問題」。"
      : choice.intent === "semester_plan"
        ? "正在查詢；需要條件時會在下方詢問。"
        : choice.intent === "interest_exploration"
          ? handoff.team && !handoff.team.matches?.length
            ? "這輪先整理方向，還沒有列出課程。"
            : "候選課程會列在下方。"
          : choice.intent === "course_compare"
            ? handoff.courses?.length
              ? canAutoCompare(handoff.courses)
                ? "比較結果在下方。"
                : "已預選需求中提到的課程，請確認比較清單。"
              : "請選擇要比較的課程。"
            : "可在此查看本機修課紀錄與已整理規則的對照。"
    : choice.intent === "course_question"
      ? "問題已帶入課程問題欄，檢查課程與內容後再送出。"
      : choice.intent === "semester_plan"
        ? "問題已帶入規劃欄，檢查內容後再查詢。"
        : choice.intent === "interest_exploration"
          ? "問題已帶入探索欄，檢查內容後再搜尋。"
          : choice.intent === "course_compare"
            ? handoff.courses?.length
              ? "已預選需求中提到的課程，請確認後按「建立課程比較」。"
              : "請選擇要比較的課程。"
            : "可在此查看本機修課紀錄與已整理規則的對照。";
  setAgentHandoff(`已前往「${choice.label}」。${continuation}`, choice.destination.slice(1));
  if (choice.intent === "course_question") {
    if (handoff.course) catalog.select(handoff.course);
    question.value = routedQuestion;
    answerData.value = null;
    askError.value = "";
    courseNotice.value = autoRun
      ? ""
      : handoff.course
        ? `已選擇${selectedCourse.value?.title || "課程"}並帶入問題；請檢查內容後再送出。`
        : selectedCourse.value
          ? `已帶入問題；請確認目前選取的${selectedCourse.value.title}是否正確。`
          : "已帶入問題；請選擇一門課後再送出。";
  } else if (choice.intent === "course_compare") {
    setAgentComparisonCourseIds(handoff.courses ?? []);
  } else if (choice.intent === "semester_plan") {
    agentPlanningQuestion.value = routedQuestion;
  } else if (choice.intent === "interest_exploration") {
    agentExplorationQuestion.value = routedQuestion;
  }
  if (choice.intent === "semester_plan") {
    await Promise.all([
      import("./components/SemesterPlanner.vue"),
      import("./components/PlanningAssistant.vue"),
    ]);
  } else if (choice.intent === "course_compare") {
    await import("./components/CourseComparison.vue");
  }
  keepAgentOpen = staysInChat;
  await router.push({
    path: choice.destination,
    hash: choice.intent === "course_compare" ? "#course-comparison-heading" : "",
  });
  await nextTick();
  keepAgentOpen = false;
  if (choice.intent === "semester_plan") planningHelpOpen.value = true;
  await nextTick();
  // Without a named course the question waits for the student to pick one.
  if (autoRun && choice.intent === "course_question" && handoff.course)
    void submitAfterCurrent(handoff.course, routedQuestion, deliverAnswer);
  const focusTarget =
    choice.intent === "course_question"
      ? autoRun
        ? "#qa-heading"
        : "#question"
      : choice.intent === "course_compare"
        ? "#course-comparison-heading"
        : choice.intent === "semester_plan"
          ? autoRun
            ? "#planning-assistant-heading"
            : "#planning-question"
          : choice.intent === "interest_exploration"
            ? autoRun
              ? document.getElementById("advisor-areas-heading")
                ? "#advisor-areas-heading"
                : "#advisor-result-heading"
              : "#exploration-text"
            : "#graduation-heading";
  if (staysInChat) return;
  document.querySelector<HTMLElement>(focusTarget)?.focus({ preventScroll: true });
  document.querySelector<HTMLElement>(focusTarget)?.scrollIntoView({ block: "start" });
}
function recordsChanged() {
  bumpStudentDataRevision();
  void loadStudentRecords();
}
const currentPage = computed(() => route.path.slice(1) as Page);
const planVisited = ref(currentPage.value === "plan");
watch(currentPage, (page) => {
  if (page === "plan") planVisited.value = true;
});
const studentRecords = ref<StudentRecordsResponse | null>(null);
// Starts true on the pages that load records on mount, so the status line is there from the
// first frame instead of appearing above the tabs a moment later.
const studentRecordsLoading = ref(
  currentPage.value === "graduation" || currentPage.value === "plan",
);
const studentRecordsError = ref("");
async function loadStudentRecords() {
  studentRecordsLoading.value = true;
  studentRecordsError.value = "";
  try {
    studentRecords.value = await getStudentRecords();
  } catch (error) {
    studentRecordsError.value = error instanceof Error ? error.message : "修課紀錄載入失敗。";
  } finally {
    studentRecordsLoading.value = false;
  }
}
const menuOpen = ref(false);
const isMobile = ref(false);
const mobileAgentOpen = ref(false);
const mobileAgentTrigger = ref<{ $el: HTMLElement } | null>(null);
const mobileAgentPanel = ref<HTMLElement | null>(null);
async function openMobileAgent() {
  mobileAgentOpen.value = true;
  await nextTick();
  mobileAgentPanel.value?.querySelector<HTMLButtonElement>(".mobile-agent-close")?.focus();
}
function closeMobileAgent(restoreFocus = true) {
  mobileAgentOpen.value = false;
  if (restoreFocus) void nextTick(() => mobileAgentTrigger.value?.$el.focus());
}
function handleMobileAgentKey(event: KeyboardEvent) {
  if (event.key === "Escape") {
    event.preventDefault();
    closeMobileAgent();
  } else if (event.key === "Tab") {
    const items = Array.from(
      mobileAgentPanel.value?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex="0"]',
      ) || [],
    ).filter((item) => item.getClientRects().length > 0);
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last?.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first?.focus();
    }
  }
}
function collapseAgent() {
  if (isMobile.value) closeMobileAgent();
  else setAgentCollapsed(true);
}
const agentCollapsed = ref(false);
const agentWidth = ref(380);
const workspace = ref<HTMLElement | null>(null);
function persistWorkspace() {
  try {
    localStorage.setItem(
      "nutn-workspace-v1",
      JSON.stringify({ width: agentWidth.value, collapsed: agentCollapsed.value }),
    );
  } catch {
    /* Storage may be unavailable. */
  }
}
function setAgentCollapsed(value: boolean) {
  agentCollapsed.value = value;
  persistWorkspace();
}
function setAgentWidth(value: number) {
  agentWidth.value = Math.max(340, Math.min(420, value));
}
function resizeAgent(event: PointerEvent) {
  const target = event.currentTarget as HTMLElement;
  target.setPointerCapture(event.pointerId);
  const move = (e: PointerEvent) => {
    if (workspace.value) setAgentWidth(e.clientX - workspace.value.getBoundingClientRect().left);
  };
  const end = () => {
    target.removeEventListener("pointermove", move);
    target.removeEventListener("pointerup", end);
    target.removeEventListener("pointercancel", end);
    persistWorkspace();
  };
  target.addEventListener("pointermove", move);
  target.addEventListener("pointerup", end);
  target.addEventListener("pointercancel", end);
}
function resizeAgentKey(event: KeyboardEvent) {
  const values: Record<string, number> = {
    ArrowLeft: agentWidth.value - 10,
    ArrowRight: agentWidth.value + 10,
    Home: 340,
    End: 420,
  };
  if (!(event.key in values)) return;
  event.preventDefault();
  setAgentWidth(values[event.key]);
  persistWorkspace();
}
const courseFilter = ref<"all" | "required" | "elective">("all");
const courseSearch = ref("");
const favoritesOnly = ref(false);
const directorySelection = ref<string[]>([]);
function toggleDirectoryCourse(id: string, checked: boolean) {
  directorySelection.value = checked
    ? [...new Set([...directorySelection.value, id])].slice(0, 4)
    : directorySelection.value.filter((value) => value !== id);
}
// Terms of this semester's syllabi; past-term courses say their own term on the card.
const currentTerms = computed(() => [
  ...new Set(courses.value.filter((course) => !course.past_terms).map((course) => course.term)),
]);
const earlierCount = computed(
  () => filteredCourses.value.filter((course) => course.past_terms).length,
);
const filteredCourses = computed(() => {
  const query = courseSearch.value.trim().toLocaleLowerCase();
  return courses.value.filter(
    (course) =>
      (!favoritesOnly.value || favorites.has(course.course_id)) &&
      (courseFilter.value === "all" ||
        (courseFilter.value === "required"
          ? course.category === "必修"
          : course.category !== "必修")) &&
      (!query || `${course.title} ${course.title_en}`.toLocaleLowerCase().includes(query)),
  );
});
const theme = ref<"light" | "dark">("light");
const question = ref("");
const mode = computed(() => (displayMode.geminiFor("courseQa") ? "gemini_enterprise" : "offline"));
const executor = ref<AskExecutor>("langgraph");
const asking = ref(false);
const askError = ref("");
const answerData = ref<AskResponse | null>(null);
const submittedQuestion = ref("");
const submittedMode = ref("");
const submittedExecutor = ref<AskExecutor>("langgraph");
const queryState = computed(() =>
  asking.value ||
  (question.value.trim() === submittedQuestion.value &&
    mode.value === submittedMode.value &&
    executor.value === submittedExecutor.value)
    ? queryFeedbackState(asking.value, askError.value, answerData.value)
    : "",
);
const copyFeedback = ref("");
const draftNotice = ref("");
const courseNotice = ref("");
let mediaQuery: MediaQueryList | null = null;

const aspectLabels: Record<string, string> = {
  course_approach: "教學方式與目標",
  course_topics: "課程主題",
  final_outcome: "期末成果",
  project_format: "專題指定形式",
  assessment: "評量方式",
  course_identity: "課程身分與學分",
  prerequisites: "先備知識",
  weekly_sequence: "每週學習順序",
};

type InlinePart = { text: string; bold: boolean };
type AnswerBlock =
  | { type: "heading" | "paragraph"; parts: InlinePart[] }
  | { type: "list"; ordered: boolean; start?: number; items: InlinePart[][] };

function inlineParts(value: string): InlinePart[] {
  return value
    .split(/(\*\*[^*]+\*\*)/g)
    .filter(Boolean)
    .map((part) => ({
      text: part.startsWith("**") && part.endsWith("**") ? part.slice(2, -2) : part,
      bold: part.startsWith("**") && part.endsWith("**"),
    }));
}

function parseAnswer(value: string): AnswerBlock[] {
  const blocks: AnswerBlock[] = [];
  let list: Extract<AnswerBlock, { type: "list" }> | null = null;
  for (const line of value.split(/\r?\n/)) {
    if (!line.trim()) {
      list = null;
      continue;
    }
    const heading = line.match(/^#{1,6}\s+(.+)$/);
    const item = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.+)$/);
    if (heading) {
      list = null;
      blocks.push({ type: "heading", parts: inlineParts(heading[1]) });
      continue;
    }
    if (item) {
      const ordered = /^\s*\d/.test(line);
      if (!list || list.ordered !== ordered) {
        list = {
          type: "list",
          ordered,
          ...(ordered ? { start: Number(line.match(/^\s*(\d+)/)?.[1] || 1) } : {}),
          items: [],
        };
        blocks.push(list);
      }
      list.items.push(inlineParts(item[1]));
      continue;
    }
    list = null;
    blocks.push({ type: "paragraph", parts: inlineParts(line) });
  }
  return blocks;
}

const pageInfo = computed(() => pages[currentPage.value]);
const draftCourse = computed(() =>
  courses.value.find((course) => course.course_id === draft.courseId),
);
const courseExamples = computed(() => {
  if (!selectedCourse.value) return [];
  if (selectedCourse.value.course_id === "computer-graphics") {
    return [
      ...examples.value,
      `${selectedCourse.value.title}需要哪些先備知識？`,
      `${selectedCourse.value.title}的評量方式與配分是什麼？`,
    ];
  }
  return [
    `${selectedCourse.value.title}會學到哪些內容？`,
    `${selectedCourse.value.title}需要哪些先備知識？`,
    `${selectedCourse.value.title}如何評量？`,
  ];
});
const selectedSourceUrl = computed(() => selectedCourse.value?.url || "#");
const canAsk = computed(() =>
  Boolean(selectedCourse.value && question.value.trim() && !asking.value),
);
const toolTrace = computed<ToolTrace | null>(() => answerData.value?.tool_use?.trace || null);
const displayedAnswer = computed(() => presentedAnswer(answerData.value));
const answerBlocks = computed(() => parseAnswer(displayedAnswer.value || ""));
const retrievalCandidates = computed<RetrievalCandidate[]>(
  () => answerData.value?.retrieval?.candidates || [],
);
const foundAspects = computed(() =>
  [
    ...new Set(retrievalCandidates.value.flatMap((candidate) => candidate.supported_aspects)),
  ].filter(
    (aspect) =>
      aspectLabels[aspect] && !answerData.value?.retrieval?.missing_aspects.includes(aspect),
  ),
);
const recoverySuggestions = computed(() => {
  if (
    !answerData.value ||
    !["insufficient_evidence", "unsupported"].includes(answerData.value.status)
  )
    return [];
  const title = selectedCourse.value?.title || "這門課";
  return [
    { aspect: "course_topics", label: "查課程內容", question: `${title}會學到哪些內容？` },
    { aspect: "final_outcome", label: "查期末成果", question: `${title}的期末成果是什麼？` },
    { aspect: "assessment", label: "查評量方式", question: `${title}如何評量？` },
  ].filter(({ aspect }) => {
    const missing = answerData.value?.retrieval?.missing_aspects || [];
    return (
      (!missing.length || !missing.includes(aspect)) &&
      (!answerData.value?.retrieval || foundAspects.value.includes(aspect))
    );
  });
});
const generationSummary = computed(() => {
  const generation = answerData.value?.generation;
  if (!generation) return "";
  const usage = generation.usage;
  const tokens =
    usage?.total_tokens != null
      ? ` · Token ${usage.input_tokens ?? "—"} / ${usage.output_tokens ?? "—"} / ${usage.total_tokens}`
      : "";
  const provider = generation.mode === "gemini_enterprise" ? "Gemini · Google" : "證據摘要";
  return `生成：${provider}${generation.model ? ` · ${generation.model}` : ""} · LLM ${generation.llm_actually_called ? "已呼叫" : "未呼叫"}${generation.fact_coverage ? ` · 事實覆蓋 ${generation.fact_coverage}` : ""}${tokens}`;
});
const userGenerationSummary = computed(() => summarizeUserGeneration(answerData.value));
const userDraftToolStatus = computed(() => {
  if (draftToolCallState.value === "running") return "正在保存修課規劃…";
  if (draftToolCallState.value === "success") return "修課規劃已保存。";
  if (draftToolCallState.value === "error") return "修課規劃保存未完成，請查看保存訊息。";
  return "";
});

function closeNavigation(restoreFocus = false) {
  menuOpen.value = false;
  if (restoreFocus)
    void nextTick(() => document.querySelector<HTMLButtonElement>("#menu-toggle")?.focus());
}

function onMenuToggle() {
  if (isMobile.value) menuOpen.value = !menuOpen.value;
}

function handleNavigationKey(event: KeyboardEvent) {
  if (!isMobile.value || !menuOpen.value) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeNavigation(true);
  } else if (event.key === "Tab") {
    const links = document.querySelectorAll<HTMLAnchorElement>("#sidebar a");
    const first = links[0];
    const last = links[links.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last?.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first?.focus();
    }
  }
}

function syncTheme(nextTheme: "light" | "dark") {
  theme.value = nextTheme;
  document.documentElement.dataset.theme = nextTheme;
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", nextTheme === "dark" ? "#1c1d1b" : "#f7f1e7");
  try {
    localStorage.setItem("nutn-color-theme", nextTheme);
  } catch {
    /* Storage may be unavailable. */
  }
}

function toggleTheme() {
  syncTheme(theme.value === "dark" ? "light" : "dark");
}

function selectCourse(courseId: string) {
  if (asking.value || courseId === selectedCourseId.value) return;
  const clearedQuestion = Boolean(question.value);
  question.value = "";
  draftNotice.value = "";
  catalog.select(courseId);
  courseNotice.value = `已選擇${selectedCourse.value?.title || "課程"}。${clearedQuestion ? "原問題已清空，請為這門課重新提問。" : "可以開始詢問課程內容。"}`;
  courseCatalogOpen.value = false;
  void nextTick(startAsking);
}

function startAsking() {
  document.querySelector<HTMLElement>("#qa-heading")?.focus({ preventScroll: true });
  document.querySelector("#course-workspace")?.scrollIntoView({ block: "start" });
}

function fillExample(value: string) {
  question.value = value;
  answerData.value = null;
  askError.value = "";
  copyFeedback.value = "";
  requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>("#question")?.focus());
}

function toggleGeminiMode() {
  if (asking.value || !selectedCourse.value) return;
  displayMode.setGemini("courseQa", mode.value !== "gemini_enterprise");
  answerData.value = null;
  askError.value = "";
}

function submitPlan() {
  void draft.save();
}

function retryQuestion() {
  if (askError.value || answerData.value?.status === "generation_failed") void submitQuestion();
  else editQuestion();
}

async function editQuestion() {
  if (!developerMode.value) {
    if (isMobile.value) await openMobileAgent();
    else {
      setAgentCollapsed(false);
      await nextTick();
    }
    await agentBar.value?.openWith(question.value);
    return;
  }
  const input = document.querySelector<HTMLTextAreaElement>("#question");
  input?.focus();
  input?.select();
}

async function copyAnswer() {
  if (!displayedAnswer.value) return;
  try {
    const sources = (answerData.value?.retrieval?.citations || [])
      .map((citation, index) => `${index + 1}. ${citation.locator}：${citation.url}`)
      .join("\n");
    await navigator.clipboard.writeText(`${displayedAnswer.value}\n\n${sources}`.trim());
    copyFeedback.value = "已複製回答與來源";
  } catch {
    copyFeedback.value = "無法存取剪貼簿，請選取回答文字複製。";
  }
}

function syncPlanTrace(open: boolean) {
  draft.setTraceOpen(open);
}

async function focusAgent(text?: string) {
  if (isMobile.value) await openMobileAgent();
  else {
    setAgentCollapsed(false);
    await nextTick();
  }
  if (text) await agentBar.value?.openWith(text);
  else await agentBar.value?.focus();
}

/** A follow-up sent while the last course question is still running waits its turn. */
async function submitAfterCurrent(
  course: string,
  text: string,
  deliverAnswer?: (answer: string) => void,
) {
  if (asking.value) {
    await new Promise<void>((resolve) => {
      const stop = watch(asking, (busy) => {
        if (busy) return;
        stop();
        resolve();
      });
    });
    catalog.select(course);
    question.value = text;
  }
  await submitQuestion(deliverAnswer);
}

async function submitQuestion(deliverAnswer?: (answer: string) => void) {
  if (!canAsk.value || !selectedCourse.value) return;
  asking.value = true;
  const courseTitle = selectedCourse.value.title;
  courseNotice.value = "";
  // The "正在依課綱回答" banner from the Agent handoff is stale once this answer lands.
  if (agentHandoffPage.value === "courses") clearAgentHandoffMessage();
  submittedQuestion.value = question.value.trim();
  submittedMode.value = mode.value;
  submittedExecutor.value = executor.value;
  askError.value = "";
  answerData.value = null;
  copyFeedback.value = "";
  try {
    answerData.value = await askQuestion(
      question.value.trim(),
      mode.value,
      selectedCourse.value.course_id,
      executor.value,
      displayMode.geminiFor("courseQa"),
    );
    const answer = presentedAnswer(answerData.value);
    deliverAnswer?.(`「${courseTitle}」\n${answer || generationFailureMessage(answerData.value)}`);
  } catch (cause) {
    askError.value =
      cause instanceof Error
        ? `連線或服務錯誤：${cause.message}。請確認本機服務正在執行。`
        : "目前無法連線到服務。";
    deliverAnswer?.(`「${courseTitle}」查詢失敗，請稍後重試。`);
  } finally {
    asking.value = false;
  }
}

function handleQuestionKeydown(event: KeyboardEvent) {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    void submitQuestion();
  }
}

function restoreDraft() {
  try {
    const saved = sessionStorage.getItem("nutn-course-draft-v1");
    if (!saved) return;
    const value = JSON.parse(saved);
    if (
      !value ||
      value.version !== 1 ||
      typeof value.question !== "string" ||
      value.question.length > 500 ||
      (value.course !== null && !courses.value.some((course) => course.course_id === value.course))
    ) {
      sessionStorage.removeItem("nutn-course-draft-v1");
      return;
    }
    question.value = value.question;
    if (value.course) catalog.select(value.course);
    draftNotice.value = "已恢復本分頁暫存的問題與選課；答案不會恢復，需要時再查詢一次。";
  } catch {
    try {
      sessionStorage.removeItem("nutn-course-draft-v1");
    } catch {
      /* Storage may be unavailable. */
    }
  }
}

function saveCourseDraft() {
  try {
    if (!question.value && !selectedCourseId.value) {
      sessionStorage.removeItem("nutn-course-draft-v1");
      return;
    }
    sessionStorage.setItem(
      "nutn-course-draft-v1",
      JSON.stringify({ version: 1, question: question.value, course: selectedCourseId.value }),
    );
  } catch {
    draftNotice.value = "瀏覽器無法暫存本分頁的問題與選課；重新整理後需要重新輸入。";
  }
}

function clearCourseDraft() {
  question.value = "";
  selectedCourseId.value = null;
  answerData.value = null;
  askError.value = "";
  draftNotice.value = "";
  courseNotice.value = "";
  try {
    sessionStorage.removeItem("nutn-course-draft-v1");
  } catch {
    /* Storage may be unavailable. */
  }
  requestAnimationFrame(() => document.querySelector<HTMLElement>('[role="radio"]')?.focus());
}

watch([question, selectedCourseId], saveCourseDraft);
watch(
  () => route.path,
  () => {
    closeNavigation();
    if (!keepAgentOpen) closeMobileAgent(false);
    void nextTick(() => {
      const main = document.getElementById("main-content");
      if (main) main.scrollTop = 0;
    });
    document.title = `${pageInfo.value.title}｜NUTN 資工系課程理解與畢業規劃 Agent`;
  },
  { immediate: true },
);
watch(menuOpen, async (open) => {
  document.body.classList.toggle("nav-open", open);
  if (open && isMobile.value) {
    await nextTick();
    document.querySelector<HTMLAnchorElement>("#sidebar a")?.focus();
  }
});
watch(selectedCourseId, () => {
  answerData.value = null;
  askError.value = "";
  copyFeedback.value = "";
});
watch(currentPage, (page) => {
  if (page === "graduation" || page === "plan") void loadStudentRecords();
});

function toggleFocusMode(event: KeyboardEvent) {
  if (
    isMobile.value ||
    event.repeat ||
    event.isComposing ||
    event.defaultPrevented ||
    !(event.ctrlKey || event.metaKey) ||
    event.key !== "\\" ||
    document.querySelector('[role="dialog"],[role="alertdialog"]')
  )
    return;
  event.preventDefault();
  if (agentCollapsed.value) void focusAgent();
  else {
    collapseAgent();
    void nextTick(() =>
      workspace.value?.querySelector<HTMLButtonElement>(".agent-reopen")?.focus(),
    );
  }
}
onMounted(async () => {
  window.addEventListener("keydown", toggleFocusMode);
  try {
    const saved = JSON.parse(localStorage.getItem("nutn-workspace-v1") || "{}");
    if (typeof saved.width === "number" && Number.isFinite(saved.width)) setAgentWidth(saved.width);
    agentCollapsed.value = saved.collapsed === true;
  } catch {
    /* Storage may be unavailable. */
  }
  mediaQuery = window.matchMedia("(max-width: 960px)");
  isMobile.value = mediaQuery.matches;
  mediaQuery.addEventListener("change", (event) => {
    isMobile.value = event.matches;
    closeMobileAgent(false);
    if (!event.matches) closeNavigation();
  });
  const savedTheme = localStorage.getItem("nutn-color-theme");
  const systemTheme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  syncTheme(savedTheme === "dark" || savedTheme === "light" ? savedTheme : systemTheme);
  await catalog.load();
  if (currentPage.value === "graduation" || currentPage.value === "plan")
    await loadStudentRecords();
  restoreDraft();
});

onUnmounted(() => {
  window.removeEventListener("keydown", toggleFocusMode);
  document.body.classList.remove("nav-open");
});
</script>

<template>
  <a class="skip" href="#main-content">跳到主要內容</a>
  <Button
    v-if="isMobile"
    class="nav-backdrop"
    type="button"
    aria-label="關閉導覽"
    :hidden="!menuOpen"
    @click="closeNavigation(true)"
  ></Button>
  <aside
    v-if="isMobile"
    id="sidebar"
    class="sidebar"
    :class="{ 'is-open': menuOpen }"
    :inert="!menuOpen"
    aria-label="主要導覽"
    @keydown="handleNavigationKey"
  >
    <RouterLink class="brand" to="/overview" @click="closeNavigation()"
      ><svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
        <path :d="icons.studyMark" /></svg
      ><strong>NUTN</strong><span>課程理解與畢業規劃</span></RouterLink
    >
    <nav class="navigation" aria-label="規劃工作區">
      <RouterLink
        v-for="page in navigationPages"
        :key="page"
        :to="`/${page}`"
        :aria-current="currentPage === page ? 'page' : undefined"
        @click="closeNavigation()"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="navigationIcons[page]" /></svg>
        <span>{{ pages[page].title }}</span>
      </RouterLink>
    </nav>
  </aside>
  <div
    class="app-layout workspace-layout"
    :class="{ 'rail-closed': agentCollapsed }"
    :style="{ '--agent-width': agentWidth + 'px' }"
    :inert="isMobile && menuOpen"
  >
    <header class="topbar workspace-topbar" :inert="isMobile && mobileAgentOpen">
      <div class="topbar-left">
        <Button
          v-if="isMobile"
          id="menu-toggle"
          class="icon-button menu-toggle"
          type="button"
          aria-label="開啟導覽"
          aria-controls="sidebar"
          :aria-expanded="menuOpen"
          @click="onMenuToggle"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.menu" /></svg>
        </Button>
        <RouterLink class="workspace-brand" to="/overview" aria-label="NUTN 畢業規劃，我的首頁"
          ><svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
            <path :d="icons.studyMark" /></svg
          ><strong>NUTN</strong><span>畢業規劃</span></RouterLink
        >
      </div>
      <nav v-if="!isMobile" class="navigation workspace-navigation" aria-label="規劃工作區">
        <RouterLink
          v-for="page in navigationPages"
          :key="page"
          :to="`/${page}`"
          :aria-current="currentPage === page ? 'page' : undefined"
          >{{ pages[page].title }}</RouterLink
        >
      </nav>
      <div class="topbar-actions">
        <Button
          v-if="isMobile"
          ref="mobileAgentTrigger"
          data-variant="secondary"
          type="button"
          aria-controls="workspace-agent-panel"
          :aria-expanded="mobileAgentOpen"
          @click="openMobileAgent"
        >
          開啟顧問
        </Button>
        <ExecutionInspector v-if="developerMode" />
        <SettingsMenu
          @sources="router.push('/sources')"
          :developer-mode="developerMode"
          @toggle-developer-mode="displayMode.toggle"
        />
        <UiTooltip
          v-slot="{ trigger }"
          :text="theme === 'dark' ? '切換為淺色模式' : '切換為深色模式'"
        >
          <Switch
            v-bind="trigger"
            class="theme-switch"
            type="button"
            :checked="theme === 'dark'"
            aria-label="深色模式"
            @checked-change="toggleTheme"
          >
            <svg v-if="theme === 'dark'" viewBox="0 0 24 24" aria-hidden="true">
              <path :d="icons.sun" />
            </svg>
            <svg v-else viewBox="0 0 24 24" aria-hidden="true">
              <path :d="icons.moon" />
            </svg>
          </Switch>
        </UiTooltip>
      </div>
    </header>
    <div ref="workspace" class="workspace-body" :class="{ 'agent-collapsed': agentCollapsed }">
      <Button
        v-if="isMobile && mobileAgentOpen"
        class="mobile-agent-backdrop"
        type="button"
        tabindex="-1"
        aria-label="關閉顧問"
        @click="closeMobileAgent()"
      ></Button>
      <aside
        id="workspace-agent-panel"
        ref="mobileAgentPanel"
        class="workspace-chat"
        :class="{ 'mobile-agent-open': mobileAgentOpen }"
        :role="isMobile ? 'dialog' : undefined"
        :aria-modal="isMobile && mobileAgentOpen ? true : undefined"
        aria-label="Agent 工作區"
        :inert="isMobile && !mobileAgentOpen"
        @keydown="isMobile && handleMobileAgentKey($event)"
      >
        <Button
          v-if="isMobile"
          class="mobile-agent-close"
          data-variant="secondary"
          type="button"
          @click="closeMobileAgent()"
        >
          關閉顧問
        </Button>
        <UiTooltip
          v-if="!isMobile && agentCollapsed"
          v-slot="{ trigger }"
          text="展開對話（Ctrl / ⌘ + ＼）"
          side="right"
        >
          <Button
            v-bind="trigger"
            class="agent-reopen"
            data-variant="icon"
            aria-label="開啟顧問"
            type="button"
            @click="setAgentCollapsed(false)"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronsRight" /></svg>
          </Button>
        </UiTooltip>
        <div v-show="isMobile || !agentCollapsed" class="workspace-chat-content">
          <SharedAgentBar
            ref="agentBar"
            :primary="true"
            :page="currentPage"
            :has-next-step="
              currentPage === 'plan' || (currentPage === 'courses' && !!comparisonPanel?.result)
            "
            @collapse="collapseAgent"
            @route-agent="followAgentRoute"
            @preview-course="previewRecommended"
          >
            <section
              v-if="
                currentPage === 'courses' && comparisonPanel?.result && !comparisonPanel.loading
              "
              class="chat-step"
              aria-label="從比較接續排課"
            >
              <strong role="status"
                >已比較 {{ comparisonPanel.result.courses.length }} 門課，想先排哪門？</strong
              >
              <Button
                v-for="course in comparisonPanel.result.courses"
                :key="course.course_id"
                type="button"
                data-variant="secondary"
                @click="addCoursesToPlan([course.course_id], comparisonPanel.goalDraft.trim())"
                >試排{{ course.title }}</Button
              >
            </section>
            <section
              v-else-if="currentPage === 'plan' && plannerPanel"
              class="chat-step"
              aria-label="排課下一步"
            >
              <template v-if="plannerPanel.stage === 'setup'">
                <strong>{{
                  plannerPanel.queuedCourses.length
                    ? "準備試排：" +
                      plannerPanel.queuedCourses.map((course) => course.title).join("、")
                    : "先看看每學期可以排哪些課"
                }}</strong>
                <Button
                  data-variant="secondary"
                  type="button"
                  :disabled="!plannerPanel.canPreview"
                  @click="plannerPanel.preview()"
                  >用目前設定試排</Button
                >
              </template>
              <template v-else-if="plannerPanel.stage === 'review'">
                <p v-for="item in plannerPanel.selectedCourseOutcomes" :key="item.id">
                  {{ item.title }} ·
                  {{ item.later || (item.term ? "已試排在 " + item.term : item.reason) }}
                </p>
                <strong>想換學期？告訴我課名和要移到的學期。</strong>
                <Button
                  type="button"
                  data-variant="secondary"
                  :disabled="plannerPanel.loading"
                  @click="plannerPanel.jumpToSave()"
                  >去確認並命名</Button
                >
              </template>
              <template v-else
                ><strong>計畫已保存，可以帶走了。</strong
                ><Button data-variant="secondary" type="button" @click="plannerPanel.downloadPlan()"
                  >下載已保存的計畫</Button
                ></template
              >
            </section>
          </SharedAgentBar>
        </div>
      </aside>
      <div
        v-if="!agentCollapsed && !isMobile"
        class="workspace-resizer"
        role="separator"
        tabindex="0"
        aria-label="調整 Agent 工作區寬度"
        aria-orientation="vertical"
        :aria-valuemin="340"
        :aria-valuemax="420"
        :aria-valuenow="agentWidth"
        @pointerdown="resizeAgent"
        @keydown="resizeAgentKey"
      ></div>
      <main
        id="main-content"
        :data-page="currentPage"
        tabindex="-1"
        :inert="isMobile && mobileAgentOpen"
      >
        <div class="page-identity workspace-page-title">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path :d="navigationIcons[currentPage]" />
          </svg>
          <h1>{{ pageInfo.title }}</h1>
          <RouterLink v-if="currentPage === 'advisor'" class="page-back" to="/overview"
            >返回我的首頁</RouterLink
          >
        </div>
        <p class="sr-only">{{ pageInfo.description }}</p>
        <p
          v-if="agentHandoffMessage && agentHandoffPage === currentPage"
          :key="agentHandoffMessage"
          class="agent-handoff-message"
          role="status"
          aria-live="polite"
        >
          {{ agentHandoffMessage }}
        </p>
        <PlanningPreview
          v-show="
            currentPage === 'overview' || currentPage === 'graduation' || currentPage === 'advisor'
          "
          :page="
            currentPage === 'graduation' || currentPage === 'advisor' ? currentPage : 'overview'
          "
          :overview-active="currentPage === 'overview'"
          :courses="courses"
          :loading="loading"
          :error="error"
          :student-records="studentRecords"
          :student-records-loading="studentRecordsLoading"
          :student-records-error="studentRecordsError"
          :initial-exploration="agentExplorationQuestion"
          :initial-team="agentExplorationTeam"
          :auto-run="!developerMode"
          @retry="catalog.load"
          @records-changed="recordsChanged"
          @add-course="addCourseToPlan"
          @add-courses="addCoursesToPlan"
          @compare-courses="compareCoursesFromAdvisor"
          @new-conversation="clearAdvisorHandoff"
          @focus-agent="focusAgent"
        />

        <section
          v-if="currentPage === 'courses'"
          id="courses-page"
          class="courses-page"
          :class="{ 'has-selection': selectedCourse }"
          aria-label="課程探索"
        >
          <nav class="course-task-jump" data-slot="tabs-list" aria-label="課程探索操作">
            <a
              href="#course-catalog"
              data-slot="tabs-tab"
              :data-selected="route.hash !== '#course-comparison-heading' ? '' : undefined"
              :aria-current="route.hash !== '#course-comparison-heading' ? 'location' : undefined"
              @click.prevent="openCourseCatalog"
              >選一門課提問</a
            >
            <RouterLink
              v-slot="{ href, navigate }"
              :to="{ hash: '#course-comparison-heading' }"
              custom
            >
              <a
                :href="href"
                data-slot="tabs-tab"
                :data-selected="route.hash === '#course-comparison-heading' ? '' : undefined"
                :aria-current="route.hash === '#course-comparison-heading' ? 'location' : undefined"
                @click="navigate"
                >比較 2–4 門課</a
              >
            </RouterLink>
          </nav>
          <FavoriteCourses
            :courses="courses"
            @compare="compareCoursesFromAdvisor"
            @plan="addCoursesToPlan"
          />
          <UiDisclosure
            id="course-catalog"
            ref="courseCatalogDetails"
            v-model:open="courseCatalogOpen"
            class="course-catalog-disclosure"
          >
            <template #summary>
              <span class="sr-only">選擇單門課提問</span>課程目錄
              <span v-if="selectedCourse">{{ selectedCourse.title }}</span>
            </template>
            <fieldset class="course-picker">
              <legend class="sr-only">選擇要提問的課程</legend>
              <div class="course-toolbar">
                <CourseFilter v-model="courseFilter" :disabled="asking" />
                <Toggle
                  v-model:pressed="favoritesOnly"
                  class="favorites-only"
                  data-variant="secondary"
                  >已收藏</Toggle
                >
                <label class="course-search" for="course-search-input">
                  <span class="sr-only">課名搜尋</span>
                  <Input
                    id="course-search-input"
                    v-model="courseSearch"
                    type="search"
                    maxlength="80"
                    autocomplete="off"
                    placeholder="輸入課程名稱"
                    :disabled="asking"
                  />
                </label>
                <span id="course-search-count" role="status" aria-live="polite"
                  >{{ filteredCourses.length }} 門課<template v-if="earlierCount">
                    · {{ earlierCount }} 門本學期未開，依過去課綱回答</template
                  ></span
                >
              </div>
              <RadioGroup
                class="course-list"
                name="course"
                :aria-busy="loading"
                :value="selectedCourseId"
                :disabled="asking"
                @value-change="
                  (value) => {
                    if (value) selectCourse(value);
                  }
                "
              >
                <div v-for="course in filteredCourses" :key="course.course_id" class="course-card">
                  <Checkbox
                    class="directory-compare"
                    :aria-label="`加入比較${course.title}`"
                    :checked="directorySelection.includes(course.course_id)"
                    :disabled="
                      asking ||
                      (directorySelection.length >= 4 &&
                        !directorySelection.includes(course.course_id))
                    "
                    @checked-change="
                      (checked) => toggleDirectoryCourse(course.course_id, checked === true)
                    "
                    ><CheckboxIndicator
                  /></Checkbox>
                  <label class="course-choice"
                    ><Radio
                      class="sr-only"
                      :value="course.course_id"
                      :disabled="asking"
                      aria-controls="course-workspace"
                    /><span class="course-title-line"
                      ><strong>{{ course.title }}</strong
                      ><span
                        class="course-kind"
                        data-slot="badge"
                        :data-variant="course.category.includes('待確認') ? 'warning' : 'outline'"
                        :data-kind="
                          course.category === '必修'
                            ? 'required'
                            : course.category.includes('待確認')
                              ? 'pending'
                              : 'elective'
                        "
                        >{{ course.category }}</span
                      ></span
                    >
                    <span class="course-meta"
                      >{{ course.credits }} 學分<template v-if="course.past_terms">
                        · 依 {{ course.term }} 課綱</template
                      ><template v-else-if="currentTerms.length > 1">
                        · 課綱學期 {{ course.term }}</template
                      ></span
                    >
                    <svg class="course-selection" viewBox="0 0 24 24" aria-hidden="true">
                      <path :d="icons.check" />
                    </svg>
                  </label>
                  <Toggle
                    class="course-favorite"
                    :aria-label="`收藏${course.title}`"
                    :pressed="favorites.has(course.course_id)"
                    @pressed-change="favorites.toggle(course.course_id)"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.star" /></svg>
                  </Toggle>
                  <a
                    class="course-source"
                    :href="course.url"
                    target="_blank"
                    rel="noopener noreferrer"
                    :aria-label="`${course.title}官方課綱（另開分頁）`"
                    title="官方課綱（另開分頁）"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path :d="icons.arrowUpRight" />
                    </svg>
                  </a>
                </div>
              </RadioGroup>
              <div
                v-if="directorySelection.length"
                class="directory-selection"
                role="region"
                aria-label="課程比較選取"
              >
                <span>已選 {{ directorySelection.length }} 門課</span>
                <Button
                  type="button"
                  data-variant="primary"
                  :disabled="directorySelection.length < 2"
                  @click="compareCoursesFromAdvisor(directorySelection, '')"
                  >比較選取的課程</Button
                >
                <Button type="button" data-variant="secondary" @click="directorySelection = []"
                  >清除選取</Button
                >
              </div>
              <div
                v-if="!loading && !error && !filteredCourses.length"
                class="course-empty"
                data-slot="empty"
              >
                <p v-if="courseSearch.trim()">
                  沒有符合「{{ courseSearch.trim() }}」的課程；請修改課名或清除搜尋。
                </p>
                <p v-else-if="courseFilter !== 'all'">
                  目前沒有符合修課屬性的課程；可查看全部課程。
                </p>
                <p v-else-if="favoritesOnly">還沒有收藏課程，按星號即可保存有興趣的課。</p>
                <p v-else>目前沒有可選課程，請重新載入課程資料。</p>
                <Button
                  v-if="courseSearch.trim()"
                  data-variant="secondary"
                  type="button"
                  @click="courseSearch = ''"
                  >清除課名搜尋</Button
                >
                <Button
                  v-else-if="courseFilter !== 'all'"
                  data-variant="secondary"
                  type="button"
                  @click="courseFilter = 'all'"
                  >查看全部課程</Button
                >
                <Button
                  v-else-if="favoritesOnly"
                  data-variant="secondary"
                  type="button"
                  @click="favoritesOnly = false"
                  >查看全部課程</Button
                >
                <Button v-else data-variant="secondary" type="button" @click="catalog.load">
                  重新載入課程
                </Button>
              </div>
            </fieldset>
          </UiDisclosure>
          <p v-if="loading" class="selection-hint" role="status">
            <span data-slot="spinner" data-size="sm" aria-hidden="true"
              ><span data-slot="spinner-ring"></span></span
            >正在載入課程資料…
          </p>
          <p v-else-if="error" class="selection-hint query-error" role="alert">
            {{ error }} 請確認本機服務正在執行。
          </p>
          <Button v-if="error" data-variant="secondary" type="button" @click="catalog.load">
            重新載入課程
          </Button>
          <div v-if="draftNotice" class="draft-notice">
            <p>{{ draftNotice }}</p>
            <Button data-variant="secondary" type="button" @click="clearCourseDraft">
              清除問題與選課
            </Button>
          </div>

          <div v-show="!comparingCourses" id="course-workspace" class="course-workspace">
            <section class="qa-panel" aria-labelledby="qa-heading">
              <div
                class="qa-header"
                :data-slot="!selectedCourse && !developerMode ? 'empty' : undefined"
              >
                <div>
                  <h2 id="qa-heading" tabindex="-1">
                    {{ selectedCourse ? `詢問${selectedCourse.title}` : "想了解哪門課？" }}
                  </h2>
                  <p v-if="developerMode || !selectedCourse">
                    {{
                      !developerMode
                        ? "在上方選一門課，或直接問左邊的課程顧問。"
                        : selectedCourse
                          ? "選個問題，或直接寫下你想了解的內容。"
                          : "先選擇上方課程，再輸入問題。"
                    }}
                  </p>
                  <p
                    v-text="courseNotice"
                    class="course-selection-feedback"
                    role="status"
                    aria-live="polite"
                    aria-atomic="true"
                  ></p>
                </div>
              </div>
              <div
                v-if="!developerMode && question.trim() && !answerData && !asking && !askError"
                class="pending-question"
              >
                <p>{{ question }}</p>
                <Button
                  data-variant="primary"
                  type="button"
                  :disabled="!canAsk"
                  @click="submitQuestion()"
                >
                  {{
                    selectedCourse ? `用「${selectedCourse.title}」回答剛才的問題` : "先選擇一門課"
                  }}
                </Button>
              </div>
              <Button
                v-if="
                  !developerMode &&
                  selectedCourse &&
                  !(question.trim() && !answerData && !asking && !askError)
                "
                data-variant="secondary"
                type="button"
                @click="focusAgent(`「${selectedCourse.title}」的`)"
              >
                向顧問追問這門課
              </Button>
              <form v-if="developerMode" id="ask-form" @submit.prevent="submitQuestion()">
                <div class="composer" :data-state="queryState || undefined" :aria-busy="asking">
                  <label for="question">你的問題</label>
                  <ExpandableTextarea
                    id="question"
                    v-model="question"
                    label="你的問題"
                    :maxlength="500"
                    :rows="3"
                    placeholder="例如：這門課會學到什麼？期末能做出什麼？"
                    aria-describedby="question-help query-status"
                    required
                    :disabled="asking || !selectedCourse"
                    @keydown="handleQuestionKeydown"
                  />
                  <div class="composer-bottom">
                    <div id="examples" class="example-section">
                      <Button
                        data-variant="secondary"
                        v-for="example in courseExamples"
                        :key="example"
                        type="button"
                        :aria-label="example"
                        :title="example"
                        :disabled="asking || !selectedCourse"
                        @click="fillExample(example)"
                      >
                        {{
                          example.includes("課綱主題")
                            ? "課綱主題"
                            : example.includes("期末專題一定")
                              ? "專題形式"
                              : example.includes("期末")
                                ? "期末成果"
                                : example.includes("先備")
                                  ? "先備知識"
                                  : example.includes("評量") ||
                                      example.includes("評分") ||
                                      example.includes("如何評")
                                    ? "評量方式"
                                    : "課程內容"
                        }}
                      </Button>
                    </div>
                    <Button
                      id="submit"
                      class="send-button"
                      type="submit"
                      :disabled="!canAsk"
                      :aria-label="asking ? '正在查找' : '送出查詢'"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path :d="icons.arrowRight" />
                      </svg>
                    </Button>
                  </div>
                </div>
                <div class="composer-tools">
                  <GeminiModeSwitch
                    :enabled="mode === 'gemini_enterprise'"
                    :disabled="asking || !selectedCourse"
                    @toggle="toggleGeminiMode"
                  />
                  <span class="character-count">{{ question.length }} / 500</span>
                </div>
                <span id="query-status" class="sr-only" role="status" aria-live="polite">{{
                  asking
                    ? developerMode
                      ? "正在呼叫 read_course_data，再進行 RAG 檢索。"
                      : "正在讀取課綱資料，整理有依據的回答。"
                    : ""
                }}</span>
              </form>
              <p v-if="developerMode" id="mode-help" class="composer-note mode-help">
                {{
                  mode === "gemini_enterprise"
                    ? "Gemini 依課綱證據生成回答，使用 Gemini 額度。"
                    : "目前直接整理課綱證據，不使用模型額度。"
                }}
              </p>
              <OrchestrationPanel
                v-if="developerMode"
                v-model="executor"
                :disabled="asking || !selectedCourse"
                :orchestration="null"
              />
              <UiDisclosure v-if="developerMode" class="query-help" detail summary="提問與暫存說明">
                <p id="question-help" class="composer-note">
                  Ctrl / ⌘ + Enter 送出。課綱未記載的內容會標示證據不足。
                </p>
                <p class="composer-note">
                  問題與選課僅在這個分頁暫存，重新整理可恢復；答案不會暫存。關閉分頁後，問題與選課也會清除。
                </p>
              </UiDisclosure>
              <div class="conversation" aria-live="polite">
                <div v-if="asking" class="loading-state" aria-busy="true">
                  <p>正在查找課綱證據，整理有依據的回答…</p>
                  <div class="skeleton"></div>
                  <div class="skeleton"></div>
                  <div class="skeleton"></div>
                </div>
                <div v-else-if="askError" class="empty">
                  <h3>查詢未完成</h3>
                  <p class="query-error">{{ askError }}</p>
                  <p>問題仍保留，可修改後送出，或重新查詢。</p>
                  <div class="recovery-options">
                    <Button
                      type="button"
                      data-variant="secondary"
                      :disabled="!canAsk"
                      @click="retryQuestion"
                    >
                      重新查詢
                    </Button>
                  </div>
                  <p v-if="mode === 'gemini_enterprise'" class="composer-note">
                    重新查詢會再次嘗試 Gemini，可能使用額外額度。
                  </p>
                </div>
                <template v-else-if="!answerData">
                  <div v-if="developerMode" class="empty">
                    <h3>尚未查詢</h3>
                    <p>送出後，查詢結果會顯示在這裡。</p>
                  </div>
                </template>
                <div v-else class="answer-panel">
                  <p
                    v-if="visibleAnswerReason(answerData, developerMode)"
                    :class="isCourseRefusal(answerData) ? 'answer-refusal' : 'hint'"
                  >
                    {{ visibleAnswerReason(answerData, developerMode) }}
                  </p>
                  <div v-if="displayedAnswer" class="answer">
                    <template v-for="(block, blockIndex) in answerBlocks" :key="blockIndex">
                      <h3 v-if="block.type === 'heading'">
                        <template v-for="(part, partIndex) in block.parts" :key="partIndex">
                          <strong v-if="part.bold">{{ part.text }}</strong
                          ><span v-else>{{ part.text }}</span>
                        </template>
                      </h3>
                      <p v-else-if="block.type === 'paragraph'">
                        <template v-for="(part, partIndex) in block.parts" :key="partIndex">
                          <strong v-if="part.bold">{{ part.text }}</strong
                          ><span v-else>{{ part.text }}</span>
                        </template>
                      </p>
                      <template v-else-if="block.type === 'list'">
                        <component
                          :is="block.ordered ? 'ol' : 'ul'"
                          :start="block.ordered ? block.start : undefined"
                        >
                          <li v-for="(item, itemIndex) in block.items" :key="itemIndex">
                            <template v-for="(part, partIndex) in item" :key="partIndex">
                              <strong v-if="part.bold">{{ part.text }}</strong
                              ><span v-else>{{ part.text }}</span>
                            </template>
                          </li>
                        </component>
                      </template>
                    </template>
                  </div>
                  <GenerationFailure
                    v-else-if="answerData.status === 'generation_failed'"
                    :response="answerData"
                    :source-url="selectedSourceUrl"
                    @retry="retryQuestion"
                    @edit="editQuestion"
                  />
                  <p v-else-if="!isCourseRefusal(answerData)" class="query-error">
                    {{
                      developerMode
                        ? `${generationFailureMessage(answerData)} 可查看下方檢索證據。`
                        : generationFailureMessage(answerData)
                    }}
                  </p>
                  <section
                    v-if="['insufficient_evidence', 'unsupported'].includes(answerData.status)"
                    class="recovery"
                  >
                    <h3>接下來可以怎麼查？</h3>
                    <p v-if="foundAspects.length">
                      目前檢索到的片段涉及：{{
                        foundAspects.map((aspect) => aspectLabels[aspect]).join("、")
                      }}。這只是片段範圍，不是本題已獲得回答。
                    </p>
                    <p v-if="answerData.retrieval?.missing_aspects.length">
                      本次仍缺少：{{
                        answerData.retrieval.missing_aspects
                          .map((aspect) => aspectLabels[aspect] || aspect)
                          .join("、")
                      }}。請查看官方課綱，或向授課教師確認實際要求；不能據此判定課程沒有這項內容。
                    </p>
                    <p v-else>
                      {{
                        selectedCourse?.title || "這門課"
                      }}目前可查詢已收錄的官方課綱；畢業要求與其他課程請向系辦或授課教師確認。
                    </p>
                    <div class="recovery-options">
                      <Button
                        v-for="suggestion in recoverySuggestions"
                        :key="suggestion.aspect"
                        data-variant="secondary"
                        type="button"
                        @click="fillExample(suggestion.question)"
                      >
                        {{ suggestion.label }}
                      </Button>
                      <a
                        class="source-button"
                        :href="selectedSourceUrl"
                        target="_blank"
                        rel="noopener noreferrer"
                        >查看官方課綱</a
                      >
                    </div>
                  </section>
                  <div v-if="answerData.retrieval?.citations?.length" class="citations">
                    <strong>引用來源</strong
                    ><a
                      v-for="(citation, index) in answerData.retrieval.citations"
                      :key="citation.url"
                      :href="citation.url"
                      target="_blank"
                      rel="noopener noreferrer"
                      >{{ index + 1 }}. {{ citation.locator }}</a
                    >
                  </div>
                  <p v-if="answerData.generation" class="hint">
                    {{ developerMode ? generationSummary : userGenerationSummary }}
                  </p>
                  <div class="result-actions">
                    <template v-if="displayedAnswer">
                      <Button data-variant="secondary" type="button" @click="copyAnswer">
                        複製回答
                      </Button>
                      <span class="copy-feedback" role="status"
                        ><span v-if="copyFeedback" :key="copyFeedback">{{
                          copyFeedback
                        }}</span></span
                      >
                    </template>
                    <Button
                      v-else-if="answerData.status !== 'generation_failed'"
                      data-variant="secondary"
                      type="button"
                      @click="editQuestion"
                    >
                      修改問題
                    </Button>
                  </div>
                  <p
                    v-if="answerData.tool_use"
                    class="tool-call-status"
                    :data-state="
                      answerData.tool_use.status === 'tool_executed' ? 'success' : 'error'
                    "
                    role="status"
                  >
                    {{
                      developerMode
                        ? answerData.tool_use.status === "tool_executed"
                          ? "工具完成 · read_course_data"
                          : `工具停止 · ${answerData.tool_use.error?.code || "TOOL_CALL_FAILED"}`
                        : answerData.tool_use.status === "tool_executed"
                          ? "課程資料已讀取。"
                          : "課程資料讀取未完成，請重試。"
                    }}
                  </p>
                  <UiDisclosure
                    v-if="developerMode"
                    class="answer-dev-details"
                    summary="Dev · 本次問答執行與模型診斷"
                  >
                    <Button
                      v-if="hasRun(answerData?.orchestration?.run_id)"
                      data-variant="secondary"
                      type="button"
                      @click="inspectedRun = answerData.orchestration!.run_id"
                      ><svg viewBox="0 0 24 24" aria-hidden="true">
                        <path :d="icons.history" /></svg
                      >在執行紀錄查看</Button
                    >
                    <OrchestrationPanel
                      v-model="executor"
                      :disabled="true"
                      :orchestration="answerData.orchestration"
                      results-only
                    />
                    <dl v-if="answerData.generation?.diagnostics" class="answer-diagnostics">
                      <div>
                        <dt>階段</dt>
                        <dd>{{ answerData.generation.diagnostics.stage }}</dd>
                      </div>
                      <div>
                        <dt>類別</dt>
                        <dd>{{ answerData.generation.diagnostics.category }}</dd>
                      </div>
                      <div v-if="answerData.generation.diagnostics.error_type">
                        <dt>錯誤類型</dt>
                        <dd>{{ answerData.generation.diagnostics.error_type }}</dd>
                      </div>
                      <div v-if="answerData.generation.diagnostics.provider_code != null">
                        <dt>Provider code</dt>
                        <dd>{{ answerData.generation.diagnostics.provider_code }}</dd>
                      </div>
                      <div v-if="answerData.generation.semantic_verification">
                        <dt>原始回答支持方式</dt>
                        <dd>
                          {{
                            answerData.generation.semantic_verification.method ===
                            "exact_public_evidence"
                              ? "逐字課綱句核對（未呼叫第二模型）"
                              : "Gemini 逐項語意核對"
                          }}
                          · {{ answerData.generation.semantic_verification.claim_count }} 項主張
                        </dd>
                      </div>
                      <div v-if="answerData.generation.diagnostics.verification">
                        <dt>語意核對</dt>
                        <dd>
                          {{ answerData.generation.diagnostics.verification.claim_count }} 項主張 ·
                          不支持
                          {{ answerData.generation.diagnostics.verification.unsupported ?? 0 }} ·
                          未確定 {{ answerData.generation.diagnostics.verification.uncertain ?? 0 }}
                        </dd>
                      </div>
                      <div v-if="answerData.generation.diagnostics.verification?.format_reason">
                        <dt>格式拒絕</dt>
                        <dd>
                          {{ answerData.generation.diagnostics.verification.format_reason
                          }}<template
                            v-if="answerData.generation.diagnostics.verification.row_index != null"
                          >
                            · row
                            {{ answerData.generation.diagnostics.verification.row_index }}</template
                          ><template v-if="answerData.generation.diagnostics.verification.field">
                            · {{ answerData.generation.diagnostics.verification.field }}</template
                          >
                        </dd>
                      </div>
                      <div
                        v-if="
                          answerData.generation.diagnostics.verification?.unsupported_ids?.length ||
                          answerData.generation.diagnostics.verification?.uncertain_ids?.length
                        "
                      >
                        <dt>拒絕主張索引（從 0 起）</dt>
                        <dd>
                          不支持：{{
                            answerData.generation.diagnostics.verification?.unsupported_ids?.join(
                              ", ",
                            ) || "無"
                          }}；未確定：{{
                            answerData.generation.diagnostics.verification?.uncertain_ids?.join(
                              ", ",
                            ) || "無"
                          }}
                        </dd>
                      </div>
                    </dl>
                  </UiDisclosure>
                  <UiDisclosure
                    v-if="developerMode && answerData.retrieval"
                    class="inspector"
                    detail
                  >
                    <template #summary>
                      <span>檢索證據<small>{{ answerData.retrieval.index_version }}</small></span>
                      <span class="inspector-summary"
                        >證據覆蓋 {{ answerData.retrieval.covered }} /
                        {{ answerData.retrieval.total }}</span
                      >
                    </template>
                    <div class="inspector-body">
                      <div class="metrics">
                        <p>
                          <span>證據覆蓋</span
                          ><strong
                            >{{ answerData.retrieval.covered }} /
                            {{ answerData.retrieval.total }}</strong
                          ><span>{{
                            answerData.retrieval.missing_aspects.length
                              ? `缺少：${answerData.retrieval.missing_aspects.map((aspect) => aspectLabels[aspect] || aspect).join("、")}`
                              : "必要面向皆有 top-k 證據"
                          }}</span>
                        </p>
                        <p>
                          <span>檢索設定</span><strong>Top-{{ answerData.retrieval.top_k }}</strong
                          ><span
                            >檢索 {{ answerData.retrieval.latency_ms }} ms ·
                            {{ answerData.retrieval.algorithm }}</span
                          >
                        </p>
                      </div>
                      <div id="aspects">
                        <span
                          v-for="aspect in answerData.retrieval.required_aspects"
                          :key="aspect"
                          class="aspect"
                          :class="{
                            missing: !answerData.retrieval.aspect_evidence?.[aspect]?.length,
                          }"
                        >
                          {{ aspectLabels[aspect] || aspect }} ·
                          {{
                            answerData.retrieval.aspect_evidence?.[aspect]?.join(", ") || "缺證據"
                          }}
                        </span>
                      </div>
                      <div class="table-wrap">
                        <table>
                          <caption>
                            候選片段與排序分數
                          </caption>
                          <thead>
                            <tr>
                              <th>片段／定位</th>
                              <th>BM25</th>
                              <th>TF-IDF</th>
                              <th>RRF</th>
                              <th>狀態</th>
                            </tr>
                          </thead>
                          <tbody>
                            <tr
                              v-for="(candidate, index) in retrievalCandidates"
                              :key="candidate.chunk_id"
                            >
                              <td>
                                <strong>{{ index + 1 }}. {{ candidate.chunk_id }}</strong>
                                <small>{{ candidate.locator }}</small>
                                <UiDisclosure detail summary="查看證據摘要">
                                  <p>{{ candidate.text }}</p>
                                </UiDisclosure>
                              </td>
                              <td class="number">{{ candidate.bm25_score.toFixed(4) }}</td>
                              <td class="number">{{ candidate.tfidf_cosine_score.toFixed(4) }}</td>
                              <td class="number">{{ candidate.rrf_score.toFixed(4) }}</td>
                              <td>{{ candidate.selected ? "採用" : "未採用" }}</td>
                            </tr>
                            <tr v-if="!retrievalCandidates.length">
                              <td colspan="5">沒有符合的片段。</td>
                            </tr>
                          </tbody>
                        </table>
                      </div>
                      <p class="small-note">
                        檢索結果只代表目前索引與 top-k
                        片段；未出現在片段中的事實仍需查看官方來源確認。
                      </p>
                    </div>
                  </UiDisclosure>
                  <section
                    v-if="developerMode && answerData.tool_use"
                    class="tool-evidence rag-tool-evidence"
                    id="read-tool-evidence"
                  >
                    <div class="tool-evidence-header">
                      <div>
                        <h3>課程資料讀取紀錄</h3>
                        <p>
                          查詢時先透過 <code>read_course_data</code> 讀取課程資料，再查找課綱證據。
                        </p>
                      </div>
                    </div>
                    <UiDisclosure
                      v-if="toolTrace"
                      class="tool-trace"
                      detail
                      summary="查看讀取工具的執行細節"
                    >
                      <pre class="tool-trace-code">{{ safeToolTrace(toolTrace) }}</pre>
                    </UiDisclosure>
                  </section>
                </div>
              </div>
            </section>
          </div>
          <CourseComparison
            v-show="comparingCourses"
            ref="comparisonPanel"
            :courses="courses"
            :initial-course-ids="agentComparisonCourseIds"
            :auto-run="!developerMode"
            @add-course="addCourseToPlan"
            @add-courses="addCoursesToPlan"
          />
        </section>

        <section
          v-if="planVisited"
          v-show="currentPage === 'plan'"
          class="plan-page"
          aria-labelledby="semester-planner-heading"
        >
          <SemesterPlanner
            ref="plannerPanel"
            :preview-request="previewRequest"
            :courses="courses"
            :record-count="
              studentRecords?.status === 'imported'
                ? studentRecords.summary.record_count
                : studentRecords
                  ? 0
                  : null
            "
          />
          <UiDisclosure
            v-model:open="planningHelpOpen"
            class="plan-secondary"
            summary="查詢規則與規劃問題"
          >
            <PlanningAssistant
              :developer-mode="developerMode"
              :courses="courses"
              :initial-question="agentPlanningQuestion"
              :auto-run="!developerMode"
            />
          </UiDisclosure>
          <UiDisclosure class="plan-secondary" summary="單門課筆記">
            <section class="semester-overview" aria-label="單門課筆記預覽">
              <div>
                <h2>{{ savedDraft?.semester || semester || "尚未填寫學期" }} 單門課筆記</h2>
                <p>
                  {{ savedDraft ? "本次保存的草稿" : "尚未保存的預覽" }} ·
                  單門課草稿獨立於上方多學期候選計畫
                </p>
              </div>
              <dl>
                <div>
                  <dt>必修</dt>
                  <dd>
                    {{
                      draftCourse
                        ? draftCourse.category === "必修"
                          ? draftCourse.credits
                          : 0
                        : "—"
                    }}
                    學分
                  </dd>
                </div>
                <div>
                  <dt>選修</dt>
                  <dd>
                    {{
                      draftCourse
                        ? draftCourse.category !== "必修"
                          ? draftCourse.credits
                          : 0
                        : "—"
                    }}
                    學分
                  </dd>
                </div>
                <div>
                  <dt>合計</dt>
                  <dd>{{ draftCourse?.credits ?? "—" }} 學分</dd>
                </div>
              </dl>
              <p class="semester-course">
                {{ draftCourse?.title || "課程資料尚未載入"
                }}<span>{{ draftCourse?.category || "待確認" }}</span>
              </p>
              <p class="composer-note">以上只計算這份單門課草稿，不代表整學期課表或已確認開課。</p>
            </section>
            <section class="qa-panel" aria-labelledby="single-course-note-heading">
              <div class="qa-header">
                <div>
                  <h2 id="single-course-note-heading">保存單門課規劃筆記</h2>
                  <p>這只會保存規劃筆記，不會送出選課或修改校務資料。</p>
                </div>
                <RouterLink class="source-button" to="/courses">回到探索課程</RouterLink>
              </div>
              <form class="plan-form" @submit.prevent="submitPlan">
                <p>規劃課程：<strong>{{ draftCourse?.title || draft.courseId }}</strong></p>
                <label for="plan-semester">規劃學期</label>
                <Input
                  id="plan-semester"
                  v-model="semester"
                  name="semester"
                  pattern="[0-9]{3}-[12]"
                  maxlength="5"
                  required
                  aria-describedby="plan-semester-help"
                  :disabled="savingDraft"
                />
                <p id="plan-semester-help" class="composer-note">
                  例如 116-1：116 學年度第 1 學期。格式為 3 位數學年度－1 或 2。
                </p>
                <label for="plan-note">規劃備註（選填）</label>
                <ExpandableTextarea
                  id="plan-note"
                  v-model="planNote"
                  label="規劃備註"
                  name="plan-note"
                  :maxlength="1000"
                  :rows="4"
                  placeholder="例如：先閱讀課綱，再評估是否安排這門課。"
                  :disabled="savingDraft"
                />
                <Button data-variant="primary" type="submit" :disabled="!canSaveDraft">
                  {{ savingDraft ? "正在保存…" : "保存草稿" }}
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path :d="icons.arrowRight" />
                  </svg>
                </Button>
                <p class="composer-note">
                  草稿保存於服務所在的電腦；重新整理不會自動載入。這不是正式選課。
                </p>
                <p class="composer-note" role="status" aria-live="polite">
                  {{ draftResultMessage }}
                </p>
              </form>
              <section class="plan-summary" aria-labelledby="draft-summary-heading">
                <h3 id="draft-summary-heading">
                  {{ savedDraft ? "本次已保存的單門課筆記" : "單門課筆記預覽" }}
                </h3>
                <dl>
                  <dt>規劃課程</dt>
                  <dd>
                    {{ draftCourse?.title || draft.courseId
                    }}<template v-if="draftCourse"> · {{ draftCourse.credits }} 學分</template>
                  </dd>
                  <dt>規劃學期</dt>
                  <dd>{{ savedDraft?.semester || semester || "尚未填寫" }}</dd>
                  <dt>規劃備註</dt>
                  <dd>{{ (savedDraft ? savedDraft.plan_note : planNote) || "未填寫備註" }}</dd>
                  <template v-if="savedDraft">
                    <dt>草稿編號</dt>
                    <dd>{{ savedDraft.draft_id }}</dd>
                  </template>
                </dl>
                <p class="composer-note">
                  {{
                    savedDraft
                      ? "此處顯示本次最近保存的一份單門課筆記。"
                      : "這份草稿尚未保存；按「保存草稿」才會寫入，備註可留空。"
                  }}
                </p>
              </section>
              <p
                v-if="draftToolCallStatus"
                class="tool-call-status"
                :data-state="draftToolCallState"
                role="status"
                aria-live="polite"
              >
                {{ developerMode ? draftToolCallStatus : userDraftToolStatus }}
              </p>
              <section
                v-if="developerMode"
                class="tool-evidence"
                aria-labelledby="tool-evidence-heading"
              >
                <div class="tool-evidence-header">
                  <div>
                    <h3 id="tool-evidence-heading">草稿保存紀錄</h3>
                    <p>
                      按下「保存草稿」即確認寫入。執行細節包含參數驗證、保存結果與
                      <code>functionResponse</code>。
                    </p>
                  </div>
                </div>
                <div class="tool-evidence-list">
                  <article class="tool-evidence-row">
                    <div class="tool-evidence-meta">
                      <div>
                        <span class="tool-evidence-kind">WRITE · 確認後寫入</span>
                        <strong>save_plan_draft</strong>
                      </div>
                    </div>
                    <p class="tool-evidence-status" :data-state="draftEvidenceState">
                      {{ draftEvidenceStatus }}
                    </p>
                    <UiDisclosure
                      v-if="draftToolTrace"
                      class="tool-trace"
                      detail
                      :open="draftTraceOpen"
                      @update:open="syncPlanTrace"
                      summary="查看保存工具的執行細節"
                    >
                      <pre class="tool-trace-code">{{ safeToolTrace(draftToolTrace) }}</pre>
                    </UiDisclosure>
                  </article>
                </div>
              </section>
            </section>
          </UiDisclosure>
        </section>

        <SourcesPanel v-if="currentPage === 'sources'" />
        <footer class="page-footer">
          <span>NUTN 資工系課程理解與畢業規劃 Agent</span>
        </footer>
      </main>
    </div>
  </div>
</template>

<style scoped>
.plan-secondary {
  margin-top: 24px;
  padding: 14px 24px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--surface);
}

.plan-secondary > :deep(.ui-disclosure-trigger) {
  cursor: pointer;
  font-size: var(--text-lg);
  font-weight: 700;
}

.plan-secondary[data-open] > :deep(.ui-disclosure-trigger) {
  margin-bottom: 20px;
}

.plan-secondary .qa-header h2 {
  font-size: var(--text-md);
}

.plan-secondary .qa-panel {
  max-width: none;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 32px;
}

.plan-secondary .qa-panel > .qa-header,
.plan-secondary .qa-panel > .tool-evidence,
.plan-secondary .qa-panel > .tool-call-status {
  grid-column: 1 / -1;
}

@media (max-width: 900px) {
  .plan-secondary .qa-panel {
    display: block;
  }
}

.course-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0;
}
.course-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.course-search {
  flex: 1;
  min-width: 200px;
}
.course-card {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr) 36px 36px;
  align-items: center;
  gap: 12px;
  padding: 8px 12px;
  border: 0;
  border-bottom: 1px solid var(--rule);
  border-radius: 0;
  background: transparent;
}
@media (hover: hover) and (pointer: fine) {
  .course-card:hover {
    background: var(--surface);
  }
}
.course-choice {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 144px;
  align-items: center;
  min-height: 48px;
  padding: 4px 0;
  gap: 16px;
}
.course-title-line {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 96px;
  gap: 16px;
  align-items: center;
}
.course-title-line strong {
  color: var(--ink);
  font-size: var(--text-md);
  font-weight: 700;
}
.course-selection {
  display: none;
}
.course-meta {
  text-align: right;
}
.course-favorite,
.course-source {
  position: static;
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
}
.course-favorite svg {
  width: 18px;
  height: 18px;
  stroke-linejoin: round;
}
.course-favorite:not(#v) {
  border-color: transparent;
  background: transparent;
  box-shadow: none;
  color: var(--muted);
}
.course-favorite[aria-pressed="true"]:not(#v) {
  color: var(--accent);
}
.course-favorite[aria-pressed="true"] svg {
  fill: currentColor;
}
.course-card:has(.directory-compare[data-checked]) {
  background: var(--accent-soft);
  box-shadow: inset 3px 0 var(--accent);
}
.directory-selection {
  position: sticky;
  bottom: 0;
  z-index: 1;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: var(--surface);
  border-top: 1px solid var(--rule);
}
@media (max-width: 700px) {
  .course-choice {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }
  .course-title-line {
    display: flex;
  }
  .course-meta {
    text-align: left;
  }
  .course-search {
    flex-basis: 100%;
  }
  .course-search :deep(input) {
    width: 100%;
  }
}
.chat-step {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px 0;
  border-top: 1px solid var(--rule);
}
.chat-step strong {
  width: 100%;
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}
</style>
