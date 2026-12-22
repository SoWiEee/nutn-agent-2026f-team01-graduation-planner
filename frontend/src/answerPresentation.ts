import type { AskResponse } from "./types";

export function presentedAnswer(response: AskResponse | null): string | null {
  if (response?.status !== "answered" || !response.answer) return null;
  // Gemini cites raw chunk keys like [cg-topics]; show the same numbers as the source list.
  // shortcut: only single-key brackets are renumbered; widen if answers start citing [a, b].
  return (response.retrieval?.citations ?? []).reduce(
    (text, citation, index) =>
      citation.chunk_id ? text.replaceAll(`[${citation.chunk_id}]`, `[${index + 1}]`) : text,
    response.answer,
  );
}

export function isCourseRefusal(response: AskResponse | null): boolean {
  return response?.status === "insufficient_evidence" || response?.status === "unsupported";
}

export function visibleAnswerReason(response: AskResponse | null, developerMode: boolean): string {
  if (!response?.reason || response.status === "generation_failed") return "";
  return response.status === "answered" && !developerMode ? "" : response.reason;
}

export function queryFeedbackState(asking: boolean, error: string, response: AskResponse | null) {
  if (asking) return "running";
  if (error) return "error";
  if (!response) return "";
  if (response.status === "answered" && response.answer) return "success";
  if (["insufficient_evidence", "unsupported"].includes(response.status)) return "warning";
  return "error";
}

export function summarizeUserGeneration(response: AskResponse | null): string {
  const generation = response?.generation;
  if (!generation) return "";
  const hasAnswer = Boolean(presentedAnswer(response));
  if (generation.mode === "gemini_enterprise") {
    return generation.llm_actually_called
      ? hasAnswer
        ? "本次使用 Gemini 根據課綱證據整理回答。"
        : "本次嘗試呼叫 Gemini，但未取得可用回答。"
      : isCourseRefusal(response)
        ? "課綱證據不足以回答，所以沒有送出 Gemini 請求，也不使用額度。"
        : "本次未呼叫 Gemini；請依查詢結果確認是否取得回答。";
  }
  return hasAnswer
    ? "本次未使用 Gemini，直接整理課綱證據。"
    : "本次未使用 Gemini，也未取得可用回答。";
}

export function generationFailureMessage(response: AskResponse): string {
  if (isCourseRefusal(response)) return "課綱沒有說明這部分。";
  if (response.status !== "generation_failed") return "這次查詢未能取得答案，請重試或修改問題。";
  switch (response.generation?.diagnostics?.category) {
    case "semantic_rejected":
      return "Gemini 回答未通過課綱證據核對，未顯示未驗證內容。";
    case "format_invalid":
    case "answer_validation":
      return "Gemini 回答格式或引用未通過核對，未顯示未驗證內容。";
    case "temporary_service":
      return "Gemini 服務暫時無法完成回答或核對，請稍後重試。";
    case "out_of_credit":
      return "Gemini 的預付額度用完了，重試沒有用；請到 Google AI Studio 的帳單頁加值。";
    case "configuration":
      return "Gemini 連線設定或存取權限有問題，目前沒有可用回答。";
    default:
      return "Gemini 這次未能提供已核對的回答，請重試或查看本機課綱證據。";
  }
}

export function selectedFailedEvidence(response: AskResponse) {
  if (response.status !== "generation_failed") return [];
  return (response.retrieval?.candidates || []).filter((candidate) => candidate.selected);
}
