import { chatWithAdvisor, findInterestMatches, getAgentMemory, proposeAgentMemory } from "./api";
import type { AdvisorChatResponse, AgentMemoryResult, InterestMatchesResponse } from "./types";

// Search and a memory proposal are independent: a pending decision must not hide course results.
export async function runAdvisorTurn(
  message: string,
  gemini: boolean,
  manageMemory: boolean,
  memorySessionId: string | undefined,
  chatSessionId: string | undefined,
  handlers: {
    memory: (result: AgentMemoryResult) => void;
    memoryError: (cause: unknown) => void;
    chat: (result: AdvisorChatResponse) => void;
    matches: (result: InterestMatchesResponse, savedInterest: string) => void;
    searchError: (cause: unknown) => void;
  },
  // A reply the top Agent already received; reusing it avoids sending the same turn twice.
  prefetched?: AdvisorChatResponse,
  // Cancels the course search only; a memory proposal already sent still needs its decision.
  signal?: AbortSignal,
) {
  const memory =
    manageMemory && gemini
      ? proposeAgentMemory(message, memorySessionId, gemini)
          .then(handlers.memory)
          .catch(handlers.memoryError)
      : Promise.resolve();
  const search = (async () => {
    if (gemini) {
      const result = prefetched ?? (await chatWithAdvisor(message, chatSessionId, gemini, signal));
      handlers.chat(result);
      handlers.matches(result.matches, "");
    } else {
      const saved = await getAgentMemory().catch(() => null);
      const interest = saved?.interest?.trim() ?? "";
      const query = interest
        ? `${message}\n已確認興趣（僅供參考，當次需求優先）：${interest}`
        : message;
      handlers.matches(await findInterestMatches(query, "offline", gemini, signal), interest);
    }
  })().catch(handlers.searchError);
  await Promise.all([memory, search]);
}
