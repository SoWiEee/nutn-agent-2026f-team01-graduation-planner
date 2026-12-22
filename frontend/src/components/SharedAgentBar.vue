<script setup lang="ts">
import { advisorGoalDraft as recentGoal } from "../stores/planSelection";
import { hasRun, inspectedRun } from "../executionTrace";
import { icons } from "../icons";
import { isDistress, isStrained } from "../distress";
import { computed, nextTick, onUnmounted, ref, watch } from "vue";
import AgentNotebook from "./AgentNotebook.vue";
import AgentMemoryProposal from "./AgentMemoryProposal.vue";
import AgentPlanSave from "./AgentPlanSave.vue";
import AgentPlanEdit from "./AgentPlanEdit.vue";
import {
  isPlanEdit,
  planBusy,
  planMessage,
  planProposal,
  proposePlanEdit,
} from "../stores/planCollaboration";
import { Button } from "@ui-sdk/vue/button";
import { Checkbox, CheckboxIndicator } from "@ui-sdk/vue/checkbox";
import { createInputController } from "@ui-sdk/vue/input";
import { Textarea } from "@ui-sdk/vue/textarea";
import { Switch } from "@ui-sdk/vue/switch";
import { compareCourses, coordinateAgentTeam, routeAgentRequest } from "../api";
import { assessmentComparisonSummary, practicalComparisonSummary } from "../comparisonPresentation";
import {
  coursePlacement,
  CREDIT_LIMITS,
  creditLimitReply,
  namedPlanCourse,
  planReply,
  requestedCreditLimit,
} from "../planReply";
import { asksToRemember } from "../stores/planSelection";
import { asksToDownloadPlan, asksToSavePlan, planSaveTarget } from "../stores/planSave";
import type { AgentRouteChoice, AgentRouteResponse, CentralAgentResponse } from "../types";
import { useDisplayModeStore } from "../stores/displayMode";
import { useCatalogStore } from "../stores/catalog";
import { comparisonGoal, comparisonTitles } from "../stores/comparisonContext";
import UiDisclosure from "./UiDisclosure.vue";
import UiTooltip from "./UiTooltip.vue";

const displayMode = useDisplayModeStore();
const catalog = useCatalogStore();
const props = withDefaults(
  defineProps<{ primary?: boolean; page?: string; hasNextStep?: boolean }>(),
  {
    primary: false,
    page: "",
  },
);

const emit = defineEmits<{
  collapse: [];
  previewCourse: [id: string, goal: string];
  routeAgent: [
    handoff: {
      choice: AgentRouteChoice;
      question: string;
      course?: string;
      courses?: string[];
      team?: CentralAgentResponse;
      /** The advisor's reply is already in the chat; the page only adds detail. */
      answered?: boolean;
    },
  ];
}>();

const bar = ref<HTMLElement | null>(null);
const questionController = createInputController();
const question = ref("");
const hasStarted = ref(false);
const notebook = ref<InstanceType<typeof AgentNotebook> | null>(null);
const memory = ref<InstanceType<typeof AgentMemoryProposal> | null>(null);
const planSave = ref<InstanceType<typeof AgentPlanSave> | null>(null);
function addTurn(role: "user" | "agent", text: string) {
  turns.value = [...turns.value, { role, text }].slice(-MAX_TURNS);
}
const addAgentTurn = (text: string) => addTurn("agent", text);
const pendingQuestion = ref("");
const followed = ref(false);
const result = ref<AgentRouteResponse | null>(null);
const teamResult = ref<CentralAgentResponse | null>(null);
const courseIntent = computed(
  () =>
    teamResult.value !== null &&
    "intent" in teamResult.value &&
    teamResult.value.intent === "courses",
);
const courseMatches = computed(() => (courseIntent.value ? (teamResult.value?.matches ?? []) : []));
// Electives with no syllabus this term can be named, but not compared or put into a plan.
const syllabusMatches = computed(() => courseMatches.value.filter((match) => !match.past_terms));
const comparisonSelection = ref<string[]>([]);
const offlineChosen = ref(false);
const needsConsent = ref(false);
function chooseMode(useGemini: boolean) {
  const pending = needsConsent.value;
  geminiEnabled.value = useGemini;
  if (pending && question.value.trim()) void submit();
  else questionController.focus();
}
const geminiEnabled = computed({
  get: () => displayMode.geminiFor("agent"),
  set: (value: boolean) => {
    displayMode.setGemini("agent", value);
    offlineChosen.value = !value;
    needsConsent.value = false;
  },
});
const sessionId = ref<string>();
const loading = ref(false);
/** A request handled on this device; it has no cancel button, only a status line. */
const working = ref(false);
const error = ref("");
const turns = ref<{ role: "user" | "agent"; text: string }[]>([]);
const elapsedSeconds = ref(0);
let waitingTimer: ReturnType<typeof setInterval> | undefined;
let pendingRequest: AbortController | undefined;
const conversation = ref<HTMLElement | null>(null);
// The whole conversation stays readable; the cap only bounds memory on very long sessions.
const MAX_TURNS = 200;

// Keep the newest turn in view instead of leaving the panel scrolled to its first turn.
watch(
  () => turns.value,
  async () => {
    await nextTick();
    const panel = conversation.value;
    const latest = panel?.querySelector(".shared-agent-turns > li:last-child");
    if (!panel || !latest) return;
    panel.scrollTop += latest.getBoundingClientRect().top - panel.getBoundingClientRect().top - 8;
  },
);
// A change to approve comes after the turn that asked for it; bring its buttons into view too.
watch(planProposal, async (proposal) => {
  if (!proposal) return;
  await nextTick();
  const panel = conversation.value;
  const card = panel?.querySelector(".agent-plan-edit");
  if (!panel || !card) return;
  const hidden = card.getBoundingClientRect().bottom - panel.getBoundingClientRect().bottom;
  if (hidden > 0) panel.scrollTop += hidden + 8;
});
onUnmounted(() => {
  clearInterval(waitingTimer);
  pendingRequest?.abort();
});

// Resolve only the last recommendation list. Never infer an ID from generated prose.
type Choice = NonNullable<CentralAgentResponse["matches"]>[number];
const recent = ref<Choice[]>([]);

type Schedulable = { course_id: string; title: string; taken?: string };
// What 「幫我排進去」 can mean: the last suggestions, plus a course asked about since then.
const suggested = ref<Schedulable[]>([]);
const discussed = ref<Schedulable>();
const scheduleOptions = ref<Schedulable[]>([]);

const blocked = ref<NonNullable<CentralAgentResponse["excluded"]>>([]);
function previewCourse(course: { course_id: string }) {
  emit("previewCourse", course.course_id, recentGoal.value);
  followed.value = true;
}

// 「剛剛推薦的」「這兩門」「第二門」 point at something said earlier.
const POINTS_BACK =
  /剛剛|剛才|推薦的|[這那](?:一|幾|兩|三|些)?[門堂些]|第[一二三四五六七八九十\d]+(?:門|堂|個(?!學期))|\b(?:schedule|add|put|take) (?:it|them|this|that)\b/i;
// 「那就排進下學期」 leaves the course out, but 「把課排到畢業」 and 「剩下的必修排進去」 ask for a whole plan.
const LEAVES_COURSE_OUT = /試排|[排放加]進|排入|[排放]到/;
const ASKS_FOR_PLAN = /課(?!計畫|表)|必修|選修|學分|畢業|一路|到大[一二三四]/;
const meansEarlier = (text: string) =>
  POINTS_BACK.test(text) || (LEAVES_COURSE_OUT.test(text) && !ASKS_FOR_PLAN.test(text));

/** One course when the request is clear, several when the student has to pick, none when it fits nothing. */
function coursesToSchedule(text: string, guess?: Schedulable | null): Schedulable[] {
  const named = suggested.value.filter((item) => text.includes(item.title));
  if (named.length) return named;
  const ordinal = text.match(/第([一二三四五六七八九十\d]+)(?:門|堂|個(?!學期))/u)?.[1];
  if (ordinal) {
    const index = Number(ordinal) || "一二三四五六七八九十".indexOf(ordinal) + 1;
    return index ? suggested.value.slice(index - 1, index) : [];
  }
  if (discussed.value && /[這那](?:一)?[門堂個]|它|\b(?:it|this|that)\b/i.test(text))
    return [discussed.value];
  const options = [
    ...suggested.value,
    ...(discussed.value ? [discussed.value] : []),
    // The router's reading stays one of the choices, in case the course was named in a way not recognised.
    ...(guess ? [guess] : []),
  ];
  return options.filter(
    (item, at) => options.findIndex((other) => other.course_id === item.course_id) === at,
  );
}

const TAKEN_TEXT: Record<string, string> = {
  已回報通過: "你已經修過",
  正在修習: "你這學期正在修",
};
const takenText = (title: string, reason: string) =>
  TAKEN_TEXT[reason]
    ? `${TAKEN_TEXT[reason]}「${title}」，不重複排入。`
    : `「${title}」${reason}，不重複排入。`;

/** The preview is never saved; a course already taken is not scheduled again. */
function schedule(course: Schedulable) {
  scheduleOptions.value = [];
  const taken = course.taken ?? blocked.value.find((item) => item.title === course.title)?.reason;
  addAgentTurn(
    taken
      ? `${takenText(course.title, taken)}想找其他選修，還是先試做一個作品？`
      : `試排「${course.title}」，先核對修課紀錄與歷年開課。預覽不會保存，確認後可在修課計畫保存。`,
  );
  if (!taken) previewCourse(course);
}

function resolveRecommended(text: string) {
  const named = recent.value.filter((item) => text.includes(item.title));
  if (named.length) return named;
  if (catalog.courses.some((course) => text.includes(course.title))) return [];
  const ordinal = text.match(/第([一二三四五1-5])(?:門|個|堂)/u)?.[1];
  if (ordinal) {
    const index = Number(ordinal) || "一二三四五".indexOf(ordinal) + 1;
    return recent.value.slice(index - 1, index);
  }
  return meansEarlier(text) ? recent.value : [];
}

const starters = [
  { icon: icons.compass, label: "我還不確定方向", text: "我還不確定要往哪個方向" },
  { icon: icons.graduationCap, label: "還差哪些畢業要求？", text: "我還差哪些畢業要求？" },
  { icon: icons.columns, label: "比較兩門課", text: "比較計算機圖學和資料結構" },
  { icon: icons.calendar, label: "排下學期的課", text: "幫我排下學期的修課計畫" },
] as const;
// The same mark stands for the same destination in the top navigation.
const intentIcons: Record<string, string> = {
  course_question: icons.bookOpen,
  course_compare: icons.columns,
  graduation_progress: icons.graduationCap,
  semester_plan: icons.calendar,
  interest_exploration: icons.compass,
};
const tracedRunId = computed(() => teamResult.value?.run_id || result.value?.run_id || "");

function newChat() {
  if (
    loading.value ||
    working.value ||
    planBusy.value ||
    planProposal.value ||
    notebook.value?.busy ||
    notebook.value?.proposal ||
    memory.value?.proposal ||
    planSave.value?.busy ||
    planSave.value?.proposal
  )
    return;
  turns.value = [];
  recent.value = [];
  blocked.value = [];
  suggested.value = [];
  discussed.value = undefined;
  scheduleOptions.value = [];
  recentGoal.value = "";
  sessionId.value = undefined;
  pendingQuestion.value = "";
  result.value = null;
  teamResult.value = null;
  comparisonSelection.value = [];
  followed.value = false;
  error.value = "";
  planMessage.value = "";
  hasStarted.value = false;
  needsConsent.value = false;
  notebook.value?.close();
  memory.value?.reset();
  planSave.value?.reset();
  void nextTick(() => questionController.focus());
}

function ask(text: string) {
  question.value = text;
  void submit();
}

/**
 * Requests the chat settles with the plan, notebook or memory on this device.
 * It decides at once and returns the work to run, or null when the router should answer.
 */
function handleHere(text: string): (() => void | Promise<void>) | null {
  const onPlanPage = props.page === "plan";
  const gemini = geminiEnabled.value;
  const target = planSaveTarget.value;
  if (memory.value && asksToRemember(text))
    return async () => {
      addAgentTurn(await memory.value!.remember(text, gemini));
    };
  if (planSave.value && asksToSavePlan(text, onPlanPage))
    return async () => void (await planSave.value!.handle(text, gemini));
  if (asksToDownloadPlan(text, onPlanPage))
    return () =>
      addAgentTurn(
        target?.download?.()
          ? "已下載這份計畫。列印或其他格式，在計畫右上角的選單。"
          : "下載的是保存過的版本，畫面上這份還沒保存。先說「存起來」，保存後就能下載。",
      );
  if (isPlanEdit(text))
    return async () => {
      await proposePlanEdit(text, gemini);
      // A proposal shows its own card; anything else is an answer in the thread.
      if (planProposal.value || !planMessage.value) return;
      addAgentTurn(planMessage.value);
      planMessage.value = "";
    };
  if (!onPlanPage) return null;
  const credits = requestedCreditLimit(text);
  if (credits !== null && target?.setMaxCredits && target.view?.())
    return async () => {
      const applied = await target.setMaxCredits!(
        Math.min(CREDIT_LIMITS.max, Math.max(CREDIT_LIMITS.min, credits)),
      );
      const view = target.view!();
      addAgentTurn(
        applied && view
          ? creditLimitReply(credits, view)
          : "學分上限沒有改成功，原本的安排保留；原因寫在修課計畫頁上。",
      );
    };
  const reply = planReply(text, target?.view?.() ?? null);
  return reply ? () => addAgentTurn(reply) : null;
}

async function submit() {
  const text = question.value.trim();
  if (!text || loading.value || working.value || planBusy.value) return;
  // Someone in distress gets the local support reply at once, before any choice about Gemini.
  const distress = isDistress(text);
  if (!distress && !geminiEnabled.value && !offlineChosen.value && !displayMode.developerMode) {
    needsConsent.value = true;
    return;
  }
  hasStarted.value = true;
  if (!distress && !asksToRemember(text) && notebook.value?.handle(text)) {
    question.value = "";
    return;
  }
  const work = distress || isStrained(text) ? null : handleHere(text);
  if (work) {
    question.value = "";
    addTurn("user", text);
    working.value = true;
    try {
      await work();
    } finally {
      working.value = false;
    }
    return;
  }
  // A stated preference is offered for saving alongside the answer; it waits for approval.
  if (!distress) void memory.value?.consider(text, geminiEnabled.value);
  loading.value = true;
  followed.value = false;
  error.value = "";
  result.value = null;
  teamResult.value = null;
  comparisonSelection.value = [];
  scheduleOptions.value = [];
  const previous = [...turns.value].reverse().find((turn) => turn.role === "user")?.text ?? "";
  // Resolve references to the publicly selected courses before calling the existing router.
  const refersToSelection =
    comparisonTitles.value.length >= 2 &&
    /這兩門|這幾門|這些課|兩門課|哪門|哪一門|哪個比較/.test(text) &&
    !catalog.courses.some((course) => text.includes(course.title));
  const routedText = refersToSelection
    ? `比較 ${comparisonTitles.value.join("、")}：${text}`.slice(0, 500)
    : text;
  const references = resolveRecommended(text);
  const context = refersToSelection
    ? ""
    : [
        previous,
        recent.value.length
          ? "上輪公開課程：" + recent.value.map((item) => item.title).join("、")
          : "",
      ]
        .filter(Boolean)
        .join("；")
        .slice(-500);
  turns.value = [...turns.value, { role: "user", text } as const].slice(-MAX_TURNS);
  question.value = "";
  elapsedSeconds.value = 0;
  const started = performance.now();
  waitingTimer = setInterval(() => {
    elapsedSeconds.value = Math.floor((performance.now() - started) / 1000);
  }, 1000);
  pendingRequest = new AbortController();
  const options = { currentCourse: catalog.selectedCourseId, signal: pendingRequest.signal };
  // The disabled input drops focus; hand it to the cancel button so the keyboard stays here.
  void nextTick(() => bar.value?.querySelector<HTMLButtonElement>(".shared-agent-cancel")?.focus());
  try {
    const response =
      geminiEnabled.value && !distress
        ? await coordinateAgentTeam(
            routedText,
            sessionId.value,
            context,
            geminiEnabled.value,
            options,
          )
        : await routeAgentRequest(routedText, context, options);
    const route = "route" in response ? response.route : response;
    let comparisonAnswer = "";
    const comparing =
      route.status === "routed" &&
      route.choice?.intent === "course_compare" &&
      (route.courses?.length ?? 0) >= 2;
    const practical = /實作|實驗|專題|動手/.test(text);
    if (comparing && /你(?:比較|最)?(?:喜歡|推薦|會選)/.test(text)) {
      comparisonAnswer =
        "我沒有自己的偏好，不過可以幫你對照。你比較在意哪一點：有沒有實作、怎麼評量，還是跟你想做的東西近不近？";
    } else if (comparing && (practical || /涼|甜|好過|輕鬆|硬|評量|評分|考試/.test(text))) {
      try {
        const comparison = await compareCourses(route.courses!.map((course) => course.course_id));
        comparisonAnswer = practical
          ? practicalComparisonSummary(comparison)
          : assessmentComparisonSummary(comparison);
      } catch {
        comparisonAnswer = "暫時無法取得課綱比較資料，請到比較頁重試。";
      }
      if (pendingRequest.signal.aborted) throw new DOMException("aborted", "AbortError");
    }
    if ("route" in response) {
      teamResult.value = response;
      if (response.session_id) sessionId.value = response.session_id;
      if (response.intent === "courses")
        comparisonSelection.value = (response.matches ?? [])
          .filter((match) => !match.past_terms)
          .slice(0, 4)
          .map((match) => match.course_id);
    }
    if ("route" in response && response.status !== "handoff") {
      recent.value = (response.matches ?? []).filter((match) => !match.past_terms);
      blocked.value = response.excluded ?? [];
      recentGoal.value = response.goal?.trim() || "";
      // A reply without courses keeps the last suggestions, so 「排進去」 still has something to mean.
      if (response.intent === "courses") {
        suggested.value = response.matches ?? [];
        discussed.value = undefined;
      }
    }
    if (route.choice?.intent === "course_question" && route.course) discussed.value = route.course;
    let scheduled = route.choice?.intent === "semester_plan" ? route.course : null;
    // The router either picked a course from the conversation or left it open: settle it here.
    const unsettled =
      route.choice?.intent === "semester_plan" &&
      (scheduled
        ? route.course_basis === "context"
        : geminiEnabled.value &&
          (suggested.value.length > 0 || !!discussed.value) &&
          meansEarlier(text) &&
          ![...catalog.courses, ...blocked.value].some((item) => text.includes(item.title)));
    const possible = unsettled ? coursesToSchedule(text, scheduled) : [];
    // With other courses to choose from, one already taken is explained instead of offered.
    const open = possible.filter((course) => !course.taken);
    const taken = open.length ? possible.filter((course) => course.taken) : [];
    const candidates = open.length ? open : possible;
    if (unsettled) scheduled = candidates.length === 1 ? candidates[0] : null;
    if (!displayMode.developerMode && route.choice?.intent === "semester_plan") {
      // Already in the plan on screen: say where it is instead of previewing it again.
      const view = planSaveTarget.value?.view?.() ?? null;
      const placed =
        candidates.length < 2 && view && namedPlanCourse(scheduled?.title ?? text, view);
      const reply = planReply(text, view) ?? (placed ? coursePlacement(placed, view) : null);
      if (reply) {
        addAgentTurn(reply);
        return;
      }
    }
    if (unsettled && !candidates.length) {
      addAgentTurn("我找不到你指的是哪一門，請告訴我想試排的課名。");
      return;
    }
    if (candidates.length > 1 || taken.length) {
      addAgentTurn(
        taken.map((course) => takenText(course.title, course.taken!)).join("") +
          (taken.length
            ? "剛剛談到的其他課，想試排哪一門？"
            : "剛剛談到不只一門課，想試排哪一門？"),
      );
      scheduleOptions.value = candidates;
      return;
    }
    if (scheduled) {
      schedule(scheduled);
      return;
    }
    if (
      !displayMode.developerMode &&
      route.choice?.intent === "semester_plan" &&
      geminiEnabled.value
    ) {
      const excluded =
        blocked.value.find((item) => text.includes(item.title)) ??
        (blocked.value.length === 1 &&
        !recent.value.length &&
        /剛剛|那門|這門|推薦的/.test(text) &&
        !catalog.courses.some((course) => text.includes(course.title))
          ? blocked.value[0]
          : undefined);
      if (references.length || excluded || /第[一二三四五1-5]門|剛剛推薦的/.test(text)) {
        const chosen = references.length === 1 ? references[0] : undefined;
        const reply = excluded
          ? `${takenText(excluded.title, excluded.reason)}想找其他選修，還是先試做一個作品？`
          : chosen
            ? `試排「${chosen.title}」，先核對修課紀錄與歷年開課。預覽不會保存。`
            : references.length
              ? "想試排哪一門？" + references.map((item) => item.title).join("、")
              : "請告訴我想試排的課名，我還無法確認你指的是哪一門。";
        turns.value = [...turns.value, { role: "agent" as const, text: reply }].slice(-MAX_TURNS);
        if (chosen && !excluded) previewCourse(chosen);
        else if (!excluded) scheduleOptions.value = references;
        return;
      }
    }
    pendingQuestion.value = route.handoff_question ?? text;
    result.value = route;
    turns.value = [
      ...turns.value,
      {
        role: "agent",
        text:
          comparisonAnswer ||
          ("answer" in response && response.answer) ||
          (displayMode.developerMode ? "" : arrivalText(route)) ||
          route.message,
      } as const,
    ].slice(-MAX_TURNS);
    // One clear destination needs no extra click; Dev keeps the confirmation step visible.
    const answered = teamResult.value !== null && teamResult.value.status !== "handoff";
    const exploration = route.choice?.intent === "interest_exploration";
    // A course with no syllabus this term is answered here; the course page has nothing to read.
    const answeredHere =
      route.choice?.intent === "course_question" && "answer" in response && !!response.answer;
    if (
      !displayMode.developerMode &&
      route.status === "routed" &&
      route.choice &&
      !answeredHere &&
      (!answered || exploration)
    )
      follow(route.choice);
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") {
      turns.value = turns.value.slice(0, -1);
    } else {
      error.value = cause instanceof Error ? cause.message : "無法判斷需求，請稍後再試。";
    }
    question.value = text;
  } finally {
    clearInterval(waitingTimer);
    pendingRequest = undefined;
    const focusWasHere = bar.value?.contains(document.activeElement) ?? false;
    loading.value = false;
    if (focusWasHere || document.activeElement === document.body)
      void nextTick(() => {
        questionController.focus();
      });
  }
}

/** The page opens by itself in user mode, so say what happens there instead of offering to go. */
function arrivalText(route: AgentRouteResponse) {
  if (route.status !== "routed") return "";
  if (route.choice?.intent === "course_question")
    return route.course
      ? `正在查「${route.course.title}」的課綱，找到答案會寫在這裡。`
      : "想問哪一門課？在課程頁選好後，我就依課綱回答。";
  if (route.choice?.intent === "course_compare")
    return (route.courses?.length ?? 0) >= 2
      ? `課程頁會並排「${route.courses!.map((course) => course.title).join("」「")}」的課綱。`
      : "在課程頁選 2–4 門課，就能並排比較。";
  if (route.choice?.intent === "semester_plan") return "已開啟修課計畫，還缺的條件會在頁面上問你。";
  if (route.choice?.intent === "interest_exploration")
    return "正在用課綱找相關課程，結果會列在頁面上。";
  return "";
}

function cancelRequest() {
  pendingRequest?.abort();
}

function follow(choice: AgentRouteChoice) {
  followed.value = true;
  emit("routeAgent", {
    choice,
    question: result.value?.handoff_question ?? pendingQuestion.value,
    course: result.value?.course?.course_id,
    courses: result.value?.courses?.map((course) => course.course_id),
    answered: teamResult.value !== null && teamResult.value.status !== "handoff",
    // An answered exploration is reused on the advisor page instead of being sent again.
    team:
      teamResult.value &&
      teamResult.value.status !== "handoff" &&
      (choice.intent !== "interest_exploration" || teamResult.value.status === "integrated")
        ? teamResult.value
        : undefined,
  });
}

function compareSelectedCourses() {
  if (
    !courseIntent.value ||
    comparisonSelection.value.length < 2 ||
    comparisonSelection.value.length > 4
  )
    return;
  emit("routeAgent", {
    choice: {
      intent: "course_compare",
      destination: "/courses",
      label: "課程比較",
      description: "確認選課後，依公開資料建立比較。",
      specialist_id: "course_research",
      specialist_label: "課程資料專家",
    },
    question: pendingQuestion.value,
    courses: [...comparisonSelection.value],
  });
}

// Pages without their own composer send edits back here.
defineExpose({
  answerTarget(request: string) {
    const index = turns.value.length - 1;
    const turn = turns.value[index];
    const user = turns.value[index - 1];
    return (answer: string) => {
      if (
        turn?.role !== "agent" ||
        user?.role !== "user" ||
        (user.text !== request && result.value?.handoff_question !== request) ||
        // Later turns may follow; only a new chat drops the answer.
        turns.value[index] !== turn
      )
        return;
      turns.value[index] = { role: "agent", text: answer };
    };
  },
  async openWith(text: string) {
    question.value = text;
    await nextTick();
    questionController.focus();
  },
  async focus() {
    await nextTick();
    questionController.focus();
  },
});

function toggleComparison(courseId: string, checked: boolean) {
  comparisonSelection.value = checked
    ? comparisonSelection.value.length < 4
      ? [...comparisonSelection.value, courseId]
      : comparisonSelection.value
    : comparisonSelection.value.filter((id) => id !== courseId);
}
</script>

<template>
  <section
    ref="bar"
    class="shared-agent-anchor"
    :class="{ 'is-primary': primary }"
    aria-label="跨頁 Agent 對話"
  >
    <div class="shared-agent-shell notebook-frame">
      <div class="shared-agent-heading">
        <div>
          <h2>課程顧問</h2>
        </div>
        <div class="shared-agent-actions">
          <UiTooltip v-slot="{ trigger }" text="新對話，保留工作區" type="description">
            <Button
              v-bind="trigger"
              type="button"
              data-variant="icon"
              aria-label="新對話"
              :disabled="
                loading ||
                working ||
                planBusy ||
                !!planProposal ||
                notebook?.busy ||
                !!notebook?.proposal ||
                !!memory?.proposal ||
                planSave?.busy ||
                !!planSave?.proposal
              "
              @click="newChat"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path :d="icons.plus" /></svg></Button
          ></UiTooltip>
          <UiTooltip v-slot="{ trigger }" text="收合對話（Ctrl / ⌘ + ＼）" type="description">
            <Button
              v-bind="trigger"
              class="shared-agent-hide"
              data-variant="icon"
              aria-label="收合對話"
              type="button"
              @click="emit('collapse')"
              ><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronsLeft" /></svg
            ></Button>
          </UiTooltip>
        </div>
      </div>
      <div id="shared-agent-conversation" ref="conversation" class="shared-agent-conversation">
        <div
          v-if="(!page || page === 'courses') && (comparisonTitles.length || comparisonGoal)"
          class="shared-agent-context"
        >
          <strong>正在比較</strong>
          <p v-if="comparisonTitles.length">已選：{{ comparisonTitles.join("、") }}</p>
          <p v-if="comparisonGoal">目標：{{ comparisonGoal }}</p>
        </div>
        <div
          v-if="!hasNextStep && !hasStarted && !turns.length && !result"
          class="shared-agent-starters"
        >
          <p id="shared-agent-starters-label" :class="{ 'sr-only': page !== 'overview' }">
            今天想先聊什麼？
          </p>
          <p v-if="page === 'overview'" class="chat-example">
            最近有什麼讓你想說「我也想做做看」？從一件小作品開始聊。
          </p>
          <ul aria-labelledby="shared-agent-starters-label">
            <li v-for="starter in starters" :key="starter.text">
              <Button
                data-variant="quiet"
                type="button"
                :disabled="loading || working || planBusy"
                @click="ask(starter.text)"
                ><svg aria-hidden="true" viewBox="0 0 24 24"><path :d="starter.icon" /></svg
                >{{ starter.label }}</Button
              >
            </li>
          </ul>
        </div>
        <ol
          v-if="turns.length"
          class="shared-agent-turns"
          aria-label="本輪對話"
          aria-live="polite"
          aria-relevant="additions"
        >
          <li v-for="(turn, index) in turns" :key="index" :class="`is-${turn.role}`">
            <strong>{{ turn.role === "user" ? "你" : "顧問" }}</strong>
            <p>{{ turn.text }}</p>
          </li>
        </ol>
        <div
          v-if="
            teamResult &&
            teamResult.status !== 'handoff' &&
            (displayMode.developerMode || teamResult.status === 'partial' || courseMatches.length)
          "
          class="shared-agent-team"
        >
          <h2 v-if="displayMode.developerMode">協調結果</h2>
          <p
            v-if="displayMode.developerMode || teamResult.status === 'partial'"
            :class="{ 'shared-agent-partial': teamResult.status === 'partial' }"
          >
            {{
              teamResult.status === "partial"
                ? courseMatches.length
                  ? "顧問這次沒有完成回覆，下面只是課綱裡字面相近的課，不一定符合你要的。"
                  : "顧問這次沒有完成回覆，請再問一次。"
                : courseIntent
                  ? teamResult.notice || "已合併顧問與公開課綱證據。"
                  : "這輪先整理方向，未提供課程候選。"
            }}
          </p>
          <ul
            v-if="displayMode.developerMode"
            class="shared-agent-assignments"
            aria-label="專家執行狀態"
          >
            <li v-for="assignment in teamResult.assignments" :key="assignment.agent_id">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path
                  :d="assignment.status === 'completed' ? icons.circleCheck : icons.circleX"
                /></svg
              >{{ assignment.label }} ·
              {{ assignment.status === "completed" ? "已完成" : "未完成" }}
            </li>
          </ul>
          <div v-if="courseMatches.length" class="shared-agent-matches">
            <p v-if="teamResult.status !== 'partial'" role="status">
              找到 {{ courseMatches.length }} 門相關課程
            </p>

            <ul>
              <li v-for="match in courseMatches" :key="match.course_id">
                <template v-if="match.past_terms">
                  <strong>{{ match.title }}</strong>
                  <span>
                    · {{ match.credits }} 學分 · 曾於 {{ match.past_terms.join("、") }} 開課</span
                  >
                  <p>本學期沒有開課，課綱只能參考過去的版本；之後是否開課請以系上公告為準。</p>
                  <a :href="match.url" target="_blank" rel="noopener noreferrer"
                    >查看 {{ match.term }} 的課綱</a
                  >
                </template>
                <template v-else>
                  <label v-if="syllabusMatches.length >= 2" class="shared-agent-match-select">
                    <Checkbox
                      :checked="comparisonSelection.includes(match.course_id)"
                      :disabled="
                        !comparisonSelection.includes(match.course_id) &&
                        comparisonSelection.length >= 4
                      "
                      @checked-change="
                        (checked) => toggleComparison(match.course_id, checked === true)
                      "
                      ><CheckboxIndicator aria-hidden="true">✓</CheckboxIndicator></Checkbox
                    >
                    <strong>{{ match.title }}</strong>
                  </label>
                  <strong v-else>{{ match.title }}</strong>
                  <span> · {{ match.credits }} 學分 · {{ match.term }}</span>
                  <p v-if="match.explanation">{{ match.explanation.reason }}</p>
                  <Button
                    v-if="!displayMode.developerMode"
                    type="button"
                    data-variant="secondary"
                    :disabled="loading || working || planBusy"
                    @click="previewCourse(match)"
                    >試排{{ match.title }}</Button
                  >
                  <a :href="match.url" target="_blank" rel="noopener noreferrer">查看官方課綱</a>
                  <UiDisclosure v-if="match.evidence.length">
                    <template #summary>查看課綱證據 · {{ match.evidence.length }} 段</template>
                    <ul>
                      <li v-for="(item, index) in match.evidence" :key="index">
                        <span>{{ item.locator }}</span> {{ item.text }}
                      </li>
                    </ul>
                  </UiDisclosure>
                </template>
              </li>
            </ul>
            <div v-if="syllabusMatches.length >= 2" class="shared-agent-compare">
              <span>選擇 2–4 門課，再到比較頁確認。</span>
              <Button
                data-variant="secondary"
                type="button"
                :disabled="comparisonSelection.length < 2 || comparisonSelection.length > 4"
                @click="compareSelectedCourses"
              >
                送這些課程到比較
              </Button>
            </div>
          </div>
        </div>
        <p
          v-if="
            teamResult?.status === 'handoff' &&
            !followed &&
            result?.status !== 'replied' &&
            displayMode.developerMode
          "
          class="shared-agent-scope"
          role="status"
        >
          {{
            result?.status === "needs_clarification"
              ? "請先選擇較符合需求的方向，再繼續。"
              : `已選好下一步；請確認後前往對應頁面。${
                  teamResult.trace.model_requests > 0
                    ? `本次共送出 ${teamResult.trace.model_requests} 次 Gemini 請求。`
                    : "本次沒有送出模型請求。"
                }`
          }}
        </p>
        <div
          v-if="scheduleOptions.length"
          class="shared-agent-choices"
          role="group"
          aria-label="選擇要試排的課"
        >
          <Button
            v-for="course in scheduleOptions"
            :key="course.course_id"
            data-variant="secondary"
            type="button"
            :disabled="loading || working || planBusy"
            @click="schedule(course)"
            >試排{{ course.title }}</Button
          >
        </div>
        <div
          v-if="result && result.status !== 'replied' && !followed"
          class="shared-agent-choices"
          role="group"
          aria-label="確認下一步"
        >
          <Button
            v-for="choice in result.status === 'routed' ? [result.choice!] : result.choices"
            :key="choice.intent"
            class="shared-agent-choice"
            data-variant="secondary"
            type="button"
            @click="follow(choice)"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path :d="intentIcons[choice.intent] ?? icons.arrowRight" />
            </svg>
            <strong>{{ choice.label }}</strong>
            <span>{{ choice.description }}</span>
            <span v-if="displayMode.developerMode && choice.specialist_label"
              >負責分支：{{ choice.specialist_label }}</span
            >
          </Button>
        </div>
        <UiDisclosure
          v-if="displayMode.developerMode && result"
          class="shared-agent-trace"
          summary="Dev · 中央分派紀錄"
        >
          <dl>
            <div v-if="result.trace.routing_diagnostic">
              <dt>分流診斷</dt>
              <dd>
                {{ result.trace.routing_diagnostic.category }} ·
                {{
                  result.trace.routing_diagnostic.reason ||
                  result.trace.routing_diagnostic.error_type ||
                  "—"
                }}
                · Provider {{ result.trace.routing_diagnostic.provider_code ?? "—" }}
              </dd>
            </div>
            <div>
              <dt>Run</dt>
              <dd>{{ tracedRunId || "—" }}</dd>
            </div>
            <div>
              <dt>分流來源</dt>
              <dd>{{ result.trace.source || "local_rule_router" }}</dd>
            </div>
            <div>
              <dt>分派狀態</dt>
              <dd>{{ result.trace.assignment_status || "等待使用者確認" }}</dd>
            </div>
            <div>
              <dt>專家</dt>
              <dd>{{ result.trace.assigned_specialists?.join("、") || "—" }}</dd>
            </div>
            <div>
              <dt>模型請求</dt>
              <dd>{{ teamResult?.trace.model_requests ?? result.trace.model_requests }} 次</dd>
            </div>
            <div>
              <dt>已批准興趣</dt>
              <dd>
                {{
                  !teamResult
                    ? "未讀取"
                    : teamResult.trace.approved_interest_count === 0
                      ? "查無已批准興趣"
                      : teamResult.trace.approved_interests_read
                        ? teamResult.trace.approved_interests_sent_to_gemini
                          ? "已讀取並送 Gemini"
                          : "已讀取，未送 Gemini"
                        : "未讀取"
                }}
              </dd>
            </div>
            <div>
              <dt>修課紀錄</dt>
              <dd>{{ teamResult?.trace.student_records_read ? "已讀取" : "未讀取" }}</dd>
            </div>
            <div>
              <dt>已保存計畫</dt>
              <dd>{{ teamResult?.trace.saved_plans_read ? "已讀取" : "未讀取" }}</dd>
            </div>
          </dl>
          <Button
            v-if="hasRun(tracedRunId)"
            data-variant="secondary"
            type="button"
            @click="inspectedRun = tracedRunId"
            ><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.history" /></svg
            >在執行紀錄查看</Button
          >
        </UiDisclosure>
        <AgentPlanEdit @reply="addAgentTurn" />
        <AgentNotebook ref="notebook" :gemini-enabled="geminiEnabled" />
        <!-- Next-step cards are part of the thread, so the panel has one scroll. -->
        <p v-if="working && !planBusy" class="shared-agent-working" role="status">
          <span data-slot="spinner" data-size="sm" aria-hidden="true"
            ><span data-slot="spinner-ring"></span></span
          >處理中…
        </p>
        <slot v-if="!loading && !working && !planBusy" />
      </div>
      <div class="shared-agent-composer">
        <!-- A pending approval stays above the input: scrolled away, it would block new chats unseen. -->
        <AgentMemoryProposal ref="memory" @decided="addAgentTurn" />
        <AgentPlanSave ref="planSave" @reply="addAgentTurn" />
        <div
          v-if="!geminiEnabled && !offlineChosen && !displayMode.developerMode"
          class="advisor-consent"
        >
          <p role="status">
            {{ needsConsent ? "送出前請選擇。" : "" }}Gemini
            會收到這段對話、正在看的課名、課綱、已批准興趣，以及相關課程與系上專業選修的修課狀態。
          </p>
          <Button data-variant="primary" type="button" @click="chooseMode(true)">{{
            needsConsent ? "啟用 Gemini 並送出" : "啟用 Gemini 顧問"
          }}</Button>
          <Button
            data-variant="quiet"
            class="choose-offline"
            type="button"
            @click="chooseMode(false)"
            >只用本機導覽</Button
          >
        </div>
        <form class="shared-agent-form" @submit.prevent="submit">
          <label class="sr-only" for="shared-agent-question">想請 Agent 協助什麼？</label>
          <div class="shared-agent-input-surface">
            <Textarea
              id="shared-agent-question"
              :controller="questionController"
              v-model:value="question"
              name="agent-request"
              autocomplete="off"
              :rows="3"
              auto-resize
              submit-shortcut="enter"
              @submit="submit"
              maxlength="500"
              :placeholder="
                page === 'plan'
                  ? '例如：把計算機圖學移到 116-1'
                  : page === 'courses'
                    ? '想了解哪一門課？'
                    : '問課程、學分，或聊聊最近'
              "
              required
              :disabled="loading || working || planBusy"
            />
            <div class="shared-agent-compose-actions">
              <div class="shared-agent-options">
                <span class="chat-mode">{{
                  geminiEnabled
                    ? "Gemini"
                    : offlineChosen || displayMode.developerMode
                      ? "本機導覽"
                      : "選擇模式"
                }}</span>
                <UiTooltip
                  v-slot="{ trigger }"
                  side="top"
                  :text="
                    geminiEnabled
                      ? '關閉 Gemini'
                      : '開啟 Gemini：這段對話、正在看的課名、公開課綱、已批准興趣、相關課程與系上專業選修的修課狀態會送至 Google'
                  "
                >
                  <Switch
                    v-bind="trigger"
                    id="shared-agent-gemini"
                    v-model:checked="geminiEnabled"
                    class="gemini-switch"
                    aria-label="使用 Gemini"
                    aria-describedby="shared-agent-send-scope"
                    :disabled="loading || working || planBusy"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.sparkle" /></svg>
                  </Switch>
                </UiTooltip>
              </div>
              <UiTooltip v-if="loading" v-slot="{ trigger }" text="取消" side="top" type="label">
                <!-- While the Agent works, the send button becomes cancel; its ring is the spinner. -->
                <Button
                  v-bind="trigger"
                  data-variant="secondary"
                  type="button"
                  class="compose-send shared-agent-cancel"
                  @click="cancelRequest"
                >
                  <span class="cancel-ring" aria-hidden="true"></span>
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.stop" /></svg>
                  <span class="sr-only">取消</span>
                </Button>
              </UiTooltip>
              <UiTooltip
                v-else
                v-slot="{ trigger }"
                text="送出需求"
                keycap="Enter"
                side="top"
                type="label"
              >
                <Button
                  v-bind="trigger"
                  data-variant="primary"
                  type="submit"
                  class="compose-send"
                  aria-label="送出需求"
                  :disabled="loading || working || planBusy"
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.arrowUp" /></svg>
                </Button>
              </UiTooltip>
            </div>
          </div>
          <p class="sr-only">Enter 送出 · Shift + Enter 換行</p>
          <p id="shared-agent-send-scope" class="sr-only">
            {{
              geminiEnabled
                ? "這段對話、正在看的課名、公開課綱、已批准興趣、相關課程與系上專業選修的修課狀態可能送至 Gemini；計畫裡的課程不送出，請我保存時只送計畫名稱與學期數、課程數。"
                : "開啟 Gemini 可討論目標與試排課程。關閉時只提供本機導覽。"
            }}
          </p>
        </form>
        <p v-if="loading" role="status" class="sr-only">
          處理中 · <span aria-hidden="true">已等待 {{ elapsedSeconds }} 秒</span>
        </p>
        <p
          v-if="error"
          class="shared-agent-error"
          role="alert"
          data-slot="alert"
          data-variant="destructive"
        >
          {{ error }}
        </p>
      </div>
    </div>
  </section>
</template>

<style>
.advisor-consent {
  padding: 0.4rem 0.65rem 0.8rem;
  font-size: 0.9rem;
  line-height: 1.5;
}
.advisor-consent p {
  margin: 0 0 0.55rem;
}
.advisor-consent button {
  margin-inline-end: 0.3rem;
}

.shared-agent-anchor {
  height: 100%;
  min-height: 0;
  min-width: 0;
}
.shared-agent-anchor:not(.is-primary) {
  margin: 0;
}
.shared-agent-anchor:not(.is-primary) .shared-agent-shell {
  position: static;
  width: 100%;
}
.shared-agent-anchor.is-hidden {
  position: static;
  pointer-events: none;
}
.shared-agent-anchor.is-primary {
  position: static;
}
.shared-agent-anchor.is-primary.is-hidden {
  height: 0;
  margin-top: 0;
}
.shared-agent-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  max-width: 960px;
  margin-inline: auto;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-float);
  transition: border-color 150ms var(--ease-out);
}
.is-primary .shared-agent-shell:focus-within {
  border-color: var(--accent);
}
.is-primary .shared-agent-shell {
  max-width: 1180px;
  max-height: 100%;
  box-shadow: var(--shadow-card);
}
.shared-agent-heading,
.shared-agent-actions,
.shared-agent-form > div {
  display: flex;
  align-items: center;
  gap: 12px;
}
.shared-agent-heading {
  min-height: 62px;
  justify-content: space-between;
  padding: 8px 24px;
}
.shared-agent-heading > div:first-child {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 12px;
}
.shared-agent-heading h2 {
  font-size: var(--text-lg);
  letter-spacing: 0;
}
.shared-agent-heading span,
.shared-agent-scope {
  color: var(--muted);
  font-size: var(--text-xs);
}
.shared-agent-actions {
  flex-shrink: 0;
}
.shared-agent-conversation {
  padding: 0 20px 16px;
  border-top: 1px solid var(--rule);
  min-height: 0;
  flex: 1 1 auto;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.shared-agent-heading,
.shared-agent-composer {
  flex-shrink: 0;
}
.shared-agent-composer {
  padding: 12px 20px 20px;
  border-top: 1px solid var(--rule);
  background: var(--surface);
  border-radius: 0 0 var(--radius-md) var(--radius-md);
}
.is-primary .shared-agent-composer {
  padding: 12px 24px 16px;
  border-radius: 0 0 var(--radius-md) var(--radius-md);
}
.is-primary .shared-agent-conversation {
  border-top: 0;
}
.shared-agent-starters p {
  margin: 4px 0 10px;
  color: var(--muted);
  font-size: var(--text-sm);
}
.shared-agent-starters ul {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.shared-agent-context {
  padding: 12px 0;
  color: var(--muted);
  font-size: var(--text-sm);
  border-bottom: 1px solid var(--rule);
}
.shared-agent-context p {
  margin: 4px 0;
}
/* Cancel sits where send was. A thin accent arc turns around its edge while the Agent works. */
.shared-agent-compose-actions .shared-agent-cancel {
  position: relative;
  display: inline-grid;
  place-items: center;
}
.shared-agent-cancel svg {
  width: 18px;
  height: 18px;
  fill: currentColor;
  stroke-linejoin: round;
}
.cancel-ring {
  position: absolute;
  inset: -3px;
  border: 2px solid transparent;
  border-top-color: var(--accent);
  border-right-color: var(--accent);
  border-radius: 50%;
  animation: cancel-ring-spin 800ms linear infinite;
  pointer-events: none;
}
@keyframes cancel-ring-spin {
  to {
    rotate: 1turn;
  }
}
@media (prefers-reduced-motion: reduce) {
  .cancel-ring {
    animation-duration: 2.4s;
  }
}
.shared-agent-shell {
  overflow-wrap: anywhere;
}
@media (hover: hover) and (pointer: fine) {
  .shared-agent-shell :is(button, a, .ui-disclosure-trigger):hover {
    filter: brightness(0.94);
  }
}
.shared-agent-heading > div:first-child {
  min-width: 0;
}
.shared-agent-scope {
  margin: 12px 0;
}
.shared-agent-options {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  margin-top: 12px;
}
.shared-agent-options .gemini-switch {
  flex: none;
}
.shared-agent-match-select [role="checkbox"] {
  width: 18px;
  height: 18px;
  display: inline-grid;
  place-items: center;
  border: 1px solid var(--accent);
  border-radius: 4px;
  background: var(--surface);
  color: var(--surface);
  padding: 0;
  flex: none;
}
.shared-agent-match-select [role="checkbox"][data-checked] {
  background: var(--accent);
}
.shared-agent-turns {
  list-style: none;
  padding: 0;
  margin: 12px 0;
}
.shared-agent-turns li {
  padding: 12px 0;
}
.shared-agent-turns li + li {
  border-top: 1px solid var(--rule);
}
.shared-agent-turns li strong {
  font-size: var(--text-xs);
  color: var(--accent);
}
.shared-agent-turns li p {
  overflow-wrap: anywhere;
  white-space: pre-line;
}
.shared-agent-team {
  margin: 12px 0;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}
.shared-agent-team h2,
.shared-agent-matches h3 {
  font-size: var(--text-md);
}
.shared-agent-partial {
  color: var(--warning);
}
.shared-agent-assignments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  padding: 0;
  margin: 8px 0;
  list-style: none;
}
.shared-agent-assignments li {
  display: flex;
  align-items: center;
  gap: 6px;
}
.shared-agent-assignments svg {
  width: 16px;
  height: 16px;
}
.shared-agent-matches > ul {
  list-style: none;
  padding: 0;
  margin: 8px 0;
}
.shared-agent-matches > ul > li {
  padding: 10px 0;
  border-top: 1px solid var(--rule);
}
.shared-agent-matches a {
  display: inline-block;
  margin-top: 4px;
}
.shared-agent-working {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 12px 0;
  color: var(--ink-muted);
}
.shared-agent-matches li > button {
  margin: 8px 12px 0 0;
}
.shared-agent-matches .ui-disclosure {
  margin-top: 6px;
}
.shared-agent-matches .ui-disclosure ul {
  padding-left: 20px;
}
.shared-agent-matches .ui-disclosure li {
  margin: 6px 0;
  overflow-wrap: anywhere;
}
.shared-agent-match-select {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.shared-agent-compare {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  margin-top: 10px;
}
.shared-agent-compare button {
  border: 1px solid var(--action);
  border-radius: var(--radius-sm);
  background: var(--action);
  color: var(--action-ink);
  padding: var(--control-padding-block) var(--control-padding-inline);
}
.shared-agent-compare button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.shared-agent-choices {
  display: grid;
  gap: 8px;
  margin: 12px 0;
}
/* Equal rows in the thread; the look comes from the secondary variant. */
.shared-agent-choice:not(#v) {
  display: grid;
  grid-template-columns: 20px minmax(0, 1fr);
  justify-items: start;
  /* Two lines (label + description): the shared 40px button height would clip them. */
  height: auto;
  gap: 4px 10px;
  padding: 8px 12px;
  text-align: left;
}
.shared-agent-choice svg {
  color: var(--accent);
}
.shared-agent-choice span {
  grid-column: 2;
}
.shared-agent-choice span {
  font-size: var(--text-xs);
  color: var(--muted);
}
.shared-agent-form label {
  display: block;
  margin: 12px 0 6px;
  font-weight: 700;
}
@media (prefers-reduced-motion: reduce) {
  .shared-agent-shell {
    transition: none;
  }
}
.shared-agent-error {
  color: var(--query-error);
  margin-top: 8px;
}
.shared-agent-trace {
  margin: 12px 0;
  color: var(--muted);
  font-size: var(--text-xs);
}
.shared-agent-trace .ui-disclosure-trigger {
  cursor: pointer;
  font-weight: 700;
}
.shared-agent-trace dl {
  display: grid;
  gap: 4px;
  margin: 8px 0 12px;
}
.shared-agent-trace dl > div {
  display: grid;
  grid-template-columns: 5.5rem minmax(0, 1fr);
  gap: 8px;
}
.shared-agent-trace dd {
  margin: 0;
  color: var(--ink);
  overflow-wrap: anywhere;
}
@media (max-width: 680px) {
  .shared-agent-heading {
    align-items: center;
    flex-wrap: wrap;
    padding-inline: 12px;
  }
  .shared-agent-heading > div:first-child span {
    display: none;
  }
  .shared-agent-actions {
    gap: 4px;
  }

  .shared-agent-form > div {
    flex-wrap: wrap;
  }

  .shared-agent-composer,
  .is-primary .shared-agent-composer {
    padding-inline: 12px;
  }
  .shared-agent-conversation {
    padding-inline: 12px;
  }
}

.shared-agent-form .shared-agent-input-surface {
  display: block;
  padding: 8px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--surface);
}
.shared-agent-input-surface:focus-within {
  outline: 2px solid var(--accent);
  /* Inside the edge: the phone drawer clips anything drawn outside the box. */
  outline-offset: -1px;
}
.shared-agent-anchor #shared-agent-question {
  display: block;
  width: 100%;
  min-height: clamp(96px, 14vh, 144px);
  max-height: 28vh;
  resize: none;
  border: 0;
  box-shadow: none;
  outline: none;
  padding: 8px;
  font-size: 1.0625rem;
  line-height: 1.6;
  background: transparent;
}
.shared-agent-compose-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.shared-agent-compose-actions .shared-agent-options {
  margin: 0;
}
.shared-agent-compose-actions .gemini-switch {
  padding: 8px;
  font-size: var(--text-xs);
}
.shared-agent-compose-actions .gemini-switch,
.shared-agent-compose-actions .compose-send[type="submit"] {
  display: inline-grid;
  place-items: center;
  width: 42px;
  height: 42px;
  min-width: 42px;
  padding: 0;
  border-radius: var(--radius-md);
}
@media (hover: hover) and (pointer: fine) {
  .shared-agent-compose-actions .gemini-switch:hover {
    background: var(--accent-soft);
  }
}
.shared-agent-compose-actions .gemini-switch[aria-checked="true"] {
  color: var(--accent);
  background: var(--accent-soft);
  border-color: var(--accent);
}
.gemini-switch[aria-checked="true"] path {
  fill: currentColor;
}
.shared-agent-compose-actions svg,
.shared-agent-hide svg {
  width: 22px;
  height: 22px;
}
.shared-agent-form .shared-agent-input-surface {
  border-radius: var(--radius-lg);
  padding: 12px;
}

.shared-agent-starters ul {
  display: grid;
  gap: 4px;
}
.shared-agent-starters li {
  width: 100%;
}
.shared-agent-starters [data-variant="quiet"]::after {
  content: "↗";
  margin-inline-start: auto;
  color: var(--muted);
}
.shared-agent-starters [data-variant="quiet"] {
  display: flex;
  width: 100%;
  justify-content: flex-start;
  text-align: start;
  padding: 12px;
  border-color: transparent;
  background: transparent;
  border-radius: var(--radius-sm);
}
@media (hover: hover) and (pointer: fine) {
  .shared-agent-starters [data-variant="quiet"]:hover {
    background: var(--surface-subtle);
  }
}
/* Starters are a list of prompts, not links: ink text, so the accent stays on the send action. */
.shared-agent-starters [data-variant="quiet"]:not(#v) {
  color: var(--ink);
  font-weight: 400;
}
@media (hover: hover) and (pointer: fine) {
  .shared-agent-starters [data-variant="quiet"]:not(#v):not(:disabled):hover {
    text-decoration: none;
  }
}
.shared-agent-heading > div:first-child {
  display: grid;
  gap: 4px;
}
.shared-agent-heading h2 {
  margin: 0;
}

/* Flat side panel, after Heptabase: the chat sits on the column itself, a quiet title row with
   icon actions, prompt chips just above the input, and only the composer framed. */
.workspace-chat .shared-agent-shell {
  max-width: none;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.workspace-chat .shared-agent-heading {
  min-height: 44px;
  padding: 0 4px 0 8px;
}
.workspace-chat .shared-agent-heading h2 {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--muted);
}
.workspace-chat .shared-agent-conversation {
  display: flex;
  flex-direction: column;
  padding: 0 8px 8px;
  border-top: 0;
}
/* Once there is a thread it scrolls under the title row; a hairline marks where it is cut. */
.workspace-chat .shared-agent-conversation:has(.shared-agent-turns) {
  border-top: 1px solid var(--rule);
}
/* Starters sit under the heading, where a conversation would begin, instead of floating mid-column. */
.workspace-chat .shared-agent-starters {
  margin-block: 0 auto;
  padding: 20px 8px 16px;
}
.workspace-chat .shared-agent-starters ul {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.workspace-chat .shared-agent-starters li {
  width: auto;
}
.workspace-chat .shared-agent-starters [data-variant="quiet"]:not(#v) {
  width: 100%;
  justify-content: flex-start;
  min-height: 44px;
  padding: 8px;
  border-color: transparent;
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
}
@media (hover: hover) and (pointer: fine) {
  .workspace-chat .shared-agent-starters [data-variant="quiet"]:not(#v):not(:disabled):hover {
    border-color: transparent;
    background: var(--surface);
  }
}
.workspace-chat .shared-agent-starters [data-variant="quiet"]::after {
  content: none;
}
.workspace-chat .shared-agent-composer,
.workspace-chat .is-primary .shared-agent-composer {
  padding: 4px 0 0;
  border-top: 0;
  background: transparent;
}
.workspace-chat .shared-agent-form .shared-agent-input-surface {
  padding: 8px 8px 8px 12px;
  border-radius: var(--radius-md);
  corner-shape: superellipse(1.5);
}
/* The two composer actions are round, so they read as tools inside the input, not as buttons. */
.workspace-chat .compose-send:not(#v) {
  width: 40px;
  min-width: 40px;
  height: 40px;
  min-height: 40px;
  padding: 0;
  border-radius: 50%;
}
.workspace-chat .shared-agent-anchor #shared-agent-question {
  min-height: 64px;
}
/* Composer actions are flat icons; Gemini shows its state with a soft fill only when on. */
.workspace-chat .shared-agent-compose-actions .gemini-switch {
  width: 40px;
  min-width: 40px;
  height: 40px;
  min-height: 40px;
}
.workspace-chat .shared-agent-compose-actions .gemini-switch {
  border-radius: 50%;
  border-color: transparent;
  background: transparent;
  box-shadow: none;
  color: var(--muted);
}
.workspace-chat .shared-agent-compose-actions .gemini-switch[aria-checked="true"] {
  border-color: transparent;
  background: var(--accent-soft);
  color: var(--accent);
}
.workspace-chat .shared-agent-compose-actions svg {
  width: 18px;
  height: 18px;
}
.workspace-chat .shared-agent-starters #shared-agent-starters-label:not(.sr-only) {
  font-size: 1.3rem;
  color: var(--ink);
  font-weight: 700;
  margin-bottom: 6px;
}
.workspace-chat .shared-agent-starters .chat-example {
  font-size: var(--text-sm);
  line-height: 1.6;
  margin: 0 0 14px;
}
.chat-mode {
  font-size: var(--text-sm);
  color: var(--muted);
}
.workspace-chat .shared-agent-starters svg {
  width: 16px;
}
.workspace-chat .shared-agent-starters #shared-agent-starters-label:not(.sr-only) {
  font-size: 1.45rem;
  text-decoration: underline wavy var(--pencil-soft) 1px;
  text-underline-offset: 6px;
  margin-bottom: 16px;
}
.workspace-chat .shared-agent-turns p {
  font-size: 1rem;
  line-height: 1.7;
}
</style>
