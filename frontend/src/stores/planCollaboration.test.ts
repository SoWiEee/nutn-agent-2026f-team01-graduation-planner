import { beforeEach, expect, it, vi } from "vite-plus/test";
import { request } from "../api";
import {
  registerPlanEditor,
  proposePlanEdit,
  planProposal,
  planMessage,
  approvePlanEdit,
  rejectPlanEdit,
} from "./planCollaboration";
vi.mock("../api", () => ({ request: vi.fn() }));
const save = vi.fn(async () => {});
const handler = vi.fn(() => ({
  courseKey: "graphics",
  courseCredits: 3,
  title: "圖學",
  from: "115-1",
  to: "116-1",
  credits: [],
  approve: save,
}));
beforeEach(() => {
  vi.clearAllMocks();
  registerPlanEditor(handler);
});
it("previews without writing, rejects without writing, approves once", async () => {
  vi.mocked(request).mockResolvedValue({ action: "move", course: "圖學", target: "116-1" });
  await proposePlanEdit("把圖學移到 116-1", true);
  expect(planProposal.value?.title).toBe("圖學");
  expect(save).not.toHaveBeenCalled();
  rejectPlanEdit();
  await approvePlanEdit();
  expect(save).not.toHaveBeenCalled();
  await proposePlanEdit("把圖學移到 116-1", true);
  await Promise.all([approvePlanEdit(), approvePlanEdit()]);
  expect(save).toHaveBeenCalledTimes(1);
});
it("rejects invented course or term and clarification", async () => {
  for (const intent of [
    { action: "move", course: "其他", target: "116-1" },
    { action: "move", course: "圖學", target: "999-1" },
    { action: "clarify", course: "", target: "" },
  ]) {
    vi.mocked(request).mockResolvedValue(intent);
    await proposePlanEdit("把圖學移到 116-1", true);
    expect(planProposal.value).toBeNull();
  }
  expect(handler).not.toHaveBeenCalled();
});
it("cannot reuse a response after navigating away", async () => {
  let resolve!: (value: unknown) => void;
  vi.mocked(request).mockImplementation(
    () =>
      new Promise((done) => {
        resolve = done;
      }),
  );
  const pending = proposePlanEdit("把圖學移到 116-1", true);
  registerPlanEditor(null);
  resolve({ action: "move", course: "圖學", target: "116-1" });
  await pending;
  expect(planProposal.value).toBeNull();
  expect(planMessage.value).toContain("切換");
});
it("reads the suggested sentence without Gemini and sends nothing", async () => {
  await proposePlanEdit("把圖學移到 116-1", false);
  expect(request).not.toHaveBeenCalled();
  expect(handler).toHaveBeenCalledWith({ action: "move", course: "圖學", target: "116-1" });
  expect(planProposal.value?.title).toBe("圖學");
  rejectPlanEdit();
  await proposePlanEdit("幫我把課排輕鬆一點", false);
  expect(planProposal.value).toBeNull();
  expect(planMessage.value).toContain("固定的說法");
});
it("says that a change to an unsaved preview is not saved yet", async () => {
  handler.mockReturnValueOnce({ ...handler(), saves: false } as ReturnType<typeof handler>);
  await proposePlanEdit("把圖學移到 116-1", false);
  expect(planMessage.value).toContain("還不會保存");
  await approvePlanEdit();
  expect(planMessage.value).toBe("已把「圖學」移到 116-1。計畫還沒保存，滿意了可以說「存起來」。");
});
