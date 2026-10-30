import { findInterestMatches, getAgentMemory, proposeAgentMemory } from "./api";
import type { AgentMemoryResult, InterestMatchesResponse } from "./types";

// Search and a memory proposal are independent: a pending decision must not hide course results.
export async function runAdvisorTurn(
  message: string,
  gemini: boolean,
  manageMemory: boolean,
  sessionId: string | undefined,
  handlers: {
    memory: (result: AgentMemoryResult) => void;
    memoryError: (cause: unknown) => void;
    matches: (result: InterestMatchesResponse, savedInterest: string) => void;
    searchError: (cause: unknown) => void;
  },
) {
  const memory =
    manageMemory && gemini
      ? proposeAgentMemory(message, sessionId).then(handlers.memory).catch(handlers.memoryError)
      : Promise.resolve();
  const search = (async () => {
    const saved = await getAgentMemory().catch(() => null);
    const interest = saved?.interest?.trim() ?? "";
    const query = interest
      ? `${message}\n已確認興趣（僅供參考，當次需求優先）：${interest}`
      : message;
    const result = await findInterestMatches(query, gemini ? "gemini_enterprise" : "offline");
    handlers.matches(result, interest);
  })().catch(handlers.searchError);
  await Promise.all([memory, search]);
}
