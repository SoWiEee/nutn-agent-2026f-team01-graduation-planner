import { coursePlacement, namedPlanCourse, planReply, type PlanView } from "./planReply";
import type { AgentRouteResponse } from "./types";

export type Schedulable = { course_id: string; title: string; taken?: string };
type Titled = { title: string };
type Blocked = { title: string; reason: string };

/** What the chat says next, with courses to pick from or one course to preview. */
export type ScheduleDecision = { text: string; options?: Schedulable[]; preview?: Schedulable };

export type ScheduleRequest = {
  text: string;
  route: AgentRouteResponse;
  gemini: boolean;
  developerMode: boolean;
  /** What 「幫我排進去」 can mean: the last suggestions, plus a course asked about since then. */
  suggested: Schedulable[];
  discussed?: Schedulable;
  /** Courses of the last recommendation, and the ones left out because they were already taken. */
  recent: Titled[];
  blocked: Blocked[];
  /** Recommended courses this message pointed at when it was sent. */
  references: Schedulable[];
  catalog: Titled[];
  view: () => PlanView | null;
};

// 「剛剛推薦的」「這兩門」「第二門」 point at something said earlier.
const POINTS_BACK =
  /剛剛|剛才|推薦的|[這那](?:一|幾|兩|三|些)?[門堂些]|第[一二三四五六七八九十\d]+(?:門|堂|個(?!學期))|\b(?:schedule|add|put|take) (?:it|them|this|that)\b/i;
// 「那就排進下學期」 leaves the course out, but 「把課排到畢業」 and 「剩下的必修排進去」 ask for a whole plan.
const LEAVES_COURSE_OUT = /試排|[排放加]進|排入|[排放]到/;
const ASKS_FOR_PLAN = /課(?!計畫|表)|必修|選修|學分|畢業|一路|到大[一二三四]/;
const meansEarlier = (text: string) =>
  POINTS_BACK.test(text) || (LEAVES_COURSE_OUT.test(text) && !ASKS_FOR_PLAN.test(text));

const names = (text: string, courses: Titled[]) =>
  courses.some((course) => text.includes(course.title));

/** Resolves only the last recommendation list. Never infers an ID from generated prose. */
export function recommendedIn<T extends Schedulable>(
  text: string,
  recent: T[],
  catalog: Titled[],
): T[] {
  const named = recent.filter((item) => text.includes(item.title));
  if (named.length) return named;
  if (names(text, catalog)) return [];
  const ordinal = text.match(/第([一二三四五1-5])(?:門|個|堂)/u)?.[1];
  if (ordinal) {
    const index = Number(ordinal) || "一二三四五".indexOf(ordinal) + 1;
    return recent.slice(index - 1, index);
  }
  return meansEarlier(text) ? recent : [];
}

/** One course when the request is clear, several when the student has to pick, none when it fits nothing. */
function coursesMeant(
  text: string,
  suggested: Schedulable[],
  discussed: Schedulable | undefined,
  guess: Schedulable | null,
): Schedulable[] {
  const named = suggested.filter((item) => text.includes(item.title));
  if (named.length) return named;
  const ordinal = text.match(/第([一二三四五六七八九十\d]+)(?:門|堂|個(?!學期))/u)?.[1];
  if (ordinal) {
    const index = Number(ordinal) || "一二三四五六七八九十".indexOf(ordinal) + 1;
    return index ? suggested.slice(index - 1, index) : [];
  }
  if (discussed && /[這那](?:一)?[門堂個]|它|\b(?:it|this|that)\b/i.test(text)) return [discussed];
  const options = [
    ...suggested,
    ...(discussed ? [discussed] : []),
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
export function scheduleCourse(course: Schedulable, blocked: Blocked[]): ScheduleDecision {
  const taken = course.taken ?? blocked.find((item) => item.title === course.title)?.reason;
  return taken
    ? { text: `${takenText(course.title, taken)}想找其他選修，還是先試做一個作品？` }
    : {
        text: `試排「${course.title}」，先核對修課紀錄與歷年開課。預覽不會保存，確認後可在修課計畫保存。`,
        preview: course,
      };
}

/** Which course a planning request is about, or null when it asks for a whole plan. */
export function decideSchedule(request: ScheduleRequest): ScheduleDecision | null {
  const { text, route, gemini, developerMode, suggested, discussed, recent, blocked } = request;
  const { references, catalog } = request;
  if (route.choice?.intent !== "semester_plan") return null;
  // The router either picked a course from the conversation or left it open: settle it here.
  const guess: Schedulable | null = route.course ?? null;
  const unsettled = guess
    ? route.course_basis === "context"
    : gemini &&
      (suggested.length > 0 || !!discussed) &&
      meansEarlier(text) &&
      !names(text, [...catalog, ...blocked]);
  const possible = unsettled ? coursesMeant(text, suggested, discussed, guess) : [];
  // With other courses to choose from, one already taken is explained instead of offered.
  const open = possible.filter((course) => !course.taken);
  const taken = open.length ? possible.filter((course) => course.taken) : [];
  const candidates = open.length ? open : possible;
  const course = unsettled ? (candidates.length === 1 ? candidates[0]! : null) : guess;
  if (!developerMode) {
    // Already in the plan on screen: say where it is instead of previewing it again.
    const view = request.view();
    const placed = candidates.length < 2 && view && namedPlanCourse(course?.title ?? text, view);
    const reply = planReply(text, view) ?? (placed ? coursePlacement(placed, view) : null);
    if (reply) return { text: reply };
  }
  if (unsettled && !candidates.length)
    return { text: "我找不到你指的是哪一門，請告訴我想試排的課名。" };
  if (candidates.length > 1 || taken.length)
    return {
      text:
        taken.map((item) => takenText(item.title, item.taken!)).join("") +
        (taken.length ? "剛剛談到的其他課，想試排哪一門？" : "剛剛談到不只一門課，想試排哪一門？"),
      options: candidates,
    };
  if (course) return scheduleCourse(course, blocked);
  if (developerMode || !gemini) return null;

  const excluded =
    blocked.find((item) => text.includes(item.title)) ??
    (blocked.length === 1 &&
    !recent.length &&
    /剛剛|那門|這門|推薦的/.test(text) &&
    !names(text, catalog)
      ? blocked[0]
      : undefined);
  if (excluded)
    return {
      text: `${takenText(excluded.title, excluded.reason)}想找其他選修，還是先試做一個作品？`,
    };
  if (references.length === 1)
    return {
      text: `試排「${references[0]!.title}」，先核對修課紀錄與歷年開課。預覽不會保存。`,
      preview: references[0],
    };
  if (references.length)
    return {
      text: "想試排哪一門？" + references.map((item) => item.title).join("、"),
      options: references,
    };
  return /第[一二三四五1-5]門|剛剛推薦的/.test(text)
    ? { text: "請告訴我想試排的課名，我還無法確認你指的是哪一門。" }
    : null;
}
