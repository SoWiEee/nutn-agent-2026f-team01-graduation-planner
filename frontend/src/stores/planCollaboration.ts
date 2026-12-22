import { ref, shallowRef } from "vue";
import { request } from "../api";

export interface PlanIntent {
  action: "move" | "unschedule" | "clarify" | "unsupported";
  course: string;
  target: string;
}
export interface PlanProposal {
  courseKey: string;
  courseCredits: number;
  title: string;
  from: string;
  to: string;
  credits: string[];
  approve: () => Promise<void>;
}
export const planProposal = shallowRef<PlanProposal | null>(null);
export const planMessage = ref("");
export const planBusy = ref(false);
let handler: ((intent: PlanIntent) => PlanProposal) | null = null;
let generation = 0;
export function registerPlanEditor(value: typeof handler) {
  handler = value;
  generation++;
  planProposal.value = null;
}
export function isPlanEdit(text: string) {
  if (/偏好|記憶|筆記|任務/.test(text)) return false;
  return (
    /移到|移至|挪到|改到|調到|改排到|移出計畫|延後|提前|暫不安排|取消安排|不要排|調整.*學期/.test(
      text,
    ) ||
    (!!planProposal.value && /^(?:那|請)?改成\s*(?:\d{3}-[12]|下學期)[。！!]?$/u.test(text))
  );
}
export async function proposePlanEdit(text: string, enabled: boolean) {
  if (planBusy.value) return;
  if (planProposal.value && /^(?:那|請)?改成\s*(?:\d{3}-[12]|下學期)[。！!]?$/u.test(text)) {
    text = `把${planProposal.value.title}移到${text.replace(/^(?:那|請)?改成\s*/u, "")}`;
  }
  planProposal.value = null;
  if (!enabled) {
    planMessage.value = "請先開啟 Gemini，才能理解計畫調整需求。";
    return;
  }
  if (!handler) {
    planMessage.value = "請先到修課計畫開啟已保存的計畫，再告訴我哪門課要移到哪個學期。";
    return;
  }
  const version = generation;
  planBusy.value = true;
  planMessage.value = "正在理解調整需求，尚未修改計畫。";
  try {
    const intent = await request<PlanIntent>("/api/agent/plan-edit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text, gemini_enabled: enabled }),
    });
    if (version !== generation || !handler) throw new Error("目前計畫已切換，請重新提出調整。 ");
    if (intent.action !== "move" && intent.action !== "unschedule")
      throw new Error(
        "請一次指定一門課和目標學期，例如「把計算機圖學移到 116-1」，或「計算機圖學暫不安排」。",
      );
    if (
      !intent.course ||
      !text.includes(intent.course) ||
      (intent.action === "move" && (!intent.target || !text.includes(intent.target)))
    )
      throw new Error("無法確認課名或學期，請用完整課名與學期再說一次。");
    planProposal.value = handler(intent);
    planMessage.value = "確認這次調整，批准後才會保存。想換學期可以接著說「改成 116-1」。";
  } catch (cause) {
    planMessage.value = cause instanceof Error ? cause.message : "無法產生調整預覽，原計畫保留。";
  } finally {
    planBusy.value = false;
  }
}
export function rejectPlanEdit() {
  planProposal.value = null;
  planMessage.value = "已拒絕調整，原計畫保留。";
}
export async function approvePlanEdit() {
  const proposal = planProposal.value;
  if (!proposal || planBusy.value) return;
  planBusy.value = true;
  try {
    await proposal.approve();
    planProposal.value = null;
    planMessage.value = "已批准並保存調整。尚未送出學校選課。";
  } catch (cause) {
    planProposal.value = null;
    planMessage.value = cause instanceof Error ? cause.message : "保存失敗，請重新預覽。";
  } finally {
    planBusy.value = false;
  }
}
