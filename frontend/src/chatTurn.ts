import { isDistress, isStrained } from "./distress";
import { planReply, requestedCreditLimit, type PlanView } from "./planReply";
import { asksToRemember } from "./stores/memoryProposal";
import { isPlanEdit } from "./stores/planCollaboration";
import { asksToDownloadPlan, asksToSavePlan } from "./stores/planSave";

/** What the exploration notebook should do with a message. */
export type NotebookCommand =
  | { kind: "create" | "add_action" | "review"; content: string }
  | { kind: "resume" | "discuss"; text: string };

/** Who handles a chat message, with what they need from it. */
export type ChatTurn =
  | { by: "support" }
  | { by: "consent" }
  | { by: "notebook"; command: NotebookCommand }
  | { by: "memory" }
  | { by: "plan-save" }
  | { by: "plan-download" }
  | { by: "plan-edit" }
  | { by: "credit-limit"; credits: number }
  | { by: "plan-answer"; reply: string }
  | { by: "router" };

export function notebookCommand(text: string, taskOpen: boolean): NotebookCommand | null {
  const said = (pattern: RegExp) => text.match(pattern)?.[1]?.trim();
  const note = said(
    /^(?:請|幫我|請幫我)?(?:記下|記住|記錄(?!回顧)|保存筆記|儲存筆記|探索筆記)[：:，、\s]*(.+)$/s,
  );
  if (note !== undefined) return { kind: "create", content: note };
  const action = said(/^(?:請|幫我|請幫我)?(?:加入行動|保存行動|下一步行動)[：:，、\s]*(.+)$/s);
  if (action !== undefined) return { kind: "add_action", content: action };
  const review = said(/^(?:請|幫我|請幫我)?(?:保存回顧|記錄回顧|我的回顧)[：:，、\s]*(.+)$/s);
  if (review !== undefined) return { kind: "review", content: review };
  if (/(?:接續|繼續|回到).*(?:探索|任務|上次)|(?:上次|之前).*(?:探索|任務)/.test(text))
    return { kind: "resume", text };
  return taskOpen && /^(?:接著|繼續|下一步|依照|根據|幫我想)/.test(text)
    ? { kind: "discuss", text }
    : null;
}

/**
 * The first match below handles the message, so the order is the rule: support comes before the
 * choice about Gemini, and nothing is read any further until that choice is made.
 */
export function decideTurn(
  text: string,
  chat: {
    /** Gemini is on, or the student chose to go on without it. */
    choiceMade: boolean;
    onPlanPage: boolean;
    /** An exploration is open in the notebook, so 「接著…」 continues it. */
    taskOpen: boolean;
    planView: () => PlanView | null;
  },
): ChatTurn {
  if (isDistress(text)) return { by: "support" };
  if (!chat.choiceMade) return { by: "consent" };
  const remember = asksToRemember(text);
  const command = remember ? null : notebookCommand(text, chat.taskOpen);
  if (command) return { by: "notebook", command };
  // A quick answer would miss the point of these messages.
  if (isStrained(text)) return { by: "router" };
  if (remember) return { by: "memory" };
  if (asksToSavePlan(text, chat.onPlanPage)) return { by: "plan-save" };
  if (asksToDownloadPlan(text, chat.onPlanPage)) return { by: "plan-download" };
  if (isPlanEdit(text)) return { by: "plan-edit" };
  if (!chat.onPlanPage) return { by: "router" };
  const view = chat.planView();
  const credits = requestedCreditLimit(text);
  if (credits !== null && view) return { by: "credit-limit", credits };
  const reply = planReply(text, view);
  return reply ? { by: "plan-answer", reply } : { by: "router" };
}
