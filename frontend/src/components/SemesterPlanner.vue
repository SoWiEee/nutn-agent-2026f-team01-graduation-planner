<script setup lang="ts">
import { download } from "../download";
import { icons } from "../icons";
import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
  createConfirm,
} from "@ui-sdk/vue/alert-dialog";
import { Button } from "@ui-sdk/vue/button";
import { Field, FieldLabel } from "@ui-sdk/vue/field";
import { Input } from "@ui-sdk/vue/input";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@ui-sdk/vue/menu";
import { NumberInput, NumberInputControl, NumberInputGroup } from "@ui-sdk/vue/number-input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@ui-sdk/vue/select";
import { Textarea } from "@ui-sdk/vue/textarea";
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { routeLocationKey, routerKey } from "vue-router";
import {
  buildSemesterPlan,
  createSemesterPlan,
  deleteSemesterPlan,
  getSemesterPlan,
  getSources,
  listSemesterPlans,
  updateSemesterPlan,
  getSemesterPlanDiff,
  getStudyTask,
} from "../api";
import {
  clearPlanSelection,
  explorationGoal,
  loadStudyTaskSelection,
  selectedPlanCourses,
  removePlanCourse,
  studentDataRevision,
} from "../stores/planSelection";
import { usePreferencesStore } from "../stores/preferences";
import { planSaveTarget } from "../stores/planSave";
import { useDisplayModeStore } from "../stores/displayMode";
import { countCandidatesWithoutRecords } from "./semesterPlanStatus";
import PlanComparison from "./PlanComparison.vue";
import { categoryLabel, planFileName, planMarkdown, planPrintHtml } from "./planExport";
import {
  planBusy,
  planProposal,
  registerPlanEditor,
  type PlanIntent,
  type PlanProposal,
} from "../stores/planCollaboration";
import type {
  Course,
  SavedSemesterPlan,
  SavedSemesterPlanSummary,
  SemesterPlanResponse,
  SemesterPlanDiff,
} from "../types";
import { formatDate } from "../formatDate";
import UiDisclosure from "./UiDisclosure.vue";
import UiMeter from "./UiMeter.vue";
import UiTooltip from "./UiTooltip.vue";

// recordCount: imported record count, 0 when nothing is imported, null while unknown.
const props = defineProps<{
  previewRequest?: number;
  courses: Course[];
  recordCount?: number | null;
}>();
const needsRecords = computed(() => props.recordCount === 0);
const route = inject(routeLocationKey, null);
const router = inject(routerKey, null);
const requestedPlanId = computed(() =>
  typeof route?.query.plan_id === "string" ? route.query.plan_id : null,
);
const requestedTaskId = computed(() =>
  typeof route?.query.task_id === "string" ? route.query.task_id : null,
);
const taskPriority = ref<"required_first" | "selected_first">("required_first");
const activeTaskTitle = ref("");
const preferencesStore = usePreferencesStore();
const displayMode = useDisplayModeStore();
const comparison = ref<SemesterPlanDiff | null>(null);
const extraIds = ref<string[]>([]);
const completedIds = ref<string[]>([]);
const selectedOptionPresent = ref(true);
const historyTerms = ref<string[]>([]);
const latestHistoryTerm = computed(() =>
  [...(plan.value?.history_terms ?? historyTerms.value)].sort().at(-1),
);
const inferredStartTerm = computed(() => {
  const term = latestHistoryTerm.value;
  if (!term) return "";
  const [year, semester] = term.split("-").map(Number);
  return semester === 1 ? `${year}-2` : `${year + 1}-1`;
});
const editingSetup = ref(false);
const reviewingSaved = ref(false);
const stage = computed(() =>
  editingSetup.value || !plan.value
    ? "setup"
    : saved.value && !dirty.value && !reviewingSaved.value
      ? "saved"
      : "review",
);
const queuedCourses = computed(() =>
  props.courses.filter((course) => selectedPlanCourses.value.includes(course.course_id)),
);
const startTerm = ref("");
const maxCredits = ref<number | null>(15);
const termCount = ref<number | null>(6);
const loading = ref(false);
const error = ref("");
/** A browser network failure has no useful wording of its own; other errors already say what to do. */
const errorText = computed(() =>
  /fetch|network|^請求失敗$/i.test(error.value)
    ? "連不上本機服務，請確認它正在執行後重試。"
    : error.value,
);
const plan = ref<SemesterPlanResponse | null>(null);
const saved = ref<SavedSemesterPlan | null>(null);
const savedPlans = ref<SavedSemesterPlanSummary[]>([]);
const libraryLoading = ref(true);
const libraryError = ref("");
const planTitle = ref("");
const planGoal = ref("");
const assignments = ref<Record<string, string | null>>({});
const newPlanId = ref("");
const notice = ref("");
const deletePending = ref(false);
const dirty = ref(false);
/** A course was placed by hand (or from the chat), so a rebuild keeps the placements. */
const moved = ref(false);
const confirmDiscard = createConfirm<{ action: string }>();
const DiscardDialogContent = AlertDialogContent<{ action: string }>;
const discardPromptOpen = ref(false);

async function allowDiscard(action: string) {
  if (discardPromptOpen.value) return false;
  discardPromptOpen.value = true;
  try {
    return await confirmDiscard({ action });
  } finally {
    discardPromptOpen.value = false;
  }
}
function warnUnsaved(event: BeforeUnloadEvent) {
  event.preventDefault();
  event.returnValue = "";
}
watch(dirty, (unsaved) => {
  if (unsaved) window.addEventListener("beforeunload", warnUnsaved);
  else window.removeEventListener("beforeunload", warnUnsaved);
});
onUnmounted(() => window.removeEventListener("beforeunload", warnUnsaved));
const assignmentDetails = ref<InstanceType<typeof UiDisclosure> | null>(null);
const plannerOptions = ref<HTMLFormElement | null>(null);
const planEditorHeading = ref<HTMLElement | null>(null);

const candidates = computed(() =>
  plan.value
    ? [...plan.value.terms.flatMap((term) => term.courses), ...plan.value.unscheduled]
    : [],
);
const noMatchingRecordCount = computed(() => countCandidatesWithoutRecords(candidates.value));
const noImportedRecords = computed(
  () => plan.value?.warnings.some((warning) => warning.includes("目前沒有已匯入修課紀錄")) ?? false,
);
const istuRecordsUnconfirmed = computed(
  () => plan.value?.warnings.some((warning) => warning.includes("iSTU 課程清單")) ?? false,
);
const unknownConditions = computed(
  () =>
    plan.value?.verification?.checks
      .filter((check) => check.status === "unknown")
      .map(
        (check) =>
          (
            {
              prerequisite: "先修關係",
              timetable: "未來課表與時段",
              future_offering: "未來開課",
            } as Record<string, string>
          )[check.name] ?? check.message,
      ) ?? [],
);
const arrangedTerms = computed(
  () =>
    plan.value?.terms.map((term) => {
      const courses = candidates.value.filter(
        (course) => assignments.value[course.course_key] === term.term,
      );
      return {
        ...term,
        courses,
        total_credits: courses.reduce((total, course) => total + course.credits, 0),
      };
    }) ?? [],
);
const draggedKey = ref("");
const hoverTerm = ref("");
const canDrag = computed(
  () => !loading.value && !saved.value?.stale && !planBusy.value && !planProposal.value,
);
const dragHint = ref("");
const dragged = computed(() => candidates.value.find((c) => c.course_key === draggedKey.value));
function blockedReason(term: string) {
  const course = dragged.value;
  if (!course || !plan.value || !canDrag.value) return "目前無法移動";
  if (assignments.value[course.course_key] === term) return "原學期";
  if (!course.eligible_semesters.includes(term.split("-")[1]!)) return "缺少開課依據";
  const target = arrangedTerms.value.find((item) => item.term === term);
  if (!target || target.total_credits + course.credits > plan.value.max_credits)
    return "超出學分上限";
  return "";
}
function beginMove(event: DragEvent, key: string) {
  if (!event.dataTransfer || !canDrag.value) {
    event.preventDefault();
    return;
  }
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", key);
  draggedKey.value = key;
  dragHint.value = "";
}
function finishMove() {
  draggedKey.value = "";
  hoverTerm.value = "";
}
watch([plan, canDrag], () => {
  finishMove();
  dragHint.value = "";
});
function dropCourse(term: string) {
  const course = dragged.value;
  if (!course) return;
  const reason = blockedReason(term);
  if (reason) {
    dragHint.value = term + " · " + reason;
    finishMove();
    return;
  }
  assignments.value[course.course_key] = term;
  dirty.value = true;
  moved.value = true;
  dragHint.value = course.title + " 已移至 " + term + "，尚未保存。";
  finishMove();
}
const board = ref<HTMLElement | null>(null);
function creditDelta(term: string) {
  const edit = planProposal.value;
  if (!edit) return 0;
  if (edit.from === term) return -edit.courseCredits;
  return edit.to === term ? edit.courseCredits : 0;
}
watch(planProposal, async (edit) => {
  if (!edit) return;
  await nextTick();
  const target =
    board.value?.querySelector(".term-incoming") ?? board.value?.querySelector(".term-outgoing");
  target?.scrollIntoView?.({ block: "center" });
});
const unarrangedCourses = computed(() =>
  candidates.value
    .filter((course) => !assignments.value[course.course_key])
    .map((course) => ({
      ...course,
      reason:
        course.eligible_semesters.length === 0
          ? "尚無可核對的歷年開課學期。"
          : (plan.value?.unscheduled.find((item) => item.course_key === course.course_key)
              ?.reason ?? "你選擇暫不安排；可重新指定有歷年開課依據的學期。"),
    })),
);
const selectedCourseOutcomes = computed(() =>
  (plan.value?.selected_course_ids ?? []).map((id) => {
    const selected = props.courses.find((course) => course.course_id === id);
    const candidate = candidates.value.find(
      (course) =>
        course.course_key === `public:${id}` ||
        (selected && course.title === selected.title && course.credits === selected.credits),
    );
    const term = candidate ? assignments.value[candidate.course_key] : null;
    const reason =
      plan.value?.excluded_reasons?.[id] ??
      (candidate
        ? (unarrangedCourses.value.find((course) => course.course_key === candidate.course_key)
            ?.reason ?? "尚未排入學期；請核對安排。")
        : plan.value?.pending_confirmation.some((item) => item.title === selected?.title)
          ? "修課紀錄狀態待確認，暫不重複排入；請先核對紀錄。"
          : "目前未列為可安排候選；請核對已修狀態與課程來源。");
    return {
      id,
      title: selected?.title ?? candidate?.title ?? id,
      term: term || null,
      later:
        term && term !== plan.value?.start_term && plan.value
          ? !candidate?.eligible_semesters.includes(plan.value.start_term.split("-")[1]!)
            ? `${plan.value.start_term} 缺少這門課的歷年開課依據，暫列 ${term}。請再核對正式課表。`
            : `目前安排在 ${term}，可檢查學分上限或調整學期。`
          : "",
      reason,
      canAdjust: !!candidate && !term && candidate.eligible_semesters.length > 0,
    };
  }),
);
const selectedNeedsSettings = computed(() =>
  selectedCourseOutcomes.value.some((outcome) => outcome.canAdjust),
);
const editError = computed(() => {
  if (!plan.value) return "";
  if (arrangedTerms.value.some((term) => term.total_credits > plan.value!.max_credits))
    return "有學期超過學分上限，請調整後再保存。";
  if (
    candidates.value.some(
      (course) =>
        assignments.value[course.course_key] &&
        !course.eligible_semesters.includes(assignments.value[course.course_key]!.split("-")[1]!),
    )
  )
    return "有課程放在沒有開課的上或下學期，請調整後再保存。";
  return "";
});

// The planner never does this itself, but a manual move or an older saved plan can.
const orderNotice = computed(() => {
  const termByTitle = new Map(
    candidates.value.map((course) => [course.title, assignments.value[course.course_key]]),
  );
  const early = candidates.value.filter((course) => {
    const term = assignments.value[course.course_key];
    const first = course.title.replace("(二)", "(一)");
    if (!term || first === course.title || !termByTitle.has(first)) return false;
    const firstTerm = termByTitle.get(first);
    return !firstTerm || term <= firstTerm;
  });
  return early.length
    ? `${early.map((course) => course.title).join("、")} 排在 (一) 之前或同一學期，請移到 (一) 之後，或先向系辦確認。`
    : "";
});

function proposeAgentEdit(intent: PlanIntent): PlanProposal {
  const original = saved.value;
  const snapshot = plan.value;
  if (!snapshot || editingSetup.value || loading.value)
    throw new Error("請先試排或開啟一份計畫，再告訴我要調整哪門課。");
  if (original?.stale) throw new Error("這份計畫的資料已更新，請先比較資料變動，再調整課程。");
  // An unsaved preview, or edits still pending on a saved plan, only change on screen.
  const saves = !!original && !dirty.value;
  const matches = candidates.value.filter(
    (course) => course.title === intent.course || course.title.includes(intent.course),
  );
  const exact = matches.filter((course) => course.title === intent.course);
  if (exact.length === 1) matches.splice(0, matches.length, ...exact);
  if (!matches.length)
    throw new Error(`這份計畫裡沒有「${intent.course}」，可能已經修過、正在修，或還沒加進來。`);
  if (matches.length !== 1)
    throw new Error(
      `有好幾門課都像「${intent.course}」：${matches.map((course) => course.title).join("、")}。你要調整哪一門？`,
    );
  const course = matches[0]!;
  const before = { ...assignments.value };
  const from = before[course.course_key] ?? null;
  let target: string | null = intent.action === "unschedule" ? null : intent.target;
  if (target === "下學期") {
    const index = snapshot.terms.findIndex((term) => term.term === from);
    target = index >= 0 ? (snapshot.terms[index + 1]?.term ?? "") : "";
  }
  if (target !== null && !snapshot.terms.some((term) => term.term === target))
    throw new Error("目標學期不在目前計畫內，請指定計畫中的學期。");
  if (target === from) throw new Error("這門課已在該位置，沒有需要保存的調整。");
  if (target && !course.eligible_semesters.includes(target.split("-")[1]!))
    throw new Error("該學期缺少這門課的歷年開課依據，請改選其他學期。");
  const after = { ...before, [course.course_key]: target };
  const credits = snapshot.terms
    .map((term) => {
      const total = (values: Record<string, string | null>) =>
        candidates.value.reduce(
          (sum, item) => sum + (values[item.course_key] === term.term ? item.credits : 0),
          0,
        );
      const oldTotal = total(before);
      const newTotal = total(after);
      if (newTotal > snapshot.max_credits)
        throw new Error(`${term.term} 將超過 ${snapshot.max_credits} 學分，請先調整其他課程。`);
      return oldTotal !== newTotal ? `${term.term} 從 ${oldTotal} 改為 ${newTotal} 學分` : "";
    })
    .filter(Boolean);
  return {
    courseKey: course.course_key,
    courseCredits: course.credits,
    title: course.title,
    from: from ?? "暫不安排",
    to: target ?? "暫不安排",
    credits,
    saves,
    async approve() {
      if (!saves || !original) {
        if (
          plan.value !== snapshot ||
          loading.value ||
          JSON.stringify(assignments.value) !== JSON.stringify(before)
        )
          throw new Error("計畫已改變，請重新提出調整並確認。");
        assignments.value = after;
        dirty.value = true;
        moved.value = true;
        return;
      }
      if (
        saved.value?.id !== original.id ||
        saved.value.revision !== original.revision ||
        dirty.value ||
        loading.value ||
        saved.value.stale ||
        JSON.stringify(assignments.value) !== JSON.stringify(before)
      )
        throw new Error("計畫已改變，請重新提出調整並確認。");
      loading.value = true;
      try {
        const updated = await updateSemesterPlan(original.id, {
          expected_revision: original.revision,
          basis_version: original.basis_version,
          title: original.title,
          learning_goal: original.learning_goal ?? "",
          assignments: after,
        });
        openSaved(updated);
        void refreshSaved().catch(() => {
          libraryError.value = "清單更新失敗，調整已保存。";
        });
      } finally {
        loading.value = false;
      }
    },
  };
}
onMounted(() => registerPlanEditor(proposeAgentEdit));
// The chat can propose saving the plan on screen; the write is this planner's own save.
planSaveTarget.value = {
  summary: () =>
    plan.value && stage.value !== "setup" && !editError.value && !saved.value?.stale
      ? {
          title: planTitle.value.trim() || "我的修課計畫",
          term_count: plan.value.term_count,
          course_count: Object.values(assignments.value).filter(Boolean).length,
          update: !!saved.value,
        }
      : null,
  async save(title) {
    planTitle.value = title;
    await savePlan();
    return !error.value && !!saved.value && !dirty.value;
  },
  view: () =>
    plan.value && !editingSetup.value
      ? {
          saved: !!saved.value && !dirty.value,
          maxCredits: plan.value.max_credits,
          terms: arrangedTerms.value.map((term) => ({
            term: term.term,
            credits: term.total_credits,
          })),
          courses: candidates.value.map((course) => ({
            title: course.title,
            credits: course.credits,
            term: assignments.value[course.course_key] ?? null,
            semesters: course.eligible_semesters,
            officialTerm: course.curriculum_term,
            reason: unarrangedCourses.value.find((item) => item.course_key === course.course_key)
              ?.reason,
          })),
        }
      : null,
  async setMaxCredits(credits) {
    if (!plan.value || loading.value) return false;
    const before = maxCredits.value;
    maxCredits.value = credits;
    editingSetup.value = true;
    await createPlan(true);
    if (error.value) {
      maxCredits.value = before;
      editingSetup.value = false;
      return false;
    }
    return true;
  },
  download() {
    if (!saved.value || dirty.value) return false;
    downloadPlan();
    return true;
  },
};
onUnmounted(() => (planSaveTarget.value = null));
watch(
  () => [saved.value?.id, saved.value?.revision, newPlanId.value],
  () => registerPlanEditor(proposeAgentEdit),
);
onUnmounted(() => registerPlanEditor(null));

let libraryRequestId = 0;
onUnmounted(() => libraryRequestId++);

async function refreshSaved() {
  const requestId = ++libraryRequestId;
  libraryLoading.value = true;
  libraryError.value = "";
  try {
    const result = await listSemesterPlans();
    if (requestId === libraryRequestId)
      savedPlans.value = [...result.plans].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  } catch (cause) {
    if (requestId !== libraryRequestId) return;
    libraryError.value = cause instanceof Error ? cause.message : "無法讀取已保存計畫。";
    throw cause;
  } finally {
    if (requestId === libraryRequestId) libraryLoading.value = false;
  }
}

async function retryLibrary() {
  try {
    await refreshSaved();
  } catch {
    /* The comparison displays libraryError. */
  }
}

function syncPlanUrl(id: string | null) {
  if (!router || !route || route.path !== "/plan") return;
  if (route.query.plan_id === (id ?? undefined) && !("task_id" in route.query)) return;
  void router.replace({
    path: route.path,
    query: { ...route.query, plan_id: id ?? undefined, task_id: undefined },
    hash: route.hash,
  });
}

function openSaved(value: SavedSemesterPlan) {
  editingSetup.value = false;
  reviewingSaved.value = false;
  if (activeTaskTitle.value) {
    clearPlanSelection();
    activeTaskTitle.value = "";
  }
  comparison.value = null;
  extraIds.value = [...(value.options.selected_course_ids ?? [])];
  completedIds.value = [...value.options.completed_course_ids];
  selectedOptionPresent.value = value.options.selected_course_ids !== undefined;
  maxCredits.value = value.options.max_credits;
  termCount.value = value.options.term_count;
  startTerm.value = value.options.start_term;
  taskPriority.value = value.options.priority_policy ?? "required_first";
  saved.value = value;
  plan.value = value.snapshot;
  planTitle.value = value.title;
  planGoal.value = value.learning_goal ?? "";
  assignments.value = {
    ...Object.fromEntries(
      value.snapshot.terms.flatMap((term) =>
        term.courses.map((course) => [course.course_key, term.term]),
      ),
    ),
    ...Object.fromEntries(value.snapshot.unscheduled.map((course) => [course.course_key, null])),
    ...value.assignments,
  };
  moved.value = value.snapshot.terms.some((term) =>
    term.courses.some((course) => assignments.value[course.course_key] !== term.term),
  );
  dirty.value = false;
  deletePending.value = false;
  syncPlanUrl(value.id);
}

async function loadPlan(id: string, fromRoute = false) {
  if (loading.value) return;
  if (dirty.value && !(await allowDiscard("載入計畫"))) {
    if (fromRoute) syncPlanUrl(saved.value?.id ?? null);
    return;
  }
  loading.value = true;
  error.value = "";
  notice.value = "";
  try {
    openSaved(await getSemesterPlan(id));
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "計畫載入失敗。";
  } finally {
    loading.value = false;
  }
}

async function savePlan() {
  if (!plan.value || !planTitle.value.trim() || editError.value || saved.value?.stale) return;
  loading.value = true;
  error.value = "";
  notice.value = "";
  try {
    const common = {
      title: planTitle.value.trim(),
      learning_goal: planGoal.value.trim(),
      assignments: { ...assignments.value },
      basis_version: saved.value?.basis_version ?? plan.value.basis_version,
    };
    const value = saved.value
      ? await updateSemesterPlan(saved.value.id, {
          ...common,
          expected_revision: saved.value.revision,
        })
      : await createSemesterPlan({
          ...common,
          id: newPlanId.value,
          options: {
            max_credits: plan.value.max_credits,
            term_count: plan.value.term_count,
            start_term: plan.value.start_term,
            completed_course_ids: [...completedIds.value],
            ...(selectedOptionPresent.value ? { selected_course_ids: [...extraIds.value] } : {}),
            ...(taskPriority.value === "selected_first"
              ? { priority_policy: taskPriority.value }
              : {}),
          },
        });
    openSaved(value);
    // Show the plan in the library now; the refresh below only reconciles order and staleness.
    const { id, title, revision, updated_at, stale } = value;
    savedPlans.value = [
      { id, title, revision, updated_at, stale },
      ...savedPlans.value.filter((item) => item.id !== id),
    ];
    notice.value = "已保存到這台電腦。沒有送出選課，課程內容也沒有傳送至 Gemini。";
    loading.value = false;
    try {
      await refreshSaved();
    } catch {
      // The saved plan remains available even if the library refresh fails.
    }
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "保存未完成，原計畫保留。";
  } finally {
    loading.value = false;
  }
}

async function removePlan() {
  if (!saved.value || !deletePending.value || loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    await deleteSemesterPlan(saved.value.id);
    saved.value = null;
    plan.value = null;
    syncPlanUrl(null);
    dirty.value = false;
    deletePending.value = false;
    notice.value = "已刪除選定計畫；修課紀錄和其他計畫保留。";
    try {
      await refreshSaved();
    } catch {
      // The deletion succeeded even if the library refresh fails.
    }
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "刪除未完成。";
  } finally {
    loading.value = false;
  }
}

// Every export reads the saved version, so unsaved edits never leave the page by accident.
function downloadPlan() {
  if (!saved.value) return;
  download(
    planMarkdown(saved.value),
    "text/markdown;charset=utf-8",
    planFileName(saved.value, "md"),
  );
}

function printPlan() {
  if (!saved.value) return;
  const view = window.open("", "_blank");
  if (!view) {
    error.value = "瀏覽器擋下了列印視窗；請允許彈出視窗，或改用「下載計畫」。";
    return;
  }
  view.document.write(planPrintHtml(saved.value, new URL("/plan-print.css", location.origin).href));
  view.document.close();
  view.focus();
  // Print once the linked stylesheet has loaded, or the page prints unstyled.
  if (view.document.readyState === "complete") view.print();
  else view.addEventListener("load", () => view.print(), { once: true });
}

function handlePlanAction(action: string) {
  if (action === "print") printPlan();
  if (action === "export")
    download(
      JSON.stringify(saved.value, null, 2),
      "application/json",
      planFileName(saved.value!, "json"),
    );
  if (action === "delete") deletePending.value = true;
}

const initialized = ref(false);
watch([initialized, () => props.previewRequest], ([ready, request]) => {
  if (!ready || !request || !selectedPlanCourses.value.length) return;
  // The rebuild keeps every valid placement and becomes a new candidate, so a saved plan is safe.
  if (loading.value || requestedTaskId.value) {
    notice.value = "已帶入這門課，目前的安排沒有變動。確認帶入的課程後，按「更新候選」。";
    return;
  }
  // A course the Agent was asked to schedule goes in first, then the graduation requirements.
  taskPriority.value = "selected_first";
  void createPlan();
});
onMounted(async () => {
  if (requestedPlanId.value) void loadPlan(requestedPlanId.value, true);
  else if (requestedTaskId.value) void loadTask(requestedTaskId.value);
  void getSources()
    .then((sources) => {
      historyTerms.value = sources.offering_history.covered_terms ?? [];
    })
    .catch(() => {
      // The planner still shows the actual source term after a preview is created.
    });
  try {
    await refreshSaved();
    await preferencesStore.load();
    const values = preferencesStore.preferences;
    if (values && !plan.value) {
      maxCredits.value = values.max_credits;
      termCount.value = values.term_count;
      startTerm.value = values.start_term ?? "";
    }
    initialized.value = true;
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "無法載入已保存計畫，請重新整理。";
  }
});
watch(requestedPlanId, (id) => {
  if (id && id !== saved.value?.id) void loadPlan(id, true);
});
watch(requestedTaskId, (id) => {
  if (id && !requestedPlanId.value) void loadTask(id);
});

async function loadTask(id: string) {
  if (dirty.value && !(await allowDiscard("接續學習任務"))) return;
  try {
    const task = await getStudyTask(id);
    if (requestedTaskId.value !== id || requestedPlanId.value) return;
    if (!task.confirmed_priority) throw new Error("請先在探索筆記確認學習任務的優先順序。");
    loadStudyTaskSelection(task.selected_course_ids, task.goal);
    taskPriority.value = task.confirmed_priority;
    activeTaskTitle.value = task.title;
    notice.value = `已接續「${task.title}」；優先順序已確認。建立候選並核對安排後，仍需人工保存計畫。`;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "無法載入學習任務。";
  }
}

async function createPlan(keepWithoutAsking = false) {
  if (loading.value || maxCredits.value === null || termCount.value === null) return;
  if (
    dirty.value &&
    !keepWithoutAsking &&
    !selectedPlanCourses.value.length &&
    !(await allowDiscard("建立新候選"))
  )
    return;
  const hadSaved = !!saved.value;
  const previousTitle = planTitle.value;
  const previousAssignments = { ...assignments.value };
  const rebuildingSettings = editingSetup.value && !!plan.value;
  const preserveMoves =
    !!plan.value && (selectedPlanCourses.value.length > 0 || (rebuildingSettings && moved.value));
  loading.value = true;
  error.value = "";
  try {
    if (preferencesStore.preferences?.entry_year !== 112) {
      throw new Error("目前只有 112 入學規則可供規劃；請先在畢業進度確認入學年度。");
    }
    const selectedIds = [...new Set([...extraIds.value, ...selectedPlanCourses.value])];
    const pendingGoal =
      activeTaskTitle.value || selectedPlanCourses.value.length ? explorationGoal.value : null;
    plan.value = await buildSemesterPlan({
      max_credits: maxCredits.value,
      term_count: termCount.value,
      ...(startTerm.value ? { start_term: startTerm.value } : {}),
      selected_course_ids: selectedIds,
      priority_policy: taskPriority.value,
    });
    completedIds.value = [];
    selectedOptionPresent.value = true;
    extraIds.value = selectedIds;
    if (pendingGoal !== null) planGoal.value = pendingGoal;
    clearPlanSelection();
    activeTaskTitle.value = "";
    comparison.value = null;
    saved.value = null;
    syncPlanUrl(null);
    newPlanId.value = crypto.randomUUID();
    // Only a copy of a saved plan needs another name; an unsaved preview keeps its own.
    planTitle.value =
      rebuildingSettings || preserveMoves
        ? hadSaved
          ? `${previousTitle}（${rebuildingSettings ? "更新" : "加入探索課程"}）`.slice(0, 100)
          : previousTitle || "我的修課計畫"
        : "我的修課計畫";
    assignments.value = {
      ...Object.fromEntries(
        plan.value.terms.flatMap((term) =>
          term.courses.map((course) => [course.course_key, term.term]),
        ),
      ),
      ...Object.fromEntries(plan.value.unscheduled.map((course) => [course.course_key, null])),
    };
    if (preserveMoves) {
      const totals: Record<string, number> = Object.fromEntries(
        plan.value.terms.map((term) => [term.term, 0]),
      );
      const preserved: Record<string, string | null> = {};
      const all = [...plan.value.terms.flatMap((term) => term.courses), ...plan.value.unscheduled];
      let conflicts = 0;
      // Reserve still-valid manual placements before placing new candidates.
      for (const course of all.filter((item) => item.course_key in previousAssignments)) {
        const term = previousAssignments[course.course_key] ?? null;
        if (term === null) {
          preserved[course.course_key] = null;
          continue;
        }
        if (
          term in totals &&
          course.eligible_semesters.includes(term.split("-")[1]!) &&
          totals[term]! + course.credits <= plan.value.max_credits
        ) {
          preserved[course.course_key] = term;
          totals[term] = totals[term]! + course.credits;
        } else {
          preserved[course.course_key] = null;
          conflicts += 1;
        }
      }
      for (const course of all.filter((item) => !(item.course_key in preserved))) {
        const term = assignments.value[course.course_key];
        if (term && totals[term]! + course.credits <= plan.value.max_credits) {
          preserved[course.course_key] = term;
          totals[term] = totals[term]! + course.credits;
        } else preserved[course.course_key] = null;
      }
      assignments.value = preserved;
      notice.value = `${rebuildingSettings ? "已依新設定重建候選" : "已加入探索課程"}並沿用有效安排。${conflicts ? `${conflicts} 項安排需重新確認。` : ""}請確認後保存為新計畫。`;
    }
    editingSetup.value = false;
    reviewingSaved.value = false;
    dirty.value = true;
    deletePending.value = false;
    if (!preserveMoves) {
      moved.value = false;
      notice.value = "";
    }
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "候選計畫暫時無法建立。";
  } finally {
    loading.value = false;
  }
}

watch(studentDataRevision, async () => {
  if (!saved.value) return;
  try {
    const latest = await getSemesterPlan(saved.value.id);
    saved.value = { ...saved.value, stale: latest.stale };
    await refreshSaved();
  } catch {
    error.value = "修課資料已更新；請重新載入計畫確認資料版本。";
  }
});
watch(
  () => preferencesStore.preferences,
  (values) => {
    if (values && !plan.value) {
      maxCredits.value = values.max_credits;
      termCount.value = values.term_count;
      startTerm.value = values.start_term ?? "";
    }
  },
);
async function compareCurrentPlan() {
  if (!saved.value) return;
  loading.value = true;
  error.value = "";
  try {
    comparison.value = await getSemesterPlanDiff(saved.value.id);
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : "無法比較資料變動。";
  } finally {
    loading.value = false;
  }
}
async function useComparedCopy() {
  if (loading.value || !comparison.value || !saved.value) return;
  if (dirty.value && !(await allowDiscard("以比較結果建立新候選"))) return;
  const result = comparison.value;
  planTitle.value = `${saved.value.title}（更新）`.slice(0, 100);
  plan.value = result.preview;
  assignments.value = { ...result.assignments };
  moved.value = true;
  extraIds.value = [...(result.preview.selected_course_ids ?? [])];
  completedIds.value = [...result.original.options.completed_course_ids];
  selectedOptionPresent.value = result.original.options.selected_course_ids !== undefined;
  saved.value = null;
  editingSetup.value = false;
  reviewingSaved.value = false;
  syncPlanUrl(null);
  newPlanId.value = crypto.randomUUID();
  dirty.value = true;
  comparison.value = null;
  notice.value = "已建立更新候選並保留有效安排。請檢查未安排項目，再保存為新計畫；原計畫保留。";
}

function recordStatusLabel(status: string) {
  return status === "reported_failed"
    ? "使用者回報未通過"
    : status === "no_matching_record"
      ? "無匹配修課紀錄"
      : "修課狀態待核對";
}

function jumpToAssignments() {
  void assignmentDetails.value?.reveal();
}

function focusPlanSettings() {
  editingSetup.value = true;
  void nextTick(() => plannerOptions.value?.querySelector<HTMLInputElement>("input")?.focus());
}

function jumpToSave() {
  planEditorHeading.value?.focus();
}
defineExpose({
  stage,
  loading,
  queuedCourses,
  selectedCourseOutcomes,
  jumpToSave,
  downloadPlan,
  canPreview: computed(() => preferencesStore.preferences?.entry_year === 112 && !loading.value),
  preview: () => plannerOptions.value?.requestSubmit(),
});
</script>

<template>
  <section class="semester-planner" aria-labelledby="semester-planner-heading">
    <h2 class="sr-only" id="semester-planner-heading">學期安排</h2>
    <ol class="plan-steps" aria-label="排課進度">
      <li
        v-for="(label, key) in { setup: '設定學期', review: '檢查安排', saved: '保存與下載' }"
        :key="key"
        :aria-current="stage === key ? 'step' : undefined"
      >
        {{ label }}
      </li>
    </ol>
    <Transition name="planner-stage">
      <div
        :key="stage"
        class="planner-stage"
        :data-stage="stage"
        :data-plain="(stage === 'setup' && !needsRecords) || undefined"
        role="status"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.arrowRight" /></svg>
        <div>
          <strong>{{
            stage === "setup"
              ? needsRecords
                ? "先匯入修課紀錄"
                : "想安排幾個學期？"
              : stage === "review"
                ? "確認各學期的課程"
                : "計畫已保存在本機"
          }}</strong>
          <p v-if="stage === 'setup' && needsRecords">
            沒有修課紀錄時，候選會從大一必修排起。
            <RouterLink to="/graduation#record-manager-heading">匯入修課紀錄</RouterLink>
          </p>
          <p v-else-if="stage === 'setup'">先用預設值試排，或調整學分與學期數。預覽不會保存。</p>
          <p v-else-if="stage === 'review'">
            先看哪些課沒排進去。可拖曳或用選單換學期，確認後再保存。
          </p>
          <p v-else>下載計畫帶去和導師討論。修課資料有變動時，先比較差異再另存新計畫。</p>
        </div>
      </div>
    </Transition>
    <section v-if="queuedCourses.length" class="saved-plans" aria-label="待加入的探索課程">
      <h3>從探索加入的課程</h3>
      <p v-if="explorationGoal">學習目標草稿：{{ explorationGoal }}</p>
      <p>建立或更新候選後，核對這些課程的安排，再保存計畫。</p>
      <ul>
        <li v-for="course in queuedCourses" :key="course.course_id">
          {{ course.title }} · {{ course.credits }} 學分
          <Button
            data-variant="secondary"
            type="button"
            :disabled="loading"
            @click="removePlanCourse(course.course_id)"
          >
            移除
          </Button>
        </li>
      </ul>
      <Button
        data-variant="secondary"
        v-if="stage !== 'setup'"
        type="button"
        :disabled="loading"
        @click="focusPlanSettings"
      >
        設定並加入候選
      </Button>
    </section>
    <p v-if="activeTaskTitle" class="planner-privacy" role="status">
      接續任務「{{ activeTaskTitle }}」：{{
        taskPriority === "selected_first" ? "先排挑選課程" : "先排畢業要求候選"
      }}。 仍依學分上限與歷年開課核對；不能排入的課程會顯示原因。
    </p>
    <Button
      data-variant="secondary"
      v-if="activeTaskTitle && stage !== 'setup'"
      type="button"
      :disabled="loading"
      @click="focusPlanSettings"
    >
      設定任務候選
    </Button>
    <p
      v-if="preferencesStore.preferences && preferencesStore.preferences.entry_year !== 112"
      class="planner-cohort-note"
      role="status"
    >
      目前只支援 112 學年度入學的部分規則。你的規劃偏好為
      {{ preferencesStore.preferences.entry_year }} 入學；若年度填錯，請前往
      <RouterLink to="/graduation#preferences-heading">畢業進度的規劃偏好</RouterLink>
      修正。若年度正確，目前無法建立此年度的個人候選。
    </p>
    <form
      v-if="stage === 'setup'"
      ref="plannerOptions"
      class="planner-options"
      @submit.prevent="createPlan()"
    >
      <Field class="planner-field">
        <FieldLabel>每學期學分上限</FieldLabel>
        <NumberInput v-model:value="maxCredits" :min="3" :max="24" :disabled="loading" required>
          <NumberInputGroup><NumberInputControl /></NumberInputGroup>
        </NumberInput>
      </Field>
      <Field class="planner-field">
        <FieldLabel>規劃學期數</FieldLabel>
        <NumberInput v-model:value="termCount" :min="1" :max="8" :disabled="loading" required>
          <NumberInputGroup><NumberInputControl /></NumberInputGroup>
        </NumberInput>
      </Field>
      <Field class="planner-field">
        <FieldLabel>起始學期（可留空）</FieldLabel>
        <Input
          v-model="startTerm"
          placeholder="例如 115-2"
          pattern="[0-9]{3}-[12]"
          :disabled="loading"
          aria-describedby="default-start-term"
        />
      </Field>
      <Button
        data-variant="primary"
        type="submit"
        :disabled="loading || preferencesStore.preferences?.entry_year !== 112"
      >
        {{ loading ? "正在建立候選計畫…" : "建立候選計畫" }}
      </Button>
      <p v-if="editingSetup && plan" class="planner-privacy">
        重建會建立新候選；已保存的原計畫會保留。
      </p>
      <Button
        data-variant="secondary"
        v-if="editingSetup && plan"
        type="button"
        :disabled="loading"
        @click="editingSetup = false"
      >
        返回候選結果
      </Button>
      <p id="default-start-term" class="planner-default-term">
        <template v-if="inferredStartTerm"
          >留空預設 {{ inferredStartTerm }}，依最新歷年開課
          {{ latestHistoryTerm }} 推算；未來實際開課待確認。</template
        >
        <template v-else>留空時依最新歷年開課推算；未來實際開課待確認。</template>
      </p>
    </form>
    <p v-if="error" class="planner-error" role="alert" data-slot="alert" data-variant="destructive">
      {{ errorText }}
    </p>
    <p v-else-if="loading" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在本機整理修課狀態與公開資料…
    </p>
    <p v-if="notice" :key="notice" role="status" class="planner-privacy planner-feedback">
      {{ notice }}
    </p>
    <section
      v-if="stage === 'saved' && saved && plan"
      class="saved-summary"
      aria-label="已保存計畫摘要"
    >
      <h3>{{ saved.title }}</h3>
      <p v-if="saved.learning_goal">{{ saved.learning_goal }}</p>
      <p>
        {{ plan.start_term }} 起 · {{ plan.term_count }} 學期 · 每學期最多
        {{ plan.max_credits }} 學分
      </p>
      <p>
        已安排 {{ arrangedTerms.reduce((total, term) => total + term.courses.length, 0) }} 門 ·
        未安排 {{ unarrangedCourses.length }} 門
      </p>
      <p v-if="saved.stale" class="planner-warnings">資料或規則已更新，請比較差異後建立新候選。</p>
      <div class="plan-actions">
        <Button data-variant="primary" type="button" @click="downloadPlan">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.download" /></svg>
          下載計畫
        </Button>
        <Button data-variant="secondary" type="button" @click="printPlan">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.printer" /></svg>
          列印或存成 PDF
        </Button>
        <Button data-variant="secondary" type="button" @click="reviewingSaved = true"
          >查看與調整計畫</Button
        >
        <RouterLink data-variant="quiet" to="/overview">返回我的首頁</RouterLink>
        <RouterLink data-variant="quiet" to="/courses">繼續探索課程</RouterLink>
      </div>
    </section>
    <p v-if="plan && stage !== 'setup' && orderNotice" class="order-notice" role="status">
      {{ orderNotice }}
    </p>
    <div v-if="plan && stage !== 'setup' && !planProposal" class="move-toolbar">
      <span role="status">{{
        dragHint ||
        (saved?.stale
          ? "請先更新計畫"
          : dirty
            ? "候選尚未保存。"
            : "拖曳課程到其他學期，或用選單調整")
      }}</span>
      <Button
        v-if="canDrag"
        data-variant="quiet"
        type="button"
        @click="
          reviewingSaved = true;
          nextTick(jumpToAssignments);
        "
        >調整學期</Button
      >
      <Button v-if="dirty" data-variant="secondary" type="button" @click="jumpToSave"
        >前往保存</Button
      >
    </div>
    <div
      v-if="plan && stage !== 'setup'"
      ref="board"
      class="planned-terms"
      aria-label="各學期課程安排"
    >
      <article
        v-for="semester in arrangedTerms"
        :key="semester.term"
        class="planned-term"
        :data-term="semester.term"
        :class="{
          'can-drop': dragged && !blockedReason(semester.term),
          'over-term': hoverTerm === semester.term,
        }"
        @dragover.prevent="hoverTerm = semester.term"
        @drop.prevent="dropCourse(semester.term)"
      >
        <h4>
          {{ semester.term }}
          <span
            >{{ semester.total_credits
            }}<b v-if="creditDelta(semester.term)">
              → {{ semester.total_credits + creditDelta(semester.term) }}</b
            >
            / {{ plan.max_credits }} 學分</span
          >
        </h4>
        <UiMeter
          :label="semester.term + ' 學期預計學分'"
          :value="semester.total_credits + creditDelta(semester.term)"
          :max="plan.max_credits"
          :value-text="`${semester.total_credits + creditDelta(semester.term)} / ${plan.max_credits} 學分`"
        />
        <!-- Always laid out while moving is possible, so starting a drag does not grow every
             term card under the pointer; it only fades in. -->
        <span
          v-if="canDrag"
          class="drop-hint"
          :data-visible="dragged ? '' : undefined"
          :aria-hidden="dragged ? undefined : 'true'"
          >{{ (dragged && blockedReason(semester.term)) || "放到這學期" }}</span
        >
        <div v-if="planProposal?.to === semester.term" class="term-incoming">
          <strong>{{ planProposal.title }}</strong>待批准移入 ·
          {{ planProposal.courseCredits }} 學分
        </div>
        <p v-if="!semester.courses.length && planProposal?.to !== semester.term">尚未安排課程</p>
        <ul v-else>
          <li
            v-for="course in semester.courses"
            :key="course.course_key"
            :draggable="canDrag"
            @dragstart="beginMove($event, course.course_key)"
            @dragend="finishMove"
            :class="{ 'term-outgoing': planProposal?.courseKey === course.course_key }"
          >
            <strong>{{ course.title }}</strong
            ><span v-if="planProposal?.courseKey === course.course_key"
              >待批准 ·
              {{ planProposal.to === "暫不安排" ? "暫不安排" : "移至 " + planProposal.to }}</span
            >
            <small v-if="displayMode.developerMode && course.code"
              >課程代碼 {{ course.code }}</small
            >
            <span class="course-meta"
              >{{ course.credits }} 學分 · {{ categoryLabel(course.category)
              }}{{ course.curriculum_term ? ` · ${course.curriculum_term}` : ""
              }}{{
                course.record_status === "no_matching_record"
                  ? ""
                  : ` · ${recordStatusLabel(course.record_status)}`
              }}</span
            >
            <UiDisclosure v-if="course.offerings.length" class="offering-disclosure">
              <template #summary>歷年開課來源 · {{ course.offerings.length }} 筆</template>
              <ul class="offering-evidence">
                <li
                  v-for="offering in course.offerings"
                  :key="`${offering.term}-${offering.course_code}`"
                >
                  <a :href="offering.detail_url" target="_blank" rel="noopener noreferrer"
                    >{{ offering.term }} 歷年開課紀錄<template v-if="displayMode.developerMode">
                      · 代碼 {{ offering.course_code }}</template
                    ></a
                  >
                </li>
              </ul>
            </UiDisclosure>
          </li>
        </ul>
      </article>
    </div>
    <div
      v-if="plan && (stage === 'review' || (stage === 'saved' && comparison))"
      class="planner-result"
    >
      <h3>候選結果</h3>
      <p class="planner-context" role="status">
        {{ plan.cohort }} 學年度入學 · 從 {{ plan.start_term }} 起 {{ plan.term_count }} 學期 ·
        每學期最多 {{ plan.max_credits }} 學分
      </p>
      <p class="planner-privacy planner-result-note">
        必修依 112
        課程表的授課學期，其餘依修課紀錄與歷年開課整理；歷史學期不保證未來開課，未對照規則仍須核對。
      </p>
      <div class="planner-result-summary" aria-label="候選結果摘要">
        <p>
          安排：已排入
          {{ arrangedTerms.reduce((total, term) => total + term.courses.length, 0) }} 門 · 未排入
          {{ unarrangedCourses.length }} 門
        </p>
        <p>
          修課紀錄：候選中無匹配紀錄 {{ noMatchingRecordCount }} 門 · 已匯入紀錄狀態待確認
          {{ plan.pending_confirmation.length }} 門
        </p>
      </div>
      <section
        v-if="selectedCourseOutcomes.length"
        class="planner-selected-outcomes"
        aria-labelledby="planner-selected-heading"
      >
        <h4 id="planner-selected-heading">本次帶入的課程</h4>
        <p v-if="planGoal">學習目標 · {{ planGoal }}</p>
        <p>以下是你指定的課程，其餘安排依畢業要求與學分上限試排。</p>
        <ul>
          <li v-for="course in selectedCourseOutcomes" :key="course.id">
            <strong>{{ course.title }}</strong>
            <span v-if="course.term" class="planner-selected-scheduled"
              >已排入 {{ course.term }} 學期</span
            >
            <span v-else class="planner-selected-unarranged">未排入：{{ course.reason }}</span>
            <p v-if="course.later">{{ course.later }}</p>
          </li>
        </ul>
        <p v-if="selectedNeedsSettings">
          可調整學分上限或規劃學期後重建候選；仍須核對歷年開課與未來課表。
        </p>
        <Button
          data-variant="secondary"
          v-if="selectedNeedsSettings"
          type="button"
          @click="focusPlanSettings"
        >
          調整規劃設定
        </Button>
      </section>
      <section class="planner-key-gaps" aria-labelledby="planner-key-gaps-heading">
        <h4 id="planner-key-gaps-heading">先核對</h4>
        <ul>
          <li v-if="noMatchingRecordCount">無匹配紀錄不代表未修；請核對修課資料。</li>
          <li v-if="noImportedRecords">未匯入修課紀錄；這不是個人剩餘課程清單。</li>
          <li v-if="istuRecordsUnconfirmed">iSTU 清單不含通過狀態；請確認修課狀態。</li>
          <li v-if="plan.unresolved_requirements.length">
            {{ plan.unresolved_requirements.length }} 項畢業要求尚未逐門排課。
          </li>
          <li v-if="unknownConditions.length">仍待核對：{{ unknownConditions.join("、") }}。</li>
        </ul>
      </section>
      <div class="planner-shortcuts">
        <Button data-variant="primary" type="button" @click="jumpToSave">前往保存計畫</Button>
        <Button
          data-variant="secondary"
          type="button"
          :disabled="!candidates.length"
          @click="jumpToAssignments"
        >
          調整課程安排
        </Button>
        <Button data-variant="secondary" type="button" @click="focusPlanSettings"
          >調整規劃設定</Button
        >
        <Button
          data-variant="secondary"
          v-if="saved && !dirty"
          type="button"
          @click="
            reviewingSaved = false;
            comparison = null;
          "
          >返回已保存摘要</Button
        >
      </div>
      <p v-if="saved?.stale" class="planner-warnings" role="status">
        資料或規則已更新，這份計畫需要重新核對。原安排仍保留，可匯出；請建立新候選後另存，不會自動覆寫。
      </p>
      <Button
        data-variant="secondary"
        v-if="saved"
        type="button"
        :disabled="loading"
        @click="compareCurrentPlan"
      >
        比較目前資料與原計畫
      </Button>
      <section v-if="comparison" class="saved-plans plan-diff" aria-label="計畫差異">
        <h3>這次資料變動</h3>
        <p>
          新增 {{ comparison.changes.added.length }} 門 · 移除
          {{ comparison.changes.removed.length }} 門 · 狀態變更
          {{ comparison.changes.status_changed.length }} 項 · 待重新安排
          {{ comparison.changes.invalid_placements.length }} 項
        </p>
        <ul>
          <li v-for="item in comparison.changes.added" :key="`add:${item.course_key}`">
            新增：{{ item.title }}
          </li>
          <li v-for="item in comparison.changes.removed" :key="`remove:${item.course_key}`">
            移除：{{ item.title }}
          </li>
          <li v-for="item in comparison.changes.status_changed" :key="`status:${item.course_key}`">
            狀態變更：{{ item.title }}
          </li>
          <li
            v-for="item in comparison.changes.invalid_placements"
            :key="`placement:${item.course_key}`"
          >
            待重新安排：{{ item.title }} · {{ item.reason }}
          </li>
        </ul>
        <p>比較不會改寫原計畫。仍符合學期與學分限制的手動安排會沿用。</p>
        <Button data-variant="secondary" type="button" :disabled="loading" @click="useComparedCopy">
          沿用有效安排，建立新版本候選
        </Button>
      </section>
      <p class="planner-caution">
        這是條件式安排，不能作為畢業資格判定。
        <template v-if="plan.selected_course_ids?.length"
          >未對應規則的探索課程不計入畢業要求。</template
        >
      </p>
      <UiDisclosure class="planner-gaps">
        <template #summary>資料限制 · {{ plan.warnings.length }} 項</template>
        <ul>
          <li v-for="warning in plan.warnings" :key="warning">{{ warning }}</li>
        </ul>
      </UiDisclosure>
      <UiDisclosure v-if="plan.verification" class="planner-gaps" summary="需要確認的規劃條件">
        <p v-if="dirty" class="planner-privacy">
          安排已修改，以下為上次伺服器核對結果；保存時會重新核對目前安排。
        </p>
        <ul>
          <li
            v-for="check in plan.verification.checks.filter((item) => item.status !== 'passed')"
            :key="check.name"
          >
            {{ check.status === "unknown" ? "待確認" : "未通過" }}：{{ check.message }}
          </li>
        </ul>
      </UiDisclosure>
      <UiDisclosure
        v-if="displayMode.developerMode && plan.verification"
        class="planner-gaps"
        summary="Dev · 完整核對紀錄"
      >
        <p>
          資料版本：{{ plan.basis_version
          }}<template v-if="saved"> · 保存版本：{{ saved.revision }}</template>
        </p>
        <ul>
          <li v-for="check in plan.verification.checks" :key="check.name">
            {{ check.name }} · {{ check.status }} · {{ check.message }}
          </li>
        </ul>
      </UiDisclosure>
      <UiDisclosure v-if="plan.pending_confirmation.length" class="planner-gaps">
        <template #summary>先確認修課狀態 · {{ plan.pending_confirmation.length }} 門</template>
        <ul>
          <li
            v-for="course in plan.pending_confirmation"
            :key="course.code || `${course.category}:${course.title}`"
          >
            {{ course.title }} ·
            {{ categoryLabel(course.category) }}
          </li>
        </ul>
      </UiDisclosure>
      <UiDisclosure v-if="unarrangedCourses.length" class="planner-gaps">
        <template #summary>未排入學期的候選課程 · {{ unarrangedCourses.length }} 門</template>
        <ul>
          <li
            v-for="course in unarrangedCourses"
            :key="course.code || `${course.category}:${course.title}`"
          >
            {{ course.title }} · {{ course.credits }} 學分：{{ course.reason }}
          </li>
        </ul>
      </UiDisclosure>
      <UiDisclosure v-if="plan.unresolved_requirements.length" class="planner-gaps">
        <template #summary
          >尚未納入逐門排課的畢業要求 · {{ plan.unresolved_requirements.length }} 項</template
        >
        <ul>
          <li v-for="item in plan.unresolved_requirements" :key="item.category">
            {{ categoryLabel(item.category)
            }}<template v-if="item.required_credits !== null">
              · {{ item.required_credits }} 學分</template
            >：{{ item.reason }}
          </li>
        </ul>
      </UiDisclosure>
      <p class="planner-source">
        歷史開課資料：<a
          :href="plan.history_source.url"
          target="_blank"
          rel="noopener noreferrer"
          >{{ plan.history_source.title }}</a
        >（{{ plan.history_terms.join("、") }}）。
      </p>
      <div class="plan-editor">
        <h4 ref="planEditorHeading" tabindex="-1">調整與保存</h4>
        <Field class="plan-editor-field">
          <FieldLabel>計畫名稱</FieldLabel>
          <Input
            id="semester-plan-title"
            v-model="planTitle"
            maxlength="100"
            :disabled="loading || saved?.stale"
            @input="dirty = true"
          />
        </Field>
        <Field class="plan-editor-field">
          <FieldLabel>探索目標或選課條件（可留空）</FieldLabel>
          <Textarea
            id="semester-plan-goal"
            v-model="planGoal"
            maxlength="500"
            rows="2"
            :disabled="loading || saved?.stale"
            @input="dirty = true"
          />
        </Field>
        <div class="plan-actions">
          <Button
            type="button"
            data-variant="primary"
            :disabled="loading || !planTitle.trim() || !!editError || saved?.stale"
            @click="savePlan"
          >
            {{ saved ? "保存修改" : "保存計畫" }}
          </Button>
          <UiTooltip
            v-if="saved"
            v-slot="{ trigger }"
            text="下載的是上次保存的版本"
            :disabled="!dirty"
          >
            <Button
              v-bind="trigger"
              type="button"
              data-variant="secondary"
              :disabled="loading"
              @click="downloadPlan"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.download" /></svg>
              下載計畫
            </Button>
          </UiTooltip>
          <Menu v-if="saved" @action="handlePlanAction">
            <MenuTrigger type="button" :disabled="loading">更多計畫操作</MenuTrigger>
            <MenuContent class="planner-menu" align="end" :side-offset="6">
              <MenuItem value="print">列印或存成 PDF</MenuItem>
              <MenuItem value="export">下載 JSON 備份</MenuItem>
              <MenuItem value="delete">刪除計畫</MenuItem>
            </MenuContent>
          </Menu>
          <Button
            data-variant="secondary"
            data-tone="danger"
            v-if="deletePending"
            type="button"
            :disabled="loading"
            @click="removePlan"
          >
            確認刪除這份計畫
          </Button>
          <Button
            data-variant="secondary"
            v-if="deletePending"
            type="button"
            :disabled="loading"
            @click="deletePending = false"
          >
            取消刪除
          </Button>
        </div>
        <p v-if="deletePending">只刪除「{{ saved?.title }}」，不會刪除修課紀錄。</p>
        <p v-if="dirty" class="planner-privacy">有尚未保存的修改。</p>
        <p
          v-if="editError"
          class="planner-error"
          role="alert"
          data-slot="alert"
          data-variant="destructive"
        >
          {{ editError }}
        </p>
        <UiDisclosure v-if="candidates.length" ref="assignmentDetails">
          <template #summary>調整課程安排 · {{ candidates.length }} 門候選</template>
          <p class="planner-privacy">僅能安排已核對的候選課程。</p>
          <label v-for="course in candidates" :key="course.course_key" class="assignment-row">
            <span>{{ course.title }} · {{ course.credits }} 學分</span>
            <Select
              :value="assignments[course.course_key]"
              :items="[
                { value: '', label: '暫不安排' },
                ...plan.terms.map((term) => ({
                  value: term.term,
                  label: `${term.term} 學期`,
                  disabled: !course.eligible_semesters.includes(term.term.split('-')[1]!),
                })),
              ]"
              :disabled="loading || saved?.stale"
              placeholder="暫不安排"
              @value-change="
                (value) => {
                  assignments[course.course_key] = value || null;
                  dirty = true;
                  moved = true;
                  notice = `${course.title}：${assignments[course.course_key] ? `已安排到 ${assignments[course.course_key]} 學期` : '暫不安排'}。學分小計已更新，請確認後保存。`;
                }
              "
            >
              <SelectTrigger :aria-label="`${course.title} 安排學期`"
                ><SelectValue /><span aria-hidden="true">▾</span></SelectTrigger
              >
              <SelectContent class="planner-select-content">
                <SelectItem value="">暫不安排</SelectItem>
                <SelectItem
                  v-for="term in plan.terms"
                  :key="term.term"
                  :value="term.term"
                  :disabled="!course.eligible_semesters.includes(term.term.split('-')[1]!)"
                  >{{ term.term }} 學期</SelectItem
                >
              </SelectContent>
            </Select>
          </label>
        </UiDisclosure>
      </div>
    </div>
    <section class="saved-plans" aria-labelledby="saved-plans-heading">
      <h3 id="saved-plans-heading">已保存的計畫</h3>
      <p v-if="!savedPlans.length" class="saved-plans-empty">
        尚未保存計畫。建立候選並核對後，按「保存計畫」就會出現在這裡。
      </p>
      <ul v-else>
        <li v-for="item in savedPlans" :key="item.id">
          <Button
            data-variant="row"
            type="button"
            :disabled="loading"
            :aria-current="saved?.id === item.id ? 'true' : undefined"
            @click="loadPlan(item.id)"
          >
            <strong>{{ item.title }}</strong>
            <span
              ><em v-if="item.stale">需要重新核對</em>
              <time :datetime="item.updated_at">{{ formatDate(item.updated_at) }}</time
              ><template v-if="displayMode.developerMode">
                · 第 {{ item.revision }} 版</template
              ></span
            >
          </Button>
        </li>
      </ul>
    </section>
    <AlertDialog :controller="confirmDiscard.controller">
      <AlertDialogBackdrop class="planner-dialog-backdrop" />
      <DiscardDialogContent v-slot="{ state }" class="planner-discard-dialog">
        <AlertDialogTitle>放棄尚未保存的修改？</AlertDialogTitle>
        <AlertDialogDescription>
          繼續{{ state.payload?.action }}會捨棄目前的修改。
        </AlertDialogDescription>
        <div class="plan-actions">
          <AlertDialogClose>繼續編輯</AlertDialogClose>
          <AlertDialogClose data-variant="primary" value="confirm">放棄修改</AlertDialogClose>
        </div>
      </DiscardDialogContent>
    </AlertDialog>
    <!-- Comparing needs two saved plans; until then the section is only noise. -->
    <PlanComparison
      v-if="savedPlans.length >= 2 || libraryError"
      :plans="savedPlans"
      :loading="libraryLoading"
      :error="libraryError"
      @refresh="retryLibrary"
    />
  </section>
</template>

<style scoped>
.saved-summary {
  margin-top: 24px;
  padding: 20px 0;
  border-top: 1px solid var(--rule);
}
.saved-summary p {
  margin-top: 8px;
}
.saved-summary .plan-actions {
  margin-top: 16px;
}
.semester-planner {
  margin: 24px 0 38px;
  padding-bottom: 32px;
  border-bottom: 1px solid var(--rule);
  color: var(--ink);
  font-family: var(--font-body);
}
.semester-planner h2 {
  margin: 0 0 6px;
  font: 700 var(--text-2xl)/var(--leading-tight) var(--font-title);
  letter-spacing: -0.02em;
}
.planner-intro {
  max-width: 72ch;
  margin: 0;
  color: var(--muted);
  font-size: var(--text-md);
  line-height: var(--leading-body);
}
.planner-options {
  display: grid;
  grid-template-columns: 148px 148px minmax(220px, 280px) max-content;
  align-items: end;
  gap: 8px 16px;
  margin: 20px 0 8px;
}
.planner-options .planner-field {
  display: grid;
  gap: 8px;
  font-size: var(--text-sm);
  font-weight: 700;
}
.planner-options input {
  box-sizing: border-box;
  width: 100%;
  min-height: 42px;
  padding: 8px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: var(--text-md) var(--font-data);
  font-variant-numeric: tabular-nums;
}
.planner-options button {
  min-height: 42px;
  padding: 8px 20px;
}
.planner-options :is(input, button):focus-visible,
.planner-gaps :deep(.ui-disclosure-trigger):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.planner-privacy {
  margin: 0;
  color: var(--muted);
  font-size: var(--text-sm);
}
.planner-result-note {
  margin-top: 8px;
}
.saved-plans {
  margin-top: 28px;
  border-top: 1px solid var(--rule);
  padding-top: 16px;
}
.saved-plans h3 {
  margin: 0 0 8px;
  font-size: var(--text-lg);
}
/* Nothing saved yet reads as one line under the heading, not a dashed box. */
.saved-plans .saved-plans-empty {
  margin: 0;
  font-size: var(--text-sm);
}
.saved-plans p,
.saved-plans span {
  color: var(--muted);
  font-size: var(--text-xs);
}
.saved-plans ul {
  list-style: none;
  padding: 0;
  margin: 0;
}
.saved-plans li {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 6px;
}
.plan-editor {
  margin-top: 32px;
  padding-top: 24px;
  border-top: 1px solid var(--rule);
}
.plan-editor > h4 {
  margin: 0 0 16px;
  font: 700 var(--text-lg)/var(--leading-tight) var(--font-title);
}
/* 前往保存 moves focus here for screen readers; it is not a control, so it shows no ring. */
.plan-editor > h4:focus {
  outline: none;
}
.plan-editor-field + .plan-editor-field {
  margin-top: 16px;
}
.plan-editor-field label {
  display: block;
  margin-bottom: 6px;
  font-weight: 700;
}
.plan-editor input,
.plan-editor textarea,
.plan-editor [data-slot="select-trigger"] {
  box-sizing: border-box;
  min-height: 44px;
  max-width: 100%;
  padding: 8px 12px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  font: inherit;
}
.plan-editor-field input {
  width: min(100%, 420px);
}
.plan-editor-field textarea {
  display: block;
  width: min(100%, 72ch);
  min-height: 80px;
  margin-bottom: 14px;
  resize: none;
}
.assignment-row [data-slot="select-trigger"] {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-width: 10rem;
  text-align: left;
}
.planner-select-content,
.planner-menu {
  max-height: 240px;
  overflow: auto;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-float);
}
.planner-select-content [data-slot="select-item"],
.planner-menu [data-slot="menu-item"] {
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}
.planner-select-content [data-highlighted],
.planner-menu [data-highlighted] {
  background: var(--accent-soft);
}
.planner-dialog-backdrop {
  position: fixed;
  inset: 0;
  background: rgb(0 0 0 / 0.5);
}
.planner-discard-dialog {
  position: fixed;
  inset: 50% auto auto 50%;
  width: min(420px, calc(100% - 32px));
  max-height: calc(100dvh - 32px);
  padding: 24px;
  overflow: auto;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--surface);
  color: var(--ink);
  translate: -50% -50%;
}
.plan-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 12px 0;
}
.saved-plans button {
  min-height: 42px;
  padding: 8px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  cursor: pointer;
}
@media (hover: hover) and (pointer: fine) {
  .saved-plans button:hover {
    border-color: var(--ink);
  }
}
.saved-plans button[aria-current="true"] {
  font-weight: 700;
  border-color: var(--ink);
}
.plan-editor .ui-disclosure {
  margin-top: 24px;
}
.plan-editor :deep(.ui-disclosure-trigger) {
  min-height: 44px;
  padding: 10px 0;
  cursor: pointer;
  font-weight: 700;
}
.assignment-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  border-bottom: 1px solid var(--rule);
  padding: 10px 0;
  font-size: var(--text-md);
}
.semester-planner :is(button, input, select):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.semester-planner :is(button, input, select):disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.planner-error {
  color: var(--query-error);
}
.planner-result {
  margin-top: 36px;
  animation: plan-reveal var(--dur-fast) var(--ease-out);
}
.planner-result > h3 {
  margin: 0 0 8px;
  font: 700 var(--text-2xl)/var(--leading-tight) var(--font-title);
}
.planner-result-summary {
  margin: 14px 0 0;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.planner-result-summary p {
  margin: 0;
}
.planner-result-summary p + p {
  margin-top: 4px;
}
.planner-key-gaps {
  margin-top: 16px;
  padding: 16px 20px;
  background: var(--warning-soft);
  border-radius: var(--radius-md);
}
.planner-key-gaps h4 {
  margin: 0 0 8px;
  font: 700 var(--text-md)/var(--leading-tight) var(--font-title);
}
.planner-key-gaps ul {
  margin: 0;
  padding-left: 20px;
  font-size: var(--text-md);
  line-height: var(--leading-body);
}
.planner-shortcuts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}
.planner-caution {
  max-width: 72ch;
  margin: 16px 0 0;
  color: var(--warning);
  font-size: var(--text-md);
  line-height: var(--leading-body);
}
.planner-context {
  margin: 0;
  color: var(--muted);
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}
.order-notice {
  margin-block: 16px 0;
  padding: 12px 16px;
  color: var(--warning);
  background: var(--warning-soft);
  border-radius: var(--radius-sm);
}
.move-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-block: 16px;
  color: var(--muted);
}
.move-toolbar span {
  margin-inline-end: auto;
}
.planned-term li[draggable="true"] > strong {
  cursor: grab;
}
.planned-term li[draggable="true"] > strong::before {
  content: "⠿";
  color: var(--muted);
  margin-inline-end: 8px;
}
.planned-term.can-drop {
  outline: 2px dashed var(--accent);
  outline-offset: 6px;
}
.planned-term.can-drop.over-term {
  background: var(--accent-soft);
}
/* Shown only while dragging: it uses the space under the meter instead of adding its own. */
.drop-hint {
  display: block;
  margin-top: -16px;
  font-size: var(--text-sm);
  color: var(--muted);
  opacity: 0;
  visibility: hidden;
  transition:
    opacity 150ms var(--ease-out),
    visibility 0s 150ms;
}
.drop-hint[data-visible] {
  opacity: 1;
  visibility: visible;
  transition: opacity 150ms var(--ease-out);
}
@media (prefers-reduced-motion: reduce) {
  .drop-hint,
  .drop-hint[data-visible] {
    transition: none;
  }
}
.can-drop .drop-hint {
  color: var(--accent);
}
.planned-terms {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 256px), 1fr));
  gap: 28px 24px;
  margin-top: 28px;
}
.planned-term {
  min-width: 0;
  border-top: 1px solid var(--rule);
  padding-top: 14px;
}
.planned-term h4 {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  margin: 0 0 10px;
  font: 700 var(--text-lg)/var(--leading-tight) var(--font-title);
}
.planned-term h4 span {
  flex: none;
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}
.planned-term .ui-meter {
  margin-bottom: 16px;
}
.planned-term h4 b,
.term-outgoing > span {
  color: var(--accent);
}
.planned-term > ul {
  list-style: none;
  padding: 0;
}
.term-outgoing strong {
  color: var(--muted);
  text-decoration: line-through;
}
.term-incoming {
  border: 2px dashed var(--accent);
  padding: 12px;
  margin-bottom: 12px;
  color: var(--accent);
  border-radius: var(--radius-md);
  background: var(--surface);
}
@media (prefers-reduced-motion: no-preference) {
  .term-incoming {
    animation: note-arrive 180ms ease-out;
  }
  @keyframes note-arrive {
    from {
      opacity: 0;
      transform: translateY(4px);
    }
  }
}
.planned-term > p {
  color: var(--muted);
  font-size: var(--text-md);
}
.offering-evidence,
.planner-gaps ul {
  margin: 0;
  padding-left: 16px;
}
.planned-term > ul > li + li {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}
.planned-term strong {
  display: block;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.course-meta {
  display: block;
  margin-top: 2px;
  color: var(--muted);
  font-size: var(--text-xs);
  line-height: var(--leading-body);
}
.offering-evidence {
  margin: 4px 0 0 !important;
  font-size: var(--text-xs);
}
.offering-evidence a,
.planner-source a {
  color: var(--accent);
  text-underline-offset: 3px;
}
.planner-warnings {
  margin: 16px 0 0;
  padding: 14px 16px 14px 32px;
  border-radius: var(--radius-sm);
  background: var(--warning-soft);
  color: var(--warning);
  font-size: var(--text-sm);
  line-height: var(--leading-body);
}
.planner-warnings li + li {
  margin-top: 4px;
}
.planner-gaps {
  border-top: 1px solid var(--rule);
  margin-top: 20px;
  padding-top: 16px;
}
.planner-gaps :deep(.ui-disclosure-trigger) {
  width: fit-content;
  min-height: 44px;
  padding: 10px 0;
  font-weight: 700;
  cursor: pointer;
}
.planner-gaps ul {
  padding-bottom: 12px;
  color: var(--muted);
  font-size: var(--text-sm);
  line-height: var(--leading-body);
}
.planner-gaps li + li {
  margin-top: 8px;
}
.planner-source {
  margin: 24px 0 0;
  color: var(--muted);
  font-size: var(--text-sm);
}
@keyframes plan-reveal {
  from {
    opacity: 0.5;
  }
}
@media (max-width: 700px) {
  .move-toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-block: 16px;
    color: var(--muted);
  }
  .move-toolbar span {
    margin-inline-end: auto;
  }
  .planned-term li[draggable="true"] > strong {
    cursor: grab;
  }
  .planned-term li[draggable="true"] > strong::before {
    content: "⠿";
    color: var(--muted);
    margin-inline-end: 8px;
  }
  .planned-term.can-drop {
    outline: 2px dashed var(--accent);
    outline-offset: 6px;
  }
  .planned-term.can-drop.over-term {
    background: var(--accent-soft);
  }
  .drop-hint {
    display: block;
    font-size: var(--text-sm);
    color: var(--muted);
  }
  .can-drop .drop-hint {
    color: var(--accent);
  }
  .planned-terms {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 520px) {
  .planner-options .planner-field {
    flex: 1 1 120px;
  }
  .planner-options button {
    width: 100%;
  }
}
@media (prefers-reduced-motion: reduce) {
  .planner-result {
    animation: none;
  }
}

.semester-planner {
  max-width: 100%;
  /* The Agent sidebar narrows this column, so the form follows its own width. */
  container: planner / inline-size;
}
.semester-planner h2 {
  font-size: clamp(1.625rem, 2.4vw, 2rem);
  letter-spacing: -0.02em;
}
/* One quiet hairline row, like the graduation status line; the icon carries the state colour. */
.planner-stage {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-top: 16px;
  padding: 12px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  color: var(--ink);
}
/* The first step needs no notice box: its question sits right on top of the form. */
.planner-stage[data-plain] {
  padding: 0;
  border: 0;
}
.planner-stage[data-plain] svg {
  display: none;
}
.planner-stage svg {
  flex: none;
  width: 20px;
  height: 20px;
  margin-top: 4px;
  fill: none;
  stroke: var(--muted);
}
.planner-stage[data-stage="review"] svg {
  stroke: var(--warning);
}
.planner-stage[data-stage="saved"] svg {
  stroke: var(--success);
}
.planner-stage strong {
  font-size: var(--text-md);
}
.planner-stage p {
  margin: 4px 0 0;
  max-width: 65ch;
  line-height: var(--leading-body);
}
.planner-stage a {
  align-self: center;
  margin-left: auto;
  color: var(--success);
  font-weight: 700;
  white-space: nowrap;
}
.planner-default-term {
  grid-column: 3;
  grid-row: 2;
  margin: 0;
  color: var(--muted);
  font-size: var(--text-sm);
  font-weight: 400;
}
.planner-cohort-note {
  margin: 16px 0 0;
  color: var(--warning);
}
.planner-cohort-note a {
  color: var(--accent);
  font-weight: 700;
}
.planner-selected-outcomes {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--rule);
}
.planner-selected-outcomes h4 {
  margin: 0 0 8px;
}
.planner-selected-outcomes ul {
  display: grid;
  gap: 8px;
  margin: 0;
  padding-left: 20px;
}
.planner-selected-outcomes li strong {
  margin-right: 10px;
}
.planner-selected-scheduled {
  color: var(--success);
}
.planner-selected-unarranged {
  color: var(--warning);
}
.planner-selected-outcomes p {
  margin: 12px 0 8px;
  color: var(--muted);
}
.planner-stage-enter-active {
  transition: opacity 160ms var(--ease-out);
}
.planner-stage-enter-from {
  opacity: 0.55;
}
/* The old status leaves at once, so the two never stack and the new one isn't held back. */
.planner-stage-leave-active {
  display: none;
}
.planner-options {
  padding: 16px 24px;
  margin-top: 16px;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  gap: 8px 16px;
}
@container planner (max-width: 780px) {
  .planner-options {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .planner-default-term {
    grid-column: 1 / -1;
    grid-row: auto;
  }
}
.semester-planner button {
  min-height: var(--control-height);
  padding: var(--control-padding-block) var(--control-padding-inline);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  cursor: pointer;
  transition:
    background var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out),
    scale 160ms var(--ease-out);
}
@media (hover: hover) and (pointer: fine) {
  .semester-planner button:not(:disabled):not([data-variant="primary"]):hover {
    background: var(--accent-soft);
    border-color: var(--accent);
  }
}
.semester-planner button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.saved-plans li {
  margin: 0;
  padding: 12px 0;
  border-bottom: 1px solid var(--rule);
  justify-content: space-between;
}
/* Saved plans often share a name, so each row shows when it was saved. */
.saved-plans ul:has([data-variant="row"]) li {
  padding: 4px 0;
}
.saved-plans [data-variant="row"]:not(#v) {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 2px 16px;
  width: 100%;
  min-height: 44px;
  white-space: normal;
  text-align: start;
}
.saved-plans [data-variant="row"] strong {
  font-weight: 700;
  overflow-wrap: anywhere;
}
.saved-plans [data-variant="row"] em {
  margin-inline-end: 8px;
  color: var(--warning);
  font-style: normal;
}
.saved-plans [data-variant="row"][aria-current="true"]:not(#v) {
  background: var(--accent-soft);
}
@media (hover: hover) and (pointer: fine) {
  .saved-plans [data-variant="row"]:not(#v):not([aria-current]):hover {
    background: var(--surface);
  }
}
.plan-diff {
  padding: 20px;
  border: 1px solid var(--warning);
  border-radius: var(--radius-md);
  background: var(--warning-soft);
}
.plan-diff h3,
.plan-diff p,
.plan-diff li {
  color: var(--warning);
}
.plan-diff ul {
  margin: 12px 0;
}
.plan-diff li {
  border-color: var(--warning);
}
.plan-diff > button {
  margin-top: 16px;
}
.planner-result > .planner-privacy[role="status"] {
  padding: 12px 16px;
  color: var(--success);
  background: var(--success-soft);
  border-radius: var(--radius-sm);
}
.offering-disclosure > :deep(.ui-disclosure-trigger) {
  min-height: 36px;
  width: fit-content;
  padding: 4px 0;
  font-size: var(--text-xs);
  color: var(--muted);
  cursor: pointer;
}
.offering-disclosure[data-open] > :deep(.ui-disclosure-trigger) {
  color: var(--ink);
}
.offering-disclosure .offering-evidence {
  margin-top: 4px;
}
@media (max-width: 600px) {
  .planner-options {
    padding: 16px;
  }
  .planner-options .planner-field {
    flex: 1 1 120px;
    width: auto;
  }
  .planner-options button {
    width: 100%;
  }
  .saved-plans li {
    align-items: flex-start;
    flex-direction: column;
    gap: 4px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .semester-planner button {
    transition: none;
  }
  .planner-stage-enter-active,
  .planner-stage-leave-active {
    transition: none;
  }
}

.planner-result-summary {
  font-variant-numeric: tabular-nums;
}
.planner-result > h3,
.semester-planner > .saved-plans > h3 {
  letter-spacing: 0;
}
.planner-stage > div {
  min-width: 0;
}
@media (max-width: 600px) {
  .planner-stage {
    flex-wrap: wrap;
    padding: 12px 16px;
  }
  .planner-stage > div {
    flex: 1 1 200px;
  }
  .planner-stage a {
    margin-left: 32px;
    white-space: normal;
  }
}
.plan-steps {
  display: flex;
  list-style: decimal inside;
  padding: 0;
  margin: 0 0 16px;
  gap: 4px;
  color: var(--muted);
  font-size: var(--text-sm);
}
.plan-steps li {
  flex: 1;
  padding: 8px 0;
  border-bottom: 2px solid var(--rule);
}
.plan-steps [aria-current] {
  color: var(--accent);
  font-weight: 700;
  border-color: currentColor;
}
</style>
