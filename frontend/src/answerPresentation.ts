import type { AskResponse } from "./types";

export function summarizeUserGeneration(response: AskResponse | null): string {
  const generation = response?.generation;
  if (!generation) return "";
  const hasAnswer = response?.status !== "generation_failed" && Boolean(response?.answer);
  if (generation.mode === "gemini_enterprise") {
    return generation.llm_actually_called
      ? hasAnswer
        ? "本次使用 Gemini 根據課綱證據整理回答。"
        : "本次嘗試呼叫 Gemini，但未取得可用回答。"
      : "本次未呼叫 Gemini；請依查詢結果確認是否取得回答。";
  }
  return hasAnswer
    ? "本次未使用 Gemini，直接整理課綱證據。"
    : "本次未使用 Gemini，也未取得可用回答。";
}
