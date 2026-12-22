import type { PlannedCourseCandidate, SavedSemesterPlan } from "../types";

export function categoryLabel(category: string) {
  return (
    (
      {
        public_catalog: "公開課程（尚未採認）",
        professional_required: "專業必修",
        professional_elective: "專業選修",
        college_core: "院核心",
        general_education_core: "通識核心",
        general_education_electives: "通識領域選修",
        free_electives: "自由選修",
        field_programs: "領域學程",
        noncredit_conditions: "非學分條件",
      } as Record<string, string>
    )[category] || category
  );
}

const DISCLAIMER =
  "這是候選計畫，不是正式選課或畢業資格認定；排課依歷年開課推估，實際開課與採計以學校公告為準。";

type Section = { heading: string; items: string[] };

function courseLine(course: PlannedCourseCandidate) {
  const code = course.code ? `（${course.code}）` : "";
  return `${course.title}${code} · ${course.credits} 學分 · ${categoryLabel(course.category)}${
    course.curriculum_term ? ` · ${course.curriculum_term}` : ""
  }`;
}

function formatDate(value: string) {
  return Number.isNaN(Date.parse(value))
    ? value
    : new Intl.DateTimeFormat("zh-TW", { dateStyle: "long", timeZone: "Asia/Taipei" }).format(
        new Date(value),
      );
}

/** The saved version as the student arranged it: assignments override the original terms. */
export function planSections(plan: SavedSemesterPlan): Section[] {
  const { snapshot } = plan;
  const courses = [...snapshot.terms.flatMap((term) => term.courses), ...snapshot.unscheduled];
  const termOf = (course: PlannedCourseCandidate) =>
    course.course_key in plan.assignments
      ? plan.assignments[course.course_key]
      : (snapshot.terms.find((term) => term.courses.includes(course))?.term ?? null);
  const sections: Section[] = snapshot.terms.map((term) => {
    const placed = courses.filter((course) => termOf(course) === term.term);
    const credits = placed.reduce((total, course) => total + course.credits, 0);
    return {
      heading: `${term.term} 學期 · ${credits} 學分`,
      items: placed.length ? placed.map(courseLine) : ["這學期尚未安排課程。"],
    };
  });
  const reasons = new Map(snapshot.unscheduled.map((course) => [course.course_key, course.reason]));
  const unplaced = courses.filter((course) => !termOf(course));
  if (unplaced.length)
    sections.push({
      heading: "暫不安排",
      items: unplaced.map((course) => {
        const reason = reasons.get(course.course_key);
        return reason ? `${courseLine(course)}：${reason}` : courseLine(course);
      }),
    });
  const pending = [
    ...snapshot.pending_confirmation.map((item) => `${item.title}：修課狀態待確認`),
    ...snapshot.unresolved_requirements.map(
      (item) => `${categoryLabel(item.category)}：${item.reason}`,
    ),
  ];
  if (pending.length) sections.push({ heading: "還需要確認", items: pending });
  if (snapshot.warnings.length) sections.push({ heading: "資料限制", items: snapshot.warnings });
  const sources = new Map<string, string>([
    [snapshot.history_source.url, snapshot.history_source.title],
  ]);
  for (const course of courses)
    if (course.source) sources.set(course.source.url, course.source.title);
  sections.push({
    heading: "資料來源",
    items: [
      ...[...sources].map(([url, title]) => `${title}：${url}`),
      `資料版本：${plan.basis_version}`,
    ],
  });
  return sections;
}

function header(plan: SavedSemesterPlan) {
  return [
    `保存於 ${formatDate(plan.updated_at)} · 第 ${plan.revision} 版 · 每學期上限 ${plan.snapshot.max_credits} 學分`,
    ...(plan.learning_goal ? [`學習目標：${plan.learning_goal}`] : []),
  ];
}

export function planMarkdown(plan: SavedSemesterPlan): string {
  return [
    `# ${plan.title}`,
    "",
    ...header(plan),
    "",
    `> ${DISCLAIMER}`,
    ...planSections(plan).flatMap((section) => [
      "",
      `## ${section.heading}`,
      "",
      ...section.items.map((item) => `- ${item}`),
    ]),
    "",
  ].join("\n");
}

const escape = (text: string) =>
  text.replace(
    /[&<>"]/g,
    (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char]!,
  );

/** A standalone page for the browser's print dialog, where "Save as PDF" lives. */
// stylesheet: absolute URL of public/plan-print.css; the print window has no base URL of its own.
export function planPrintHtml(plan: SavedSemesterPlan, stylesheet = "/plan-print.css"): string {
  const body = planSections(plan)
    .map(
      (section) =>
        `<h2>${escape(section.heading)}</h2><ul>${section.items.map((item) => `<li>${escape(item)}</li>`).join("")}</ul>`,
    )
    .join("");
  return `<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><title>${escape(plan.title)}</title><link rel="stylesheet" href="${escape(stylesheet)}"></head><body><h1>${escape(plan.title)}</h1>${header(
    plan,
  )
    .map((line) => `<p class="meta">${escape(line)}</p>`)
    .join("")}<p class="note">${escape(DISCLAIMER)}</p>${body}</body></html>`;
}

export function planFileName(plan: SavedSemesterPlan, extension: string) {
  const safe = plan.title.replace(/[\\/:*?"<>|\s]+/g, "-").replace(/^-+|-+$/g, "") || "修課計畫";
  return `${safe}.${extension}`;
}
