// @vitest-environment happy-dom
import { createApp, h, ref } from "vue";
import { beforeEach, expect, it, vi } from "vite-plus/test";

const api = vi.hoisted(() => ({ proposeAgentMemory: vi.fn(), decideAgentMemoryProposal: vi.fn() }));
vi.mock("../api", () => api);
import AgentMemoryProposal from "./AgentMemoryProposal.vue";
import { readMemoryChange, startMemoryConversation } from "../stores/memoryProposal";

const unclear = { status: "needs_clarification", action: "clarify", session_id: "s1" };
const pending = { status: "pending_approval", action: "add", proposal_id: "p1", session_id: "s1" };
type Exposed = {
  consider(text: string, gemini: boolean): Promise<void>;
  remember(text: string, gemini: boolean): Promise<string>;
};
function mount() {
  const card = ref<Exposed>();
  createApp({ render: () => h(AgentMemoryProposal, { ref: card }) }).mount(
    document.createElement("div"),
  );
  return card.value!;
}
beforeEach(() => {
  vi.resetAllMocks();
  startMemoryConversation();
});

it("still reads 記住… when another message is already waiting", async () => {
  api.proposeAgentMemory
    .mockResolvedValueOnce(unclear)
    .mockResolvedValueOnce(unclear)
    .mockResolvedValueOnce(pending);
  const card = mount();
  void readMemoryChange("想做互動作品");
  void card.consider("我喜歡遊戲，推薦有什麼課", true);
  expect(await card.remember("記住我喜歡圖學", true)).toContain("要記住的內容列在下面");
  expect(api.proposeAgentMemory.mock.calls.map((call) => call[0])).toEqual([
    "想做互動作品",
    "我喜歡遊戲，推薦有什麼課",
    "記住我喜歡圖學",
  ]);
});

it("says a change is waiting when an earlier message's proposal came first", async () => {
  api.proposeAgentMemory.mockResolvedValueOnce(unclear).mockResolvedValueOnce(pending);
  const card = mount();
  void readMemoryChange("想做互動作品");
  void card.consider("我喜歡遊戲，推薦有什麼課", true);
  expect(await card.remember("記住我喜歡圖學", true)).toContain("還在等你決定");
  expect(api.proposeAgentMemory).toHaveBeenCalledTimes(2);
});
