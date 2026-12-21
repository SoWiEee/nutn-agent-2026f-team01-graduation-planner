// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { afterEach, beforeEach, expect, test, vi } from "vite-plus/test";
import type { RecordEditor } from "../types";
import RecordManager from "./RecordManager.vue";

const api = vi.hoisted(() => ({
  getRecordEditor: vi.fn(),
  previewRecordImport: vi.fn(),
  replaceRecordImport: vi.fn(),
  setRecordStatus: vi.fn(),
  clearStudentRecords: vi.fn(),
}));
vi.mock("../api", () => api);
vi.mock("./IStuImportPanel.vue", () => ({ default: { template: "<div />" } }));

const records: RecordEditor = {
  status: "imported",
  source: "iSTU_user_export",
  captured_at: "2026-11-01T00:00:00Z",
  version: 1,
  records: [
    {
      id: "a",
      term: "115-1",
      course_code: null,
      title: "計算機圖學",
      credits: 3,
      status: "unknown",
      provenance: "iSTU_user_export",
    },
    {
      id: "b",
      term: "114-2",
      course_code: null,
      title: "影像處理",
      credits: 3,
      status: "unknown",
      provenance: "iSTU_user_export",
    },
    {
      id: "c",
      term: "114-2",
      course_code: null,
      title: "程式設計",
      credits: 3,
      status: "passed",
      provenance: "iSTU_user_export",
    },
  ],
};
const cleanup: (() => void)[] = [];
beforeEach(() => {
  vi.resetAllMocks();
  api.getRecordEditor.mockResolvedValue(structuredClone(records));
});
afterEach(() => cleanup.splice(0).forEach((fn) => fn()));

function mountManager() {
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(RecordManager);
  const manager = app.mount(root) as unknown as { showPendingRecords: () => Promise<void> };
  cleanup.push(() => {
    app.unmount();
    root.remove();
  });
  return { root, manager };
}

test("semester picker shows one term at a time and pending handoff lists every pending record", async () => {
  const { root, manager } = mountManager();
  const term = () => root.querySelector<HTMLElement>("#record-term")!;
  const statusTriggers = () => root.querySelectorAll(".record-status:not(.record-category-select)");
  const choose = async (label: string) => {
    term().click();
    await nextTick();
    [...document.querySelectorAll<HTMLElement>('[data-slot="select-item"]')]
      .find((item) => item.textContent?.startsWith(label))!
      .click();
    await nextTick();
  };
  await vi.waitFor(() => expect(term()).not.toBeNull());
  expect(term().textContent).toContain("115-1 學期");
  expect(statusTriggers().length).toBe(1);
  await choose("114-2");
  expect(statusTriggers().length).toBe(2);
  await choose("全部學期");
  expect(statusTriggers().length).toBe(3);
  expect(root.querySelector("thead")?.textContent).toContain("學期");
  await choose("115-1");
  Element.prototype.scrollIntoView = vi.fn();
  await manager.showPendingRecords();
  await nextTick();
  expect(document.activeElement?.id).toBe("record-pending-filter");
  expect(term().textContent).toContain("全部學期");
  expect(statusTriggers().length).toBe(2);
  expect(api.setRecordStatus).not.toHaveBeenCalled();
});

test("file selection previews without writing and requires a second explicit replacement click", async () => {
  const source = JSON.stringify({ records: [{ term: "115-1", title: "計算機圖學", credits: 3 }] });
  api.previewRecordImport.mockResolvedValue({
    preview_digest: "digest-1",
    source: "iSTU_user_export",
    record_count: 1,
    records: [records.records[0]],
  });
  api.replaceRecordImport.mockResolvedValue(structuredClone(records));
  const { root } = mountManager();
  await vi.waitFor(() => expect(root.textContent).toContain("已保存 3 筆"));
  const disclosure = root.querySelector<HTMLDetailsElement>(".record-import-disclosure")!;
  disclosure.open = true;
  await nextTick();
  const file = new File([source], "records.json", { type: "application/json" });
  Object.defineProperty(file, "arrayBuffer", {
    value: async () => new TextEncoder().encode(source).buffer,
  });
  const input = root.querySelector<HTMLInputElement>('input[type="file"]')!;
  expect(input).not.toBeNull();
  Object.defineProperty(input, "files", { configurable: true, value: [file] });
  input.dispatchEvent(new Event("change", { bubbles: true }));
  await vi.waitFor(() => expect(root.textContent).toContain("records.json"));
  const previewButton = [...root.querySelectorAll<HTMLButtonElement>("button")].find((button) =>
    button.textContent?.includes("預覽匯入內容"),
  )!;
  await vi.waitFor(() => expect(previewButton.disabled).toBe(false));
  previewButton.click();
  await vi.waitFor(() => expect(root.textContent).toContain("匯入預覽 · 1 筆"));
  expect(api.previewRecordImport).toHaveBeenCalledWith(source);
  expect(api.replaceRecordImport).not.toHaveBeenCalled();
  const replace = [...root.querySelectorAll<HTMLButtonElement>("button")].find((button) =>
    button.textContent?.includes("準備取代現有紀錄"),
  )!;
  replace.click();
  await nextTick();
  expect(api.replaceRecordImport).not.toHaveBeenCalled();
  expect(root.textContent).toContain("原清單無法在頁面還原");
  replace.click();
  await vi.waitFor(() =>
    expect(api.replaceRecordImport).toHaveBeenCalledWith(source, "digest-1", 1),
  );
});

test("first import with nothing stored saves in one click", async () => {
  const source = JSON.stringify({ records: [{ term: "115-1", title: "計算機圖學", credits: 3 }] });
  api.getRecordEditor.mockResolvedValue({
    ...structuredClone(records),
    status: "not_imported",
    records: [],
  });
  api.previewRecordImport.mockResolvedValue({
    preview_digest: "digest-1",
    source: "iSTU_user_export",
    record_count: 1,
    records: [records.records[0]],
  });
  api.replaceRecordImport.mockResolvedValue(structuredClone(records));
  const { root } = mountManager();
  await vi.waitFor(() => expect(root.querySelector('input[type="file"]')).not.toBeNull());
  expect(root.textContent).not.toContain("已保存 0 筆");
  const file = new File([source], "records.json", { type: "application/json" });
  Object.defineProperty(file, "arrayBuffer", {
    value: async () => new TextEncoder().encode(source).buffer,
  });
  const input = root.querySelector<HTMLInputElement>('input[type="file"]')!;
  Object.defineProperty(input, "files", { configurable: true, value: [file] });
  input.dispatchEvent(new Event("change", { bubbles: true }));
  const previewButton = await vi.waitFor(() => {
    const button = [...root.querySelectorAll<HTMLButtonElement>("button")].find((b) =>
      b.textContent?.includes("預覽匯入內容"),
    );
    expect(button?.disabled).toBe(false);
    return button!;
  });
  previewButton.click();
  const save = await vi.waitFor(() => {
    const button = [...root.querySelectorAll<HTMLButtonElement>("button")].find((b) =>
      b.textContent?.includes("保存這 1 筆修課紀錄"),
    );
    expect(button).toBeDefined();
    return button!;
  });
  expect(root.textContent).not.toContain("準備取代現有紀錄");
  save.click();
  await vi.waitFor(() =>
    expect(api.replaceRecordImport).toHaveBeenCalledWith(source, "digest-1", 1),
  );
  await vi.waitFor(() => expect(root.textContent).toContain("修課紀錄已保存"));
});

test("rejected file clears previous preview and selecting the same valid file can retry", async () => {
  const source = "{}";
  api.previewRecordImport.mockResolvedValue({
    preview_digest: "digest-1",
    source: "iSTU_user_export",
    record_count: 0,
    records: [],
  });
  const { root } = mountManager();
  await vi.waitFor(() => expect(root.querySelector('input[type="file"]')).not.toBeNull());
  root.querySelector<HTMLDetailsElement>(".record-import-disclosure")!.open = true;
  const input = root.querySelector<HTMLInputElement>('input[type="file"]')!;
  const valid = new File([source], "records.json", { type: "application/json" });
  Object.defineProperty(valid, "arrayBuffer", {
    value: async () => new TextEncoder().encode(source).buffer,
  });
  const select = (file: File) => {
    Object.defineProperty(input, "files", { configurable: true, value: [file] });
    input.dispatchEvent(new Event("change", { bubbles: true }));
  };
  select(valid);
  const previewButton = [...root.querySelectorAll<HTMLButtonElement>("button")].find((button) =>
    button.textContent?.includes("預覽匯入內容"),
  )!;
  await vi.waitFor(() => expect(previewButton.disabled).toBe(false));
  previewButton.click();
  await vi.waitFor(() => expect(root.textContent).toContain("匯入預覽 · 0 筆"));
  select(new File(["x"], "bad.txt", { type: "text/plain" }));
  await vi.waitFor(() => expect(root.textContent).toContain("請選取 JSON 匯出檔"));
  expect(root.textContent).not.toContain("匯入預覽 · 0 筆");
  expect(previewButton.disabled).toBe(true);
  select(valid);
  await vi.waitFor(() => expect(previewButton.disabled).toBe(false));
});
