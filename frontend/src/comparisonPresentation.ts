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
        ? `${course.title} · ${passage.locator}：${passage.text.slice(0, 180)}（${course.source.url}）`
        : `${course.title}：目前未找到明確的實作或專題描述。`,
    ),
    "請在比較頁查看完整課綱證據。",
  ].join("\n");
}
