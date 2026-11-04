import type { AskResponse } from "./types";

export function presentedAnswer(response: AskResponse | null): string | null {
  return response?.status === "answered" ? response.answer || null : null;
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
      : "本次未呼叫 Gemini；請依查詢結果確認是否取得回答。";
  }
  return hasAnswer
    ? "本次未使用 Gemini，直接整理課綱證據。"
    : "本次未使用 Gemini，也未取得可用回答。";
}

export function generationFailureMessage(response: AskResponse): string {
  if (response.status !== "generation_failed") return "這次查詢未能取得答案，請重試或修改問題。";
  switch (response.generation?.diagnostics?.category) {
    case "semantic_rejected":
      return "Gemini 回答未通過課綱證據核對，未顯示未驗證內容。";
    case "format_invalid":
    case "answer_validation":
      return "Gemini 回答格式或引用未通過核對，未顯示未驗證內容。";
    case "temporary_service":
      return "Gemini 服務暫時無法完成回答或核對，請稍後重試。";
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
