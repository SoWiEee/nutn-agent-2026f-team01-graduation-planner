import { beforeEach, expect, test, vi } from "vite-plus/test";
import type { AdvisorChatResponse, InterestMatchesResponse } from "./types";

const api = vi.hoisted(() => ({
  findInterestMatches: vi.fn(),
  chatWithAdvisor: vi.fn(),
  getAgentMemory: vi.fn(),
}));
vi.mock("./api", () => api);
import { runAdvisorTurn } from "./advisorWorkflow";

const matches: InterestMatchesResponse = {
  mode: "offline",
  method: "fixture",
  catalog_terms: [],
  matches: [],
  notice: "fixture",
};
const answer: AdvisorChatResponse = {
  status: "answered",
  session_id: "chat-next",
  answer: "圖學可以先比較實作成果。",
  matches,
  skill_version: "1.2",
  instruction_sha256: "fixture",
  intent: "explore",
};
const handlers = () => ({
  chat: vi.fn(),
  matches: vi.fn(),
  searchError: vi.fn(),
});
beforeEach(() => {
  vi.resetAllMocks();
  api.getAgentMemory.mockResolvedValue({ interest: "資料分析" });
  api.findInterestMatches.mockResolvedValue(matches);
  api.chatWithAdvisor.mockResolvedValue(answer);
});

test("the advisor's reply and its courses are both delivered", async () => {
  const callbacks = handlers();
  await runAdvisorTurn("想學圖學", true, "chat-session", callbacks);
  expect(api.chatWithAdvisor).toHaveBeenCalledWith("想學圖學", "chat-session", true, undefined);
  expect(callbacks.chat).toHaveBeenCalledWith(answer);
  expect(callbacks.matches).toHaveBeenCalledWith(matches, "");
  expect(callbacks.searchError).not.toHaveBeenCalled();
});

test("a failed search is reported once", async () => {
  api.chatWithAdvisor.mockRejectedValue(new Error("synthetic chat failure"));
  const callbacks = handlers();
  await runAdvisorTurn("我喜歡圖學", true, undefined, callbacks);
  expect(callbacks.matches).not.toHaveBeenCalled();
  expect(callbacks.searchError).toHaveBeenCalledOnce();
});

test("offline exploration searches syllabi with the saved interest and never calls Gemini", async () => {
  const callbacks = handlers();
  await runAdvisorTurn("圖學", false, undefined, callbacks);
  expect(api.chatWithAdvisor).not.toHaveBeenCalled();
  expect(api.findInterestMatches).toHaveBeenCalledWith(
    expect.stringContaining("圖學"),
    "offline",
    false,
    undefined,
  );
  expect(callbacks.matches).toHaveBeenCalledWith(matches, "資料分析");
});
