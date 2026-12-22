/** Chat answers about the plan on screen. They are written here, so the plan never leaves the browser. */
export interface PlanView {
  saved: boolean;
  maxCredits: number;
  terms: { term: string; credits: number }[];
  courses: {
    title: string;
    credits: number;
    term: string | null;
    /** Semesters ("1", "2") this course ran in before. */
    semesters: string[];
    /** The 112 course table's term for a required course, such as 大二上. */
    officialTerm?: string;
    reason?: string;
  }[];
}

/** The planner's own input range for credits in one term. */
export const CREDIT_LIMITS = { min: 3, max: 24 };

const half = (text: string) => text.replaceAll("（", "(").replaceAll("）", ")");

export function namedPlanCourse(text: string, view: PlanView) {
  const plain = half(text);
  const exact = view.courses
    .filter((course) => plain.includes(course.title))
    .sort((a, b) => b.title.length - a.title.length);
  if (exact.length) return exact[0];
  // 「微積分」 stands for 微積分(一) only when one course in the plan fits.
  const loose = view.courses.filter((course) => {
    const base = course.title.replace(/\([一二]\)$/, "");
    return base !== course.title && plain.includes(base);
  });
  return loose.length === 1 ? loose[0] : undefined;
}

export function coursePlacement(course: PlanView["courses"][number], view: PlanView) {
  if (!course.term)
    return `「${course.title}」在這份計畫裡還沒排進任何學期：${course.reason ?? "目前暫不安排。"}`;
  const only = course.semesters.length === 1 ? course.semesters[0] : "";
  const half = (semester: string) => (semester === "1" ? "上學期" : "下學期");
  const why = only
    ? `開課紀錄裡它只在${half(only)}開過，所以試排只會放在${half(only)}。`
    : course.officialTerm
      ? `課程表把它排在${course.officialTerm}，試排會先放${course.officialTerm.endsWith("上") ? "上" : "下"}學期。`
      : "";
  const other = view.terms.find(
    ({ term, credits }) =>
      term !== course.term &&
      course.semesters.includes(term.split("-")[1]!) &&
      credits + course.credits <= view.maxCredits,
  );
  const next = other
    ? `想換學期，可以說「把${course.title}移到 ${other.term}」。`
    : "目前沒有其他放得下又有開課紀錄的學期。";
  return `「${course.title}」已經排在 ${course.term}。${why}${next}`;
}

const list = (view: PlanView) =>
  view.terms
    .filter((term) => term.credits > 0)
    .map((term) => `${term.term} ${term.credits} 學分`)
    .join("、");

/** The credit limit a message asks for, such as 「每學期 25 學分」. */
export function requestedCreditLimit(text: string) {
  const match =
    text.match(
      /(?:每|一|各)(?:個)?學期.{0,6}?(\d{1,2})\s*(?:個)?(?:學分|credits?)(?!.{0,4}(?:嗎|太|夠))/i,
    ) ?? text.match(/(\d{1,2})\s*credits?\s*(?:per|a|each)\s*(?:semester|term)/i);
  return match ? Number(match[1]) : null;
}

export function creditLimitReply(asked: number, view: PlanView) {
  const { min, max } = CREDIT_LIMITS;
  const used = Math.min(max, Math.max(min, asked));
  const bound = used === asked ? "" : `這裡每學期可以設 ${min} 到 ${max} 學分，先用 ${used} 學分。`;
  return `${bound}已改成每學期最多 ${used} 學分重新試排：${list(view)}。還沒保存，實際可修的學分上限請以學校規定為準。`;
}

const HOW_TO =
  "我陪你排，分三步：\n1. 到「畢業進度」匯入修課紀錄，我才知道哪些課不用再排。沒有紀錄也可以先試排。\n2. 在「修課計畫」設定每學期想修幾學分，按「預覽候選計畫」，必修會先放進有開課紀錄的學期。\n3. 看哪門課想換學期，直接跟我說，例如「把演算法移到 116-1」；滿意了再說「存起來」。";

/** Answer a question about the plan, or null when the message is about something else. */
export function planReply(text: string, view: PlanView | null): string | null {
  if (
    /(?:排課|修課計畫|怎麼排).{0,12}(?:不會|不懂|教我)|(?:教我|不會|不懂).{0,6}排課|怎麼排課/.test(
      text,
    )
  )
    return HOW_TO;
  if (!view) return null;
  const course = namedPlanCourse(text, view);
  if (/太重|太滿|太多|太累|負擔|吃得消|撐得住/.test(text)) {
    const heaviest = [...view.terms].sort((a, b) => b.credits - a.credits)[0];
    if (!heaviest?.credits) return null;
    const own = course?.term
      ? `「${course.title}」排在 ${course.term}，那學期共 ${view.terms.find((term) => term.term === course.term)?.credits ?? 0} 學分。`
      : "";
    return `${own}目前各學期是 ${list(view)}，最多的是 ${heaviest.term}。這裡只看得到學分，看不出每門課實際要花的時間。想輕一點，可以說「每學期 ${Math.max(CREDIT_LIMITS.min, heaviest.credits - 3)} 學分」，或把其中一門移到別的學期。`;
  }
  if (
    /(?:一|1|兩|2)個?學期(?:內|就)?.{0,6}(?:畢業|修完|排完)|提早畢業|排爆|塞滿|越快越好/.test(text)
  ) {
    const total = view.terms.reduce((sum, term) => sum + term.credits, 0);
    const active = view.terms.filter((term) => term.credits > 0);
    if (!total) return null;
    const need = Math.ceil(total / CREDIT_LIMITS.max);
    const plan = `這份計畫還有 ${total} 學分，排在 ${active.length} 個學期（${list(view)}）。`;
    const once = (semester: string) =>
      view.courses.some((item) => item.term && item.semesters.join() === semester);
    // Credits may fit in one term while the courses themselves only run in different halves of the year.
    if (need === 1 && once("1") && once("2"))
      return `${plan}光看學分，一學期塞得下；但裡面有些課只在上學期開過、有些只在下學期開過，所以最快還是要兩個學期。`;
    if (need === 1 && active.length === 1) return `${plan}已經是最緊的排法了。`;
    return `${plan}就算每學期排到這裡的上限 ${CREDIT_LIMITS.max} 學分，也至少要 ${need} 個學期，而且有些必修一年只開一次。${view.maxCredits < CREDIT_LIMITS.max ? `想排緊一點，可以說「每學期 ${CREDIT_LIMITS.max} 學分」。` : ""}`;
  }
  if (
    course &&
    /為什麼|為何|怎麼(?:不|沒|會)|沒看到|沒有看到|不見|在哪|哪(?:個|一)?學期|也要排|排了嗎|有排/.test(
      text,
    )
  )
    return coursePlacement(course, view);
  return null;
}
