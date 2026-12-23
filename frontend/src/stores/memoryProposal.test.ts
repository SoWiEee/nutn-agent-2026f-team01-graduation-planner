import { beforeEach, expect, it, vi } from "vite-plus/test";
import type { AgentMemoryResult } from "../types";

const api = vi.hoisted(() => ({ proposeAgentMemory: vi.fn(), decideAgentMemoryProposal: vi.fn() }));
vi.mock("../api", () => api);
import {
  asksToRemember,
  decideMemoryChange,
  memoryDecisions,
  memoryProposal,
  memoryWork,
  readMemoryChange,
  readMemoryChangeNext,
  startMemoryConversation,
} from "./memoryProposal";

const pending = {
  status: "pending_approval",
  action: "add",
  proposal_id: "p1",
  session_id: "s1",
} as AgentMemoryResult;

beforeEach(() => {
  vi.resetAllMocks();
  startMemoryConversation();
  api.proposeAgentMemory.mockResolvedValue(pending);
});
it("sends only remember-or-correct requests to the memory proposal", () => {
  for (const text of [
    "可以幫我記住我喜歡畫畫嗎",
    "我的興趣改成畫畫跟做遊戲",
    "remember that I like security",
  ])
    expect(asksToRemember(text)).toBe(true);
  for (const text of [
    "我喜歡遊戲，推薦有什麼課",
    "你記得我上次問什麼嗎",
    "remember the milk",
    "依我的興趣推薦",
  ])
    expect(asksToRemember(text)).toBe(false);
});

it("reads one change at a time and asks nothing while one is waiting", async () => {
  const first = readMemoryChange("我喜歡圖學");
  expect(memoryWork.value).toBe("reading");
  expect(await readMemoryChange("我喜歡資料分析")).toBeNull();
  expect(await first).toBe(pending);
  expect(memoryProposal.value).toBe(pending);
  expect(await readMemoryChange("我喜歡資料分析")).toBeNull();
  expect(api.proposeAgentMemory).toHaveBeenCalledOnce();
});

it("keeps one memory conversation until a new one starts", async () => {
  api.proposeAgentMemory.mockResolvedValue({ status: "unchanged", session_id: "s1" });
  await readMemoryChange("我喜歡圖學");
  await readMemoryChange("我喜歡資料分析");
  startMemoryConversation();
  await readMemoryChange("我喜歡資安");
  expect(api.proposeAgentMemory.mock.calls.map((call) => call[1])).toEqual([
    undefined,
    "s1",
    undefined,
  ]);
});

it("drops an answer that arrives after a new conversation started", async () => {
  const late = readMemoryChange("我喜歡圖學");
  startMemoryConversation();
  expect(await late).toBeNull();
  expect(memoryProposal.value).toBeNull();
  expect(memoryWork.value).toBe("");
});

it("decides a proposal once and clears it even when it had expired", async () => {
  await readMemoryChange("我喜歡圖學");
  const before = memoryDecisions.value;
  api.decideAgentMemoryProposal.mockRejectedValue(new Error("expired"));
  const decision = decideMemoryChange(true);
  expect(await decideMemoryChange(true)).toBeNull();
  await expect(decision).rejects.toThrow("expired");
  expect(api.decideAgentMemoryProposal).toHaveBeenCalledExactlyOnceWith("p1", true);
  expect(memoryProposal.value).toBeNull();
  expect(memoryDecisions.value).toBe(before + 1);
});

it("starts over when the server has forgotten the idle session, and only then", async () => {
  const expired = new Error("Session is missing or expired; start a new conversation.");
  api.proposeAgentMemory.mockResolvedValueOnce({ status: "unchanged", session_id: "s1" });
  await readMemoryChange("想做互動作品");
  api.proposeAgentMemory.mockRejectedValueOnce(expired);
  expect(await readMemoryChange("記住我喜歡圖學")).toBe(pending);
  expect(api.proposeAgentMemory.mock.calls.map((call) => call[1])).toEqual([
    undefined,
    "s1",
    undefined,
  ]);
  startMemoryConversation();
  api.proposeAgentMemory.mockReset().mockRejectedValue(new Error("offline"));
  await expect(readMemoryChange("我喜歡資安")).rejects.toThrow("offline");
  expect(api.proposeAgentMemory).toHaveBeenCalledOnce();
});

it("reads a preference stated in passing after the message being read", async () => {
  api.proposeAgentMemory.mockResolvedValueOnce({ status: "unchanged", session_id: "s1" });
  const first = readMemoryChange("想做互動作品");
  const second = readMemoryChangeNext("我喜歡圖學，推薦有什麼課");
  await first;
  expect(await second).toBe(pending);
  startMemoryConversation();
  const reading = readMemoryChange("我喜歡資安");
  const dropped = readMemoryChangeNext("我喜歡圖學");
  startMemoryConversation();
  await reading;
  expect(await dropped).toBeNull();
  expect(api.proposeAgentMemory).toHaveBeenCalledTimes(3);
});

it("reads several waiting messages one after another, in order", async () => {
  api.proposeAgentMemory.mockResolvedValue({ status: "needs_clarification", session_id: "s1" });
  const all = [
    readMemoryChange("一"),
    readMemoryChangeNext("二"),
    readMemoryChangeNext("三"),
    readMemoryChangeNext("四"),
  ];
  expect((await Promise.all(all)).every(Boolean)).toBe(true);
  expect(api.proposeAgentMemory.mock.calls.map((call) => call[0])).toEqual([
    "一",
    "二",
    "三",
    "四",
  ]);
});
