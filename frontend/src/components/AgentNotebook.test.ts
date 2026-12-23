// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { afterEach, beforeEach, expect, test, vi } from "vite-plus/test";
import AgentNotebook from "./AgentNotebook.vue";
import { notebookCommand, type NotebookCommand } from "../chatTurn";
import {
  createStudyTask,
  getStudyTask,
  listStudyTasks,
  request,
  transitionStudyTask,
} from "../api";

vi.mock("../api", () => ({
  createStudyTask: vi.fn(),
  getStudyTask: vi.fn(),
  listStudyTasks: vi.fn(),
  request: vi.fn(),
  transitionStudyTask: vi.fn(),
}));
const task = {
  id: "task-one",
  kind: "exploratory" as const,
  title: "圖學探索",
  goal: "先做圖學小作品",
  selected_course_ids: [],
  proposed_priority: "required_first" as const,
  confirmed_priority: null,
  confirmed_at: null,
  actions: ["試做一個立方體"],
  review: null,
  revision: 2,
  created_at: "",
  updated_at: "",
};
const cleanup: (() => void)[] = [];
beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(listStudyTasks).mockResolvedValue({ tasks: [task] });
  vi.mocked(getStudyTask).mockResolvedValue(task);
  vi.mocked(createStudyTask).mockResolvedValue(task);
  vi.mocked(transitionStudyTask).mockResolvedValue({ ...task, revision: 3 });
  vi.mocked(request).mockResolvedValue({ answer: "從已保存的立方體練習繼續。" });
});
afterEach(() => {
  cleanup.splice(0).forEach((fn) => fn());
});
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await nextTick();
}
function mount() {
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(AgentNotebook, { geminiEnabled: true });
  const notebook = app.mount(root) as unknown as {
    run(command: NotebookCommand): void;
    taskOpen: boolean;
  };
  /** Say something in the chat; false when it is not for the notebook. */
  const vm = {
    handle(text: string) {
      const command = notebookCommand(text, notebook.taskOpen);
      if (command) notebook.run(command);
      return !!command;
    },
  };
  cleanup.push(() => {
    app.unmount();
    root.remove();
  });
  return { root, vm };
}
function button(root: HTMLElement, text: string) {
  const value = [...root.querySelectorAll("button")].find(
    (element) => element.textContent === text,
  );
  expect(value).toBeTruthy();
  return value!;
}

test("a note waits for approval, rejection never writes, and double approval writes once", async () => {
  const { root, vm } = mount();
  await settle();
  expect(vm.handle("記下我想試試圖學作品")).toBe(true);
  await settle();
  expect(createStudyTask).not.toHaveBeenCalled();
  button(root, "拒絕").click();
  await settle();
  expect(createStudyTask).not.toHaveBeenCalled();
  vm.handle("記下我想試試圖學作品");
  await settle();
  button(root, "批准保存").click();
  button(root, "批准保存").click();
  await settle();
  expect(createStudyTask).toHaveBeenCalledTimes(1);
  expect(root.textContent).toContain("已保存到這台電腦");
});

test("fresh sessions resume by name and disclose context before every Gemini discussion", async () => {
  const { root, vm } = mount();
  await settle();
  vm.handle("繼續上次的圖學探索");
  await settle();
  expect(root.textContent).toContain("試做一個立方體");
  expect(request).not.toHaveBeenCalled();
  vm.handle("下一步可以怎麼做？");
  await settle();
  expect(root.textContent).toContain("目標、已確認優先條件、行動與回顧");
  expect(request).not.toHaveBeenCalled();
  button(root, "同意並接續討論").click();
  await settle();
  expect(request).toHaveBeenCalledTimes(1);
  const options = vi.mocked(request).mock.calls[0]![1]!;
  expect(JSON.parse(options.body as string)).toEqual({
    question: "下一步可以怎麼做？",
    task_id: task.id,
    expected_revision: 2,
    consent: true,
  });
  expect(root.textContent).toContain("從已保存的立方體練習繼續");
  vm.handle("接著還能做什麼？");
  await settle();
  expect(request).toHaveBeenCalledTimes(1);
  button(root, "取消").click();
  await settle();
  expect(transitionStudyTask).not.toHaveBeenCalled();
});

test("confirmed action uses the selected saved revision and unrelated chat passes through", async () => {
  const { root, vm } = mount();
  await settle();
  expect(vm.handle("計算機圖學教什麼？")).toBe(false);
  vm.handle("繼續圖學探索");
  await settle();
  vm.handle("加入行動明天試做光照");
  await settle();
  expect(transitionStudyTask).not.toHaveBeenCalled();
  button(root, "批准保存").click();
  await settle();
  expect(transitionStudyTask).toHaveBeenCalledWith(task.id, {
    expected_revision: 2,
    operation: "add_action",
    text: "明天試做光照",
  });
});

test("ambiguous resume asks the student to choose and never shares data", async () => {
  vi.mocked(listStudyTasks).mockResolvedValue({
    tasks: [task, { ...task, id: "two", title: "影像探索" }],
  });
  const { root, vm } = mount();
  await settle();
  vm.handle("繼續上次的探索");
  await settle();
  expect(root.textContent).toContain("請選擇要接續的探索");
  expect(getStudyTask).not.toHaveBeenCalled();
  expect(request).not.toHaveBeenCalled();
});

test("opening is lazy and resubmitting a saved note does not create a duplicate", async () => {
  const { root, vm } = mount();
  await settle();
  expect(listStudyTasks).not.toHaveBeenCalled();
  vm.handle("記下先做圖學小作品");
  await settle();
  button(root, "批准保存").click();
  await settle();
  expect(createStudyTask).not.toHaveBeenCalled();
  expect(root.textContent).toContain("這則探索筆記已保存");
  vm.handle("繼續上次的探索");
  await settle();
  expect(root.textContent).not.toContain("試做一個立方體");
});

test("a review targets the saved task and refusal keeps it unchanged", async () => {
  const { root, vm } = mount();
  await settle();
  vm.handle("繼續圖學探索");
  await settle();
  vm.handle("記錄回顧我完成立方體了");
  await settle();
  expect(root.textContent).toContain("保存探索回顧");
  button(root, "拒絕").click();
  await settle();
  expect(transitionStudyTask).not.toHaveBeenCalled();
  vm.handle("記錄回顧我完成立方體了");
  await settle();
  button(root, "批准保存").click();
  await settle();
  expect(transitionStudyTask).toHaveBeenCalledWith(task.id, {
    expected_revision: 2,
    operation: "review",
    text: "我完成立方體了",
  });
});
