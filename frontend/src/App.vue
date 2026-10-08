<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { storeToRefs } from "pinia";
import { askQuestion } from "./api";
import { summarizeUserGeneration } from "./answerPresentation";
import { useCatalogStore } from "./stores/catalog";
import { useDraftStore } from "./stores/draft";
import { useDisplayModeStore } from "./stores/displayMode";
import type { AskResponse, RetrievalCandidate, ToolTrace } from "./types";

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
    title: "課程探索",
    description: "先了解課程會學什麼，再比較它是否適合自己的修課方向。",
  },
  overview: {
    title: "總覽",
    description: "把學習進度與下一步，放在同一個地方。",
    development: "這裡將整理你的修課計畫、畢業進度與待確認事項，讓你一眼看見接下來要做的事。",
  },
  plan: {
    title: "修課計畫",
    description: "整理預計修課的學期與備註，保存為規劃草稿。",
  },
  graduation: {
    title: "畢業進度",
    description: "對照入學年度的要求，確認還有哪些門檻。",
    development:
      "這裡將對照畢業要求與已修課程，整理學分、學程與各項門檻。需要先完成資料匯入及規則核對。",
  },
  advisor: {
    title: "方向探索",
    description: "從興趣與想培養的能力，找到值得探索的課程。",
    development: "這裡將協助你釐清興趣、想培養的能力與未來方向，再把這些想法連結到可能的修課選擇。",
  },
  sources: {
    title: "資料來源",
    description: "確認課程與規劃資訊從哪裡來，以及適用的範圍。",
    development: "這裡將集中顯示官方課綱、畢業要求與開課紀錄的來源、版本及更新狀態。",
  },
} as const;
type Page = keyof typeof pages;

const currentPage = ref<Page>("courses");
const menuOpen = ref(false);
const isMobile = ref(false);
const theme = ref<"light" | "dark">("light");
const question = ref("");
const mode = ref("offline");
const asking = ref(false);
const askError = ref("");
const answerData = ref<AskResponse | null>(null);
const copyFeedback = ref("");
const draftNotice = ref("");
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
const developmentText = computed(() =>
  "development" in pageInfo.value ? pageInfo.value.development : "",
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
const pageBadge = computed(() =>
  loading.value ? "載入課程中" : `目前收錄 ${courses.value.length} 門課`,
);
const selectedSourceUrl = computed(() => selectedCourse.value?.url || "#");
const canAsk = computed(() =>
  Boolean(selectedCourse.value && question.value.trim() && !asking.value),
);
const toolTrace = computed<ToolTrace | null>(() => answerData.value?.tool_use?.trace || null);
const answerBlocks = computed(() => parseAnswer(answerData.value?.answer || ""));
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
  const provider = generation.mode === "gemini_enterprise" ? "Gemini · Google Cloud" : "證據摘要";
  return `生成：${provider}${generation.model ? ` · ${generation.model}` : ""} · LLM ${generation.llm_actually_called ? "已呼叫" : "未呼叫"}${generation.fact_coverage ? ` · 事實覆蓋 ${generation.fact_coverage}` : ""}${tokens}`;
});
const userGenerationSummary = computed(() => summarizeUserGeneration(answerData.value));
const userDraftToolStatus = computed(() => {
  if (draftToolCallState.value === "running") return "正在保存草稿…";
  if (draftToolCallState.value === "success") return "草稿已保存。";
  if (draftToolCallState.value === "error") return "草稿保存未完成，請查看下方訊息。";
  return "";
});

function setPage(page: Page) {
  window.location.hash = page;
  closeNavigation();
}

function syncPage() {
  const requested = window.location.hash.slice(1) as Page;
  currentPage.value = Object.hasOwn(pages, requested) ? requested : "courses";
  if (requested !== currentPage.value) history.replaceState(null, "", "#courses");
  document.title = `${pageInfo.value.title}｜NUTN 資工系課程理解與畢業規劃 Agent`;
}

function closeNavigation(restoreFocus = false) {
  menuOpen.value = false;
  if (restoreFocus) document.querySelector<HTMLButtonElement>("#menu-toggle")?.focus();
}

function onMenuToggle() {
  menuOpen.value = !menuOpen.value;
}

function syncTheme(nextTheme: "light" | "dark") {
  theme.value = nextTheme;
  document.documentElement.dataset.theme = nextTheme;
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", nextTheme === "dark" ? "#191817" : "#f6eddd");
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
  catalog.select(courseId);
}

function fillExample(value: string) {
  question.value = value;
  answerData.value = null;
  askError.value = "";
  copyFeedback.value = "";
  requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>("#question")?.focus());
}

function renderTrace(value: unknown) {
  return JSON.stringify(value, null, 2);
}

function submitPlan() {
  void draft.save();
}

function retryQuestion() {
  if (answerData.value?.status === "generation_failed") void submitQuestion();
  else {
    const input = document.querySelector<HTMLTextAreaElement>("#question");
    input?.focus();
    input?.select();
  }
}

async function copyAnswer() {
  if (!answerData.value?.answer) return;
  try {
    const sources = (answerData.value.retrieval?.citations || [])
      .map((citation) => `${citation.locator}：${citation.url}`)
      .join("\n");
    await navigator.clipboard.writeText(`${answerData.value.answer}\n\n${sources}`.trim());
    copyFeedback.value = "已複製回答與來源";
  } catch {
    copyFeedback.value = "無法存取剪貼簿，請選取回答文字複製。";
  }
}

function syncPlanTrace(event: Event) {
  const target = event.currentTarget;
  if (target instanceof HTMLDetailsElement) draft.setTraceOpen(target.open);
}

async function submitQuestion() {
  if (!canAsk.value || !selectedCourse.value) return;
  asking.value = true;
  askError.value = "";
  answerData.value = null;
  copyFeedback.value = "";
  try {
    answerData.value = await askQuestion(
      question.value.trim(),
      mode.value,
      selectedCourse.value.course_id,
    );
  } catch (cause) {
    askError.value =
      cause instanceof Error
        ? `連線或服務錯誤：${cause.message}。請確認本機服務正在執行。`
        : "目前無法連線到服務。";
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
    draftNotice.value = "已恢復上次的問題與課程選取。按下「送出查詢」取得回答；目前未啟用 Gemini。";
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
    draftNotice.value = "瀏覽器無法保存這個分頁的草稿；重整後需要重新輸入。";
  }
}

function clearCourseDraft() {
  question.value = "";
  selectedCourseId.value = null;
  answerData.value = null;
  askError.value = "";
  draftNotice.value = "";
  try {
    sessionStorage.removeItem("nutn-course-draft-v1");
  } catch {
    /* Storage may be unavailable. */
  }
  requestAnimationFrame(() =>
    document.querySelector<HTMLInputElement>('input[name="course"]')?.focus(),
  );
}

watch([question, selectedCourseId], saveCourseDraft);
watch(selectedCourseId, () => {
  answerData.value = null;
  askError.value = "";
  copyFeedback.value = "";
});

onMounted(async () => {
  mediaQuery = window.matchMedia("(max-width: 960px)");
  isMobile.value = mediaQuery.matches;
  mediaQuery.addEventListener("change", (event) => {
    isMobile.value = event.matches;
    if (!event.matches) closeNavigation();
  });
  const savedTheme = localStorage.getItem("nutn-color-theme");
  const systemTheme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  syncTheme(savedTheme === "dark" || savedTheme === "light" ? savedTheme : systemTheme);
  window.addEventListener("hashchange", syncPage);
  syncPage();
  await catalog.load();
  restoreDraft();
});

onUnmounted(() => {
  window.removeEventListener("hashchange", syncPage);
});
</script>

<template>
  <a class="skip" href="#main-content">跳到主要內容</a>
  <button
    v-if="isMobile"
    class="nav-backdrop"
    type="button"
    aria-label="關閉導覽"
    :hidden="!menuOpen"
    @click="closeNavigation(true)"
  ></button>
  <aside class="sidebar" :class="{ 'is-open': menuOpen }" aria-label="主要導覽">
    <a
      class="brand"
      href="#courses"
      aria-label="NUTN 資工系課程理解與畢業規劃 Agent"
      @click="setPage('courses')"
      ><strong>NUTN</strong><span>課程理解<br />與畢業規劃</span></a
    >
    <nav class="navigation" aria-label="已開放功能">
      <a
        href="#courses"
        data-page="courses"
        :aria-current="currentPage === 'courses' ? 'page' : undefined"
        @click="setPage('courses')"
        ><svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 5c4-2 7-2 9 0 2-2 5-2 9 0v15c-4-2-7-2-9 0-2 0-5-2-9 0zM12 5v15" /></svg
        ><span>課程探索</span
        ><svg class="nav-arrow" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 12h14m-5-5l5 5-5 5" /></svg
      ></a>
      <a
        href="#plan"
        data-page="plan"
        :aria-current="currentPage === 'plan' ? 'page' : undefined"
        @click="setPage('plan')"
        ><svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 5h18v16H3zM7 3v4m10-4v4M3 10h18m-13 4h3m3 0h3m-9 4h3" /></svg
        ><span>修課計畫</span><small>可保存草稿</small></a
      >
    </nav>
    <nav class="navigation future-navigation" aria-label="開發中功能">
      <a
        v-for="(info, key) in pages"
        v-show="key !== 'courses' && key !== 'plan'"
        :key="key"
        :href="`#${key}`"
        :data-page="key"
        :aria-current="currentPage === key ? 'page' : undefined"
        @click="setPage(key)"
        ><svg viewBox="0 0 24 24" aria-hidden="true">
          <path v-if="key === 'overview'" d="M3 20V8l9-5 9 5v12h-6v-7H9v7zM7 10h.01M17 10h.01" />
          <path
            v-else-if="key === 'graduation'"
            d="m2 9 10-5 10 5-10 5zM6 11v6c3 3 9 3 12 0v-6M22 9v7"
          />
          <path
            v-else-if="key === 'advisor'"
            d="M12 3a9 9 0 1 0 9 9M15.5 8.5l-2.2 4.8-4.8 2.2 2.2-4.8z"
          />
          <path
            v-else
            d="M4 5c0-2 16-2 16 0v14c0 2-16 2-16 0zm0 0c0 2 16 2 16 0M4 12c0 2 16 2 16 0"
          /></svg
        ><span>{{ info.title }}</span
        ><small>開發中</small></a
      >
    </nav>
    <div class="sidebar-ornament" aria-hidden="true">
      <span></span
      ><svg viewBox="0 0 40 24">
        <path
          d="M20 12c-4-8-9-8-9-3 0 3 5 4 9 3Zm0 0c4-8 9-8 9-3 0 3-5 4-9 3ZM20 12c-4 8-9 8-9 3 0-3 5-4 9-3Zm0 0c4 8 9 8 9 3 0-3-5-4-9-3ZM2 12h8m20 0h8M20 2v3m0 14v3"
        /></svg
      ><span></span>
    </div>
    <div class="sidebar-footer"><strong>國立臺南大學</strong><span>資訊工程學系</span></div>
  </aside>

  <div class="app-layout">
    <header class="topbar">
      <div class="topbar-left">
        <button
          id="menu-toggle"
          class="icon-button menu-toggle"
          type="button"
          aria-label="開啟導覽"
          aria-controls="sidebar"
          :aria-expanded="menuOpen"
          @click="onMenuToggle"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
        </button>
        <span class="breadcrumb"
          ><span class="breadcrumb-root">課程理解與畢業規劃</span
          ><span class="breadcrumb-separator" aria-hidden="true">/</span
          ><strong>{{ pageInfo.title }}</strong></span
        >
      </div>
      <div class="topbar-actions">
        <button
          class="display-mode-toggle"
          type="button"
          :aria-pressed="developerMode"
          @click="displayMode.toggle"
        >
          開發展示
        </button>
        <button
          class="theme-switch"
          type="button"
          role="switch"
          :aria-checked="theme === 'dark'"
          :aria-label="theme === 'dark' ? '淺色模式' : '深色模式'"
          @click="toggleTheme"
        >
          <svg class="theme-sun" viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="4" />
            <path
              d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"
            /></svg
          ><svg class="theme-moon" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M20 15.5A9 9 0 0 1 8.5 4 9 9 0 1 0 20 15.5Z" />
          </svg>
        </button>
      </div>
    </header>

    <main id="main-content" tabindex="-1">
      <div class="page-heading">
        <div>
          <h1>{{ pageInfo.title }}</h1>
          <p>{{ pageInfo.description }}</p>
        </div>
        <span v-if="currentPage === 'courses'" class="page-badge">{{ pageBadge }}</span>
      </div>
      <p v-if="developerMode" class="display-mode-note">
        開發展示只顯示目前頁面最近一次操作的細節；重新整理後，這些紀錄會清除。
      </p>

      <section
        v-if="currentPage === 'courses'"
        id="courses-page"
        class="courses-page"
        :class="{ 'has-selection': selectedCourse }"
        aria-label="課程探索"
      >
        <fieldset class="course-picker">
          <legend>選擇一門課，開始了解</legend>
          <div class="course-grid">
            <label v-for="course in courses" :key="course.course_id" class="course-card"
              ><input
                class="sr-only"
                type="radio"
                name="course"
                :value="course.course_id"
                :checked="selectedCourseId === course.course_id"
                aria-controls="course-workspace"
                @change="selectCourse(course.course_id)"
              /><svg class="course-icon" viewBox="0 0 32 32" aria-hidden="true">
                <path
                  v-if="course.course_id === 'computer-graphics'"
                  d="m16 3 12 7v12l-12 7L4 22V10Zm0 14L4 10m12 7 12-7M16 17v12M4 22l12-7 12 7M16 3v12"
                />
                <path
                  v-else-if="course.course_id === 'data-structures'"
                  d="M16 4v24M5 10h22M5 22h22M5 4h22v24H5z"
                />
                <path
                  v-else-if="course.course_id === 'operating-systems'"
                  d="M5 6h22v15H5zM11 27h10M16 21v6M10 11h.01M15 11h.01M20 11h.01"
                />
                <path v-else d="M6 25 13 17l5 4 8-12M6 7h.01M6 25h.01M26 9h.01" /></svg
              ><span class="course-card-body"
                ><strong>{{ course.title }}</strong
                ><span class="course-en" lang="en">{{ course.title_en }}</span
                ><span class="course-card-meta"
                  >{{ course.category }} · {{ course.credits }} 學分</span
                ><span class="course-card-term"
                  >課綱學期 {{ course.term.replace("-", "–") }}</span
                ></span
              ></label
            >
          </div>
        </fieldset>
        <p v-if="!selectedCourse" class="selection-hint">
          選取課程後，即可套用預設問題或自行提問。
        </p>
        <p v-if="loading" class="selection-hint" role="status">正在載入課程資料…</p>
        <p v-else-if="error" class="selection-hint query-error" role="alert">
          {{ error }} 請確認本機服務正在執行。
        </p>
        <div v-if="draftNotice" class="draft-notice">
          <p>{{ draftNotice }}</p>
          <button class="secondary-button" type="button" @click="clearCourseDraft">
            清除問題與選課
          </button>
        </div>

        <div v-if="selectedCourse" id="course-workspace" class="course-workspace">
          <section class="qa-panel" aria-labelledby="qa-heading">
            <div class="qa-header">
              <div>
                <h2 id="qa-heading">詢問{{ selectedCourse.title }}</h2>
                <p>選一個問題帶入下方，或輸入你想了解的內容。</p>
              </div>
              <a
                class="source-button"
                :href="selectedSourceUrl"
                target="_blank"
                rel="noopener noreferrer"
                >官方課綱<span class="sr-only">（另開分頁）</span></a
              >
            </div>
            <div class="example-section">
              <div id="examples">
                <button
                  v-for="example in courseExamples"
                  :key="example"
                  type="button"
                  :aria-label="example"
                  :title="example"
                  :disabled="asking"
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
                </button>
              </div>
            </div>
            <form id="ask-form" @submit.prevent="submitQuestion">
              <div class="composer">
                <label for="question">你的問題</label
                ><textarea
                  id="question"
                  v-model="question"
                  maxlength="500"
                  rows="3"
                  placeholder="例如：這門課會學到什麼？期末能做出什麼？"
                  aria-describedby="question-help query-status"
                  required
                  :disabled="asking"
                  @keydown="handleQuestionKeydown"
                ></textarea>
              </div>
              <div class="composer-tools">
                <fieldset class="mode-toggle" :disabled="asking">
                  <legend class="sr-only">回答方式</legend>
                  <label
                    ><input v-model="mode" class="sr-only" type="radio" value="offline" /><span
                      >不使用 Gemini</span
                    ></label
                  ><label
                    ><input
                      v-model="mode"
                      class="sr-only"
                      type="radio"
                      value="gemini_enterprise"
                    /><span>使用 Gemini</span></label
                  >
                </fieldset>
                <span class="character-count">{{ question.length }} / 500</span
                ><button id="submit" type="submit" :disabled="!canAsk">
                  {{ asking ? "正在查找…" : "送出查詢" }}
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M5 12h14m-5-5l5 5-5 5" />
                  </svg>
                </button>
              </div>
              <span id="query-status" class="sr-only" role="status" aria-live="polite">{{
                asking ? "正在呼叫 read_course_data，再進行 RAG 檢索。" : ""
              }}</span>
            </form>
            <p id="mode-help" class="composer-note mode-help">
              {{
                mode === "gemini_enterprise"
                  ? "使用 Gemini：根據課綱證據整理回答，會使用已設定的 Google Cloud 專案額度。"
                  : "不使用 Gemini：直接列出課綱證據摘要，不消耗模型額度。"
              }}
            </p>
            <p id="question-help" class="composer-note">
              Ctrl / ⌘ + Enter 送出。課綱未記載的內容會標示證據不足。
            </p>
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
              </div>
              <div v-else-if="!answerData" class="empty">
                <h3>尚未查詢</h3>
                <p>送出後，查詢結果會顯示在這裡。</p>
              </div>
              <div v-else class="answer-panel">
                <p
                  v-if="answerData.reason && (answerData.status !== 'answered' || developerMode)"
                  class="hint"
                >
                  {{ answerData.reason }}
                </p>
                <div v-if="answerData.answer" class="answer">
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
                <p v-else class="query-error">
                  {{
                    developerMode
                      ? "這次查詢未能取得答案，請查看檢索證據或修改問題。"
                      : "這次查詢未能取得答案，請重試或修改問題。"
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
                    <button
                      v-for="suggestion in recoverySuggestions"
                      :key="suggestion.aspect"
                      class="secondary-button"
                      type="button"
                      @click="fillExample(suggestion.question)"
                    >
                      {{ suggestion.label }}
                    </button>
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
                  <template v-if="answerData.answer">
                    <button class="secondary-button" type="button" @click="copyAnswer">
                      複製回答
                    </button>
                    <span class="copy-feedback" role="status">{{ copyFeedback }}</span>
                  </template>
                  <button v-else class="secondary-button" type="button" @click="retryQuestion">
                    {{ answerData.status === "generation_failed" ? "重試這個問題" : "修改問題" }}
                  </button>
                </div>
                <p
                  v-if="answerData.tool_use"
                  class="tool-call-status"
                  :data-state="answerData.tool_use.status === 'tool_executed' ? 'success' : 'error'"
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
                <details v-if="developerMode && answerData.retrieval" class="inspector">
                  <summary>
                    <span
                      >檢索證據<small>{{ answerData.retrieval.index_version }}</small></span
                    >
                    <span class="inspector-summary"
                      >證據覆蓋 {{ answerData.retrieval.covered }} /
                      {{ answerData.retrieval.total }}</span
                    >
                  </summary>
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
                        {{ answerData.retrieval.aspect_evidence?.[aspect]?.join(", ") || "缺證據" }}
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
                              <details>
                                <summary>查看證據摘要</summary>
                                <p>{{ candidate.text }}</p>
                              </details>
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
                </details>
                <section
                  v-if="developerMode && answerData.tool_use"
                  class="tool-evidence rag-tool-evidence"
                >
                  <div class="tool-evidence-header">
                    <div>
                      <h3>課程資料讀取紀錄</h3>
                      <p>
                        查詢時先透過 <code>read_course_data</code> 讀取課程資料，再查找課綱證據。
                      </p>
                    </div>
                  </div>
                  <details v-if="toolTrace" class="tool-trace">
                    <summary>查看讀取工具的執行細節</summary>
                    <pre class="tool-trace-code">{{ renderTrace(toolTrace) }}</pre>
                  </details>
                </section>
              </div>
            </div>
          </section>
        </div>
      </section>

      <section v-else-if="currentPage === 'plan'" class="plan-page" aria-labelledby="plan-heading">
        <section class="qa-panel" aria-labelledby="plan-heading">
          <div class="qa-header">
            <div>
              <h2 id="plan-heading">保存修課規劃草稿</h2>
              <p>這只會保存規劃筆記，不會送出選課或修改校務資料。</p>
            </div>
            <a class="source-button" href="#courses" @click="setPage('courses')">回到課程探索</a>
          </div>
          <form class="plan-form" @submit.prevent="submitPlan">
            <p>
              規劃課程：<strong>{{ draftCourse?.title || draft.courseId }}</strong>
            </p>
            <label for="plan-semester">規劃學期</label>
            <input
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
              格式為民國學年度－學期：116-1 表示 116 學年度第 1 學期，116-2 為第 2 學期。
            </p>
            <label for="plan-note">規劃備註（選填）</label>
            <textarea
              id="plan-note"
              v-model="planNote"
              name="plan-note"
              maxlength="1000"
              rows="4"
              placeholder="例如：先閱讀課綱，再評估是否安排這門課。"
              :disabled="savingDraft"
            ></textarea>
            <button type="submit" :disabled="!canSaveDraft">
              {{ savingDraft ? "正在保存…" : "保存草稿" }}
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14m-5-5l5 5-5 5" /></svg>
            </button>
            <p class="composer-note" role="status" aria-live="polite">{{ draftResultMessage }}</p>
          </form>
          <section class="plan-summary" aria-labelledby="draft-summary-heading">
            <h3 id="draft-summary-heading">
              {{ savedDraft ? "本次最近保存的草稿" : "草稿預覽" }}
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
                  ? "已保存至本機。此處只顯示本次操作最近保存的一筆，重新整理後不會載入草稿紀錄。"
                  : "尚未保存。確認規劃學期後，按「保存草稿」；備註可留空。"
              }}
            </p>
            <p class="composer-note">目前草稿功能僅支援上方課程。規劃學期不代表已確認開課。</p>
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
                <details
                  v-if="draftToolTrace"
                  class="tool-trace"
                  :open="draftTraceOpen"
                  @toggle="syncPlanTrace"
                >
                  <summary>查看保存工具的執行細節</summary>
                  <pre class="tool-trace-code">{{ renderTrace(draftToolTrace) }}</pre>
                </details>
              </article>
            </div>
          </section>
        </section>
      </section>

      <section v-else class="development-page" aria-labelledby="development-title">
        <div class="development-box">
          <span class="development-status">開發中</span>
          <h2 id="development-title">{{ pageInfo.title }}正在開發中</h2>
          <p>{{ developmentText }}</p>
          <a href="#courses" class="primary-link" @click="setPage('courses')"
            >返回課程探索
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" /></svg
          ></a>
          <p class="development-footnote">目前可使用課程探索與修課計畫中的草稿保存。</p>
        </div>
      </section>
      <footer class="page-footer">
        <span>NUTN 資工系課程理解與畢業規劃 Agent</span><span>選擇之前，先理解。</span>
      </footer>
    </main>
  </div>
</template>
