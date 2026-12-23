import { icons } from "./icons";
import type { AgentRouteChoice, AgentRouteResponse } from "./types";

export type Intent = AgentRouteChoice["intent"];

/** What is known when the chat opens a page. */
export interface Arrival {
  /** The request named a course. */
  course: boolean;
  /** Title of the course selected on the course page. */
  selected?: string;
  /** Courses the request named, and whether their comparison starts by itself. */
  compared: number;
  comparable: boolean;
  /** The chat already has the advisor's reply; `found` is how many courses came with it. */
  answered: boolean;
  found?: number;
}

type ForMode<T> = { user: T; dev: T };

/** One page the chat can open. User mode carries on by itself; Dev fills in the page and waits. */
export interface Destination {
  icon: string;
  /** What the chat says as the page opens by itself. */
  opening(route: AgentRouteResponse): string;
  /** What the page says about what happens next. */
  next: ForMode<(arrival: Arrival) => string>;
  /** What gets the focus: the first of these on the page. */
  focus: ForMode<string[]>;
  hash?: string;
  /** Whether the result is written in the chat, so a phone keeps the chat open. */
  resultInChat(arrival: Arrival): boolean;
  /** Loads the page's own parts, so there is something to focus. */
  load?(): Promise<unknown>;
}

const recordsNote = () => "可在此查看本機修課紀錄與已整理規則的對照。";
const comparisonHeading = "#course-comparison-heading";

export const destinations: Record<Intent, Destination> = {
  course_question: {
    icon: icons.bookOpen,
    opening: (route) =>
      route.course
        ? `正在查「${route.course.title}」的課綱，找到答案會寫在這裡。`
        : "想問哪一門課？在課程頁選好後，我就依課綱回答。",
    next: {
      user: ({ course, selected }) =>
        course
          ? "正在依課綱回答。"
          : selected
            ? `確認要用「${selected}」回答後，按下方按鈕。`
            : "請選擇一門課，再按「回答剛才的問題」。",
      dev: () => "問題已帶入課程問題欄，檢查課程與內容後再送出。",
    },
    focus: { user: ["#qa-heading"], dev: ["#question"] },
    resultInChat: ({ course }) => course,
  },
  course_compare: {
    icon: icons.columns,
    opening: ({ courses }) =>
      (courses?.length ?? 0) >= 2
        ? `課程頁會並排「${courses!.map((course) => course.title).join("」「")}」的課綱。`
        : "在課程頁選 2–4 門課，就能並排比較。",
    next: {
      user: ({ compared, comparable }) =>
        !compared
          ? "請選擇要比較的課程。"
          : comparable
            ? "比較結果在下方。"
            : "已預選需求中提到的課程，請確認比較清單。",
      dev: ({ compared }) =>
        compared ? "已預選需求中提到的課程，請確認後按「建立課程比較」。" : "請選擇要比較的課程。",
    },
    focus: { user: [comparisonHeading], dev: [comparisonHeading] },
    hash: comparisonHeading,
    resultInChat: () => false,
    load: () => import("./components/CourseComparison.vue"),
  },
  graduation_progress: {
    icon: icons.graduationCap,
    opening: () => "",
    next: { user: recordsNote, dev: recordsNote },
    focus: { user: ["#graduation-heading"], dev: ["#graduation-heading"] },
    resultInChat: () => true,
  },
  semester_plan: {
    icon: icons.calendar,
    opening: () => "已開啟修課計畫，還缺的條件會在頁面上問你。",
    next: {
      user: () => "正在查詢；需要條件時會在下方詢問。",
      dev: () => "問題已帶入規劃欄，檢查內容後再查詢。",
    },
    focus: { user: ["#planning-assistant-heading"], dev: ["#planning-question"] },
    resultInChat: () => false,
    load: () =>
      Promise.all([
        import("./components/SemesterPlanner.vue"),
        import("./components/PlanningAssistant.vue"),
      ]),
  },
  interest_exploration: {
    icon: icons.compass,
    opening: () => "正在用課綱找相關課程，結果會列在頁面上。",
    next: {
      user: ({ found }) =>
        found === 0 ? "這輪先整理方向，還沒有列出課程。" : "候選課程會列在下方。",
      dev: () => "問題已帶入探索欄，檢查內容後再搜尋。",
    },
    focus: {
      user: ["#advisor-areas-heading", "#advisor-result-heading"],
      dev: ["#exploration-text"],
    },
    resultInChat: ({ answered }) => answered,
  },
};
