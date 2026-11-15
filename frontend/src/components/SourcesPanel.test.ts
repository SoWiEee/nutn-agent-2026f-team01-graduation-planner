// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { expect, test, vi } from "vite-plus/test";
import SourcesPanel from "./SourcesPanel.vue";
import { getSources } from "../api";
import type { SourcesResponse } from "../types";

vi.mock("../api", () => ({ getSources: vi.fn() }));

test("sources group shared syllabus scope while retaining differing scope and dates", async () => {
  const standard = "115 學年度第 1 學期；不可推論其他學期的課程內容或開課狀態";
  vi.mocked(getSources).mockResolvedValue({
    public_sources: [
      {
        source_id: "a",
        title: "計算機圖學課綱",
        url: "https://example.test/a",
        term: "115-1",
        status: "verified",
        scope: standard,
        verified_at: "2026-11-01",
      },
      {
        source_id: "b",
        title: "影像處理課綱",
        url: "https://example.test/b",
        term: "115-1",
        status: "verified",
        scope: "115 學年度第 1 學期；僅限實作班次",
        verified_at: "2026-11-02",
      },
    ],
    graduation_rules: {
      status: "verified",
      cohort: 112,
      verified_at: null,
      sources: [],
      missing: [],
    },
    offering_history: { status: "verified", covered_terms: [] },
    planned_term_offerings: { status: "unverified" },
    course_mapping: [],
    private_record: {
      status: "imported",
      imported_at: "2026-11-03",
      record_count: 2,
      mapped_count: 1,
      unmatched_count: 1,
      pending_status_count: 0,
      reported_passed_count: 1,
      source: "iSTU_student_page",
      storage: "local_only",
    },
  } satisfies SourcesResponse);
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(SourcesPanel);
  app.mount(host);
  try {
    await vi.waitFor(() => expect(host.querySelectorAll(".sources-list li").length).toBe(2));
    await nextTick();
    const publicText = host
      .querySelector("#sources-public-heading")
      ?.closest("section")?.textContent;
    expect(publicText).toContain("已收錄課綱皆屬 115-1");
    expect(publicText).toContain("核對日期：2026-11-01");
    expect(publicText).toContain("核對日期：2026-11-02");
    expect(publicText).toContain("特殊適用範圍：115 學年度第 1 學期；僅限實作班次");
    expect(publicText).not.toContain(`特殊適用範圍：${standard}`);
    const privateText = host
      .querySelector("#sources-private-heading")
      ?.closest("section")?.textContent;
    expect(privateText).toContain("資料來源：iSTU 即時清單");
    expect(privateText).toContain("由本人輸入驗證碼");
    expect(privateText).not.toContain("服務不會登入學生系統");
  } finally {
    app.unmount();
    host.remove();
    vi.clearAllMocks();
  }
});
