import { chatWithAdvisor, findInterestMatches, getAgentMemory } from "./api";
import type { AdvisorChatResponse, InterestMatchesResponse } from "./types";

/** Find courses for one message: through the advisor, or by syllabus text without Gemini. */
export async function runAdvisorTurn(
  message: string,
  gemini: boolean,
  chatSessionId: string | undefined,
  handlers: {
    chat: (result: AdvisorChatResponse) => void;
    matches: (result: InterestMatchesResponse, savedInterest: string) => void;
    searchError: (cause: unknown) => void;
  },
  // A reply the top Agent already received; reusing it avoids sending the same turn twice.
  prefetched?: AdvisorChatResponse,
  signal?: AbortSignal,
) {
  try {
    if (gemini) {
      const result = prefetched ?? (await chatWithAdvisor(message, chatSessionId, gemini, signal));
      handlers.chat(result);
      handlers.matches(result.matches, "");
      return;
    }
    const saved = await getAgentMemory().catch(() => null);
    const interest = saved?.interest?.trim() ?? "";
    const query = interest
      ? `${message}\n已確認興趣（僅供參考，當次需求優先）：${interest}`
      : message;
    handlers.matches(await findInterestMatches(query, "offline", gemini, signal), interest);
  } catch (cause) {
    handlers.searchError(cause);
  }
}
