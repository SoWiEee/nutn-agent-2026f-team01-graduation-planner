import { shallowRef } from "vue";
import type { PlanView } from "../planReply";

/** What the chat may show about the plan on screen, and the planner's own actions. */
export type PlanSaveTarget = {
  summary(): { title: string; term_count: number; course_count: number; update: boolean } | null;
  save(title: string): Promise<boolean>;
  /** The plan as it stands on screen, for answers written in the browser. */
  view?(): PlanView | null;
  /** Rebuild the preview with another credit limit; nothing is saved. */
  setMaxCredits?(credits: number): Promise<boolean>;
  /** Download the saved plan; false when there is no saved version of what is on screen. */
  download?(): boolean;
};

// The planner registers itself while mounted; the chat reads it to propose a save.
export const planSaveTarget = shallowRef<PlanSaveTarget | null>(null);

const SAVE = /保存|儲存|存起來|存下來|存檔|存一下|\bsave\b/i;
/** A request to save the plan. 「存起來」 alone counts only while the plan page is open. */
export function asksToSavePlan(text: string, onPlanPage: boolean) {
  if (!SAVE.test(text)) return false;
  return text.includes("計畫") || (onPlanPage && !/偏好|興趣|喜歡|筆記|紀錄/.test(text));
}
export function asksToDownloadPlan(text: string, onPlanPage: boolean) {
  return (
    /下載|匯出|\bdownload\b|\bexport\b/i.test(text) &&
    (text.includes("計畫") || (onPlanPage && !/課綱|比較|紀錄/.test(text)))
  );
}
