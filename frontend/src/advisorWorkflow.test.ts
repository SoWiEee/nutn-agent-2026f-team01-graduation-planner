import { beforeEach, expect, test, vi } from "vite-plus/test";
import type { AgentMemoryResult, InterestMatchesResponse } from "./types";

const api = vi.hoisted(() => ({
  findInterestMatches: vi.fn(),
  getAgentMemory: vi.fn(),
  proposeAgentMemory: vi.fn(),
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
const pending: AgentMemoryResult = {
  action: "add",
  status: "pending_approval",
  proposal_id: "proposal",
  session_id: "session",
  interest: null,
  version: 0,
};
const handlers = () => ({
  memory: vi.fn(),
  memoryError: vi.fn(),
  matches: vi.fn(),
  searchError: vi.fn(),
});
beforeEach(() => {
  vi.resetAllMocks();
  api.getAgentMemory.mockResolvedValue({ interest: "資料分析" });
  api.findInterestMatches.mockResolvedValue(matches);
});

test("course results appear while the memory model is still waiting", async () => {
  let resolveMemory!: (result: AgentMemoryResult) => void;
  api.proposeAgentMemory.mockReturnValue(
    new Promise<AgentMemoryResult>((resolve) => {
      resolveMemory = resolve;
    }),
  );
  const callbacks = handlers();
  const turn = runAdvisorTurn("想學圖學", true, true, "session", callbacks);
  await vi.waitFor(() => expect(callbacks.matches).toHaveBeenCalledWith(matches, "資料分析"));
  expect(callbacks.memory).not.toHaveBeenCalled();
  resolveMemory(pending);
  await turn;
  expect(callbacks.memory).toHaveBeenCalledWith(pending);
  expect(callbacks.searchError).not.toHaveBeenCalled();
});

test("memory failure cannot cancel a successful search", async () => {
  api.proposeAgentMemory.mockRejectedValue(new Error("synthetic failure"));
  const callbacks = handlers();
  await runAdvisorTurn("想學圖學", true, true, undefined, callbacks);
  expect(callbacks.matches).toHaveBeenCalledOnce();
  expect(callbacks.memoryError).toHaveBeenCalledOnce();
  expect(callbacks.searchError).not.toHaveBeenCalled();
});

test("a failed search leaves a valid memory proposal available", async () => {
  api.proposeAgentMemory.mockResolvedValue(pending);
  api.findInterestMatches.mockRejectedValue(new Error("synthetic search failure"));
  const callbacks = handlers();
  await runAdvisorTurn("我喜歡圖學", true, true, undefined, callbacks);
  expect(callbacks.memory).toHaveBeenCalledWith(pending);
  expect(callbacks.searchError).toHaveBeenCalledOnce();
  expect(callbacks.memoryError).not.toHaveBeenCalled();
});

test("offline exploration never sends a memory interpretation request", async () => {
  const callbacks = handlers();
  await runAdvisorTurn("圖學", false, true, undefined, callbacks);
  expect(api.proposeAgentMemory).not.toHaveBeenCalled();
  expect(api.findInterestMatches).toHaveBeenCalledWith(expect.stringContaining("圖學"), "offline");
});

test("another search can finish without replacing an unresolved memory proposal", async () => {
  let resolveMemory!: (result: AgentMemoryResult) => void;
  api.proposeAgentMemory.mockReturnValue(
    new Promise<AgentMemoryResult>((resolve) => {
      resolveMemory = resolve;
    }),
  );
  const first = handlers();
  const initial = runAdvisorTurn("我喜歡圖學", true, true, undefined, first);
  await vi.waitFor(() => expect(first.matches).toHaveBeenCalledOnce());
  const second = handlers();
  await runAdvisorTurn("再找資料分析的課", true, false, undefined, second);
  expect(second.matches).toHaveBeenCalledOnce();
  expect(api.proposeAgentMemory).toHaveBeenCalledOnce();
  expect(second.memory).not.toHaveBeenCalled();
  resolveMemory(pending);
  await initial;
  expect(first.memory).toHaveBeenCalledWith(pending);
});
