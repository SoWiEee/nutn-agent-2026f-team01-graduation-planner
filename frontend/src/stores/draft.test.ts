import { createPinia, setActivePinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import { ApiError, savePlanDraft } from "../api";
import { useDraftStore } from "./draft";
import type { PlanDraftResult } from "../types";

vi.mock("../api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api")>()),
  savePlanDraft: vi.fn(),
}));

test("draft summary keeps the confirmed result after form reset and a failed save", async () => {
  vi.stubGlobal("window", globalThis);
  vi.useFakeTimers();
  setActivePinia(createPinia());
  try {
    const draft = useDraftStore();
    expect(draft.savedDraft).toBeNull();
    draft.semester = "invalid";
    await draft.save();
    expect(savePlanDraft).not.toHaveBeenCalled();
    draft.semester = "116-2";
    draft.planNote = "先確認先備知識";
    const result: PlanDraftResult = {
      tool: "save_plan_draft",
      draft_id: "draft-test",
      request_id: "request-test",
      status: "saved",
      persisted: true,
      registration_submitted: false,
      course_id: draft.courseId,
      semester: "116-2",
      plan_note: "先確認先備知識",
      replayed: false,
    };
    vi.mocked(savePlanDraft).mockResolvedValueOnce({
      status: "tool_executed",
      tool: "save_plan_draft",
      trace: {},
      result,
    });
    await draft.save();
    expect(savePlanDraft).toHaveBeenCalledWith(
      expect.objectContaining({
        course_id: result.course_id,
        semester: result.semester,
        plan_note: result.plan_note,
      }),
    );
    expect(draft.savedDraft).toEqual(result);
    expect(draft.planNote).toBe("");
    expect(draft.resultMessage).toBe("修課規劃已保存至服務所在的電腦，編號：draft-test。");
    draft.planNote = "再次確認";
    vi.mocked(savePlanDraft).mockRejectedValueOnce(new Error("連線中斷"));
    await draft.save();
    expect(draft.savedDraft).toEqual(result);
    expect(draft.planNote).toBe("再次確認");
    expect(draft.resultMessage).toBe(
      "修課規劃保存狀態未知：連線中斷 請勿直接重試；本次輸入仍保留。",
    );
    vi.mocked(savePlanDraft).mockRejectedValueOnce(
      new ApiError("格式不符", "INVALID_ARGUMENTS", {}),
    );
    await draft.save();
    expect(draft.planNote).toBe("再次確認");
    expect(draft.resultMessage).toBe("修課規劃保存失敗：格式不符 本次輸入仍保留。");
  } finally {
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  }
});
