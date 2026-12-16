import { expect, test } from "vite-plus/test";
import { practicalComparisonSummary } from "./comparisonPresentation";
import type { CourseComparisonResponse } from "./types";

test("practical comparison cites explicit evidence and admits insufficient coverage", () => {
  const data = {
    courses: [
      {
        title: "課程甲",
        source: { url: "https://example.test/a" },
        evidence: [
          { supported_aspects: ["project_format"], text: "製作期末專題", locator: "期末" },
        ],
      },
      { title: "課程乙", source: { url: "https://example.test/b" }, evidence: [] },
    ],
  } as unknown as CourseComparisonResponse;
  expect(practicalComparisonSummary(data)).toContain("課程甲 有較明確");
  expect(practicalComparisonSummary(data)).toContain("https://example.test/a");
  expect(practicalComparisonSummary(data)).toContain("課程乙：目前未找到");
  data.courses[1].evidence = [
    {
      chunk_id: "b",
      source_id: "b",
      supported_aspects: ["assessment"],
      text: "實作評量",
      locator: "評量",
    },
  ];
  expect(practicalComparisonSummary(data)).toContain("不足以判定");
});
