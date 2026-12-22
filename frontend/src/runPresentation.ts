import type { icons } from "./icons";
import type { Run } from "./executionTrace";

type Tone = "ok" | "wait" | "fail";

// Codes the tracked endpoints return. An unknown code is shown as it is, never as a success.
const statuses: Record<string, [string, Tone]> = {
  completed: ["已完成", "ok"],
  passed: ["通過", "ok"],
  integrated: ["已整合回覆", "ok"],
  handoff: ["已選定下一步", "ok"],
  answered: ["已回答", "ok"],
  routed: ["已分流", "ok"],
  replied: ["已在對話中回覆", "ok"],
  saved: ["已保存", "ok"],
  ready: ["已就緒", "ok"],
  unchanged: ["沒有變更", "ok"],
  declined: ["你已拒絕", "ok"],
  dismissed: ["已略過", "ok"],
  conditional_preview: ["附條件的試排", "ok"],
  pending_approval: ["等你批准", "wait"],
  awaiting_confirmation: ["等你確認", "wait"],
  needs_clarification: ["需要釐清", "wait"],
  needs_input: ["需要補充資料", "wait"],
  insufficient_evidence: ["證據不足，未作答", "wait"],
  offline_fallback: ["改用本機結果", "wait"],
  partial: ["部分完成", "wait"],
  unsupported: ["不支援", "wait"],
  skipped: ["已略過", "wait"],
  failed: ["失敗", "fail"],
  tool_failed: ["工具失敗", "fail"],
  verification_failed: ["核對未通過", "fail"],
  generation_failed: ["生成失敗，未作答", "fail"],
  source_unavailable: ["來源無法使用", "fail"],
};
const toneIcons = { ok: "circleCheck", wait: "circleAlert", fail: "circleX" } as const;

export function presentStatus(code: string, http = 200) {
  const failed = !http || http >= 400;
  const [label, tone] = statuses[code] ?? [code, "wait"];
  const shown: Tone = failed ? "fail" : tone;
  return { label, tone: shown, icon: toneIcons[shown] };
}

export const sectionIcons: Record<string, keyof typeof icons> = {
  Orchestration: "route",
  "Multi-Agent": "users",
  RAG: "search",
  "Tool Calling": "wrench",
  Planner: "calendar",
  Memory: "brain",
  Write: "save",
  Safety: "shieldCheck",
};

export function duration(ms: number) {
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)} 秒`;
  if (ms > 0 && ms < 0.01) return "< 0.01 毫秒";
  return `${ms > 0 && ms < 1 ? ms.toFixed(2) : Math.round(ms)} 毫秒`;
}

export function clockTime(iso: string) {
  return new Date(iso).toLocaleTimeString("zh-TW", { hour12: false });
}

/** Bar length against the slowest step; a sliver stays visible for near-instant ones. */
export function share(ms: number, steps: NonNullable<Run["steps"]>) {
  const slowest = Math.max(...steps.map((step) => step.ms), 1);
  return `${Math.max(1, (ms / slowest) * 100)}%`;
}

/** "鍵：值" lines become a labelled row, a JSON line keeps its shape, the rest stay sentences. */
export function traceLine(line: string) {
  if (line.startsWith("{")) return { kind: "json" as const, value: line };
  const pair = /^([^：。]{1,24})：(.+)$/.exec(line);
  return pair
    ? { kind: "pair" as const, term: pair[1], value: pair[2] }
    : { kind: "text" as const, value: line };
}
