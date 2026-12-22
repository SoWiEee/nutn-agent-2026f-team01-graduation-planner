import type { CourseComparisonResponse } from "./types";

// Report explicit syllabus evidence only. Absence of a matching passage cannot establish
// that a course has no practical work.
export function practicalComparisonSummary(comparison: CourseComparisonResponse): string {
  const lines = comparison.courses.map((course) => {
    const passage = course.evidence.find(
      (item) =>
        item.supported_aspects.some((aspect) =>
          ["project_format", "final_outcome", "assessment"].includes(aspect),
        ) && /實作|實驗|專題|製作|實習|project|laboratory|hands.on/i.test(item.text),
    );
    return { course, passage };
  });
  const matches = lines.filter((line) => line.passage);
  const introduction =
    matches.length === 1
      ? `目前收錄的課綱中，${matches[0].course.title} 有較明確的實作或專題描述。`
      : matches.length > 1
        ? "這些課程都有實作或專題描述，現有證據不足以判定哪門更偏實作。"
        : "目前收錄的成果與評量資料不足以判定哪門更偏實作。";
  return [
    introduction,
    ...lines.map(({ course, passage }) =>
      passage
        ? `${course.title} · ${passage.locator}：${passage.text.slice(0, 180)}`
        : `${course.title}：目前未找到明確的實作或專題描述。`,
    ),
    "完整課綱和來源連結在比較頁。",
  ].join("\n");
}

/** 「哪個比較涼」: list how each course is graded; the syllabus cannot say which one is easier. */
export function assessmentComparisonSummary(comparison: CourseComparisonResponse): string {
  return [
    "課綱看不出哪門比較輕鬆，只能對照評量方式：",
    ...comparison.courses.map((course) => {
      const passage = course.evidence.find((item) => item.supported_aspects.includes("assessment"));
      return `${course.title}：${passage ? passage.text.slice(0, 160) : "課綱沒有寫評量方式。"}`;
    }),
    "作業量和給分鬆緊，問修過的同學最準。",
  ].join("\n");
}
