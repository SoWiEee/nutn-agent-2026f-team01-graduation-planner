// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { afterEach, beforeEach, expect, test, vi } from "vite-plus/test";
import IStuImportPanel from "./IStuImportPanel.vue";

const api = vi.hoisted(() => ({
  startIStuImport: vi.fn(),
  getIStuImport: vi.fn(),
  cancelIStuImport: vi.fn(),
  submitIStuVerification: vi.fn(),
  refreshIStuCaptcha: vi.fn(),
}));
vi.mock("../api", () => api);
const cleanup: (() => void)[] = [];
beforeEach(() => {
  vi.resetAllMocks();
  api.startIStuImport.mockResolvedValue({
    id: "import-1",
    status: "waiting_verification",
    message: "請完成學校驗證",
  });
  api.cancelIStuImport.mockResolvedValue({
    id: "import-1",
    status: "cancelled",
    message: "已取消",
  });
  api.refreshIStuCaptcha.mockResolvedValue({
    id: "import-1",
    status: "waiting_verification",
    message: "正在更新驗證圖片",
    challenge_available: false,
    challenge_revision: 1,
    submitting: false,
  });
});
afterEach(() => cleanup.splice(0).forEach((fn) => fn()));

function mountPanel() {
  const ready = vi.fn();
  const root = document.createElement("div");
  document.body.append(root);
  const app = createApp(IStuImportPanel, { onReady: ready });
  app.mount(root);
  let mounted = true;
  const unmount = () => {
    if (mounted) app.unmount();
    mounted = false;
    root.remove();
  };
  cleanup.push(unmount);
  return { root, ready, unmount };
}

test("ready transfers only the preview payload and releases transient server data", async () => {
  const source = JSON.stringify({ records: [{ term: "115-1", title: "計算機圖學", credits: 3 }] });
  api.getIStuImport.mockResolvedValue({
    id: "import-1",
    status: "ready",
    message: "請核對預覽",
    source_json: source,
  });
  const { root, ready } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(ready).toHaveBeenCalledWith(source));
  expect(api.startIStuImport).toHaveBeenCalledWith();
  expect(api.cancelIStuImport).toHaveBeenCalledWith("import-1");
  expect(root.querySelector('input[type="password"]')).toBeNull();
  expect(root.querySelector("#istu-captcha-code")).toBeNull();
  expect(root.textContent).toContain("不會自動保存或取代資料");
});

test("leaving during verification cancels the browser task without emitting records", async () => {
  api.getIStuImport.mockResolvedValue({
    id: "import-1",
    status: "waiting_verification",
    message: "請完成學校驗證",
  });
  const { root, ready, unmount } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(root.textContent).toContain("請完成學校驗證"));
  await nextTick();
  unmount();
  expect(api.cancelIStuImport).toHaveBeenCalledWith("import-1");
  expect(ready).not.toHaveBeenCalled();
});

test("failed retrieval keeps a visible recovery message and emits no replacement", async () => {
  api.getIStuImport.mockResolvedValue({
    id: "import-1",
    status: "failed",
    message: "未取得修課清單，請重新連接",
  });
  const { root, ready } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(root.textContent).toContain("未取得修課清單"));
  expect(ready).not.toHaveBeenCalled();
  expect(root.querySelector("button")!.disabled).toBe(false);
});

const challenge = (revision: number) => ({
  id: "import-1",
  status: "waiting_verification",
  message: "請輸入驗證圖片上的文字",
  challenge_available: true,
  challenge_revision: revision,
  submitting: false,
});

test("captured CAPTCHA is image only and never submits without a human action", async () => {
  api.getIStuImport.mockResolvedValue(challenge(1));
  const { root } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(root.querySelector(".istu-challenge img")).not.toBeNull());
  const image = root.querySelector<HTMLImageElement>(".istu-challenge img")!;
  expect(image.getAttribute("src")).toBe("/api/student-records/istu/import-1/captcha?revision=1");
  const input = root.querySelector<HTMLInputElement>("#istu-captcha-code")!;
  expect(document.activeElement).toBe(input);
  expect(input.autocomplete).toBe("off");
  expect(input.maxLength).toBe(4);
  input.value = "a!2";
  input.dispatchEvent(new Event("input"));
  await nextTick();
  expect(
    root.querySelector<HTMLButtonElement>('.istu-challenge button[type="submit"]')!.disabled,
  ).toBe(true);
  expect(api.submitIStuVerification).not.toHaveBeenCalled();
});

test("verification is sent once and the code is cleared immediately", async () => {
  api.getIStuImport.mockResolvedValue(challenge(1));
  let resolveVerify!: (state: ReturnType<typeof challenge>) => void;
  api.submitIStuVerification.mockReturnValue(new Promise((resolve) => (resolveVerify = resolve)));
  const { root } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(root.querySelector("#istu-captcha-code")).not.toBeNull());
  const input = root.querySelector<HTMLInputElement>("#istu-captcha-code")!;
  input.value = "Ab12";
  input.dispatchEvent(new Event("input"));
  await nextTick();
  const submit = root.querySelector<HTMLButtonElement>('.istu-challenge button[type="submit"]')!;
  submit.click();
  submit.click();
  await nextTick();
  expect(api.submitIStuVerification).toHaveBeenCalledOnce();
  expect(api.submitIStuVerification).toHaveBeenCalledWith("import-1", "Ab12", 1);
  expect(input.value).toBe("");
  expect(root.innerHTML).not.toContain("Ab12");
  resolveVerify({ ...challenge(1), challenge_available: false, submitting: true });
  await vi.waitFor(() => expect(root.textContent).toContain("正在核對驗證碼"));
  expect(root.querySelector(".istu-challenge img")).toBeNull();
});

test("a stale challenge reloads the new revision and leaves the code empty", async () => {
  api.getIStuImport.mockResolvedValueOnce(challenge(1)).mockResolvedValueOnce(challenge(2));
  api.submitIStuVerification.mockRejectedValue(new Error("驗證圖片已更新，請重新輸入"));
  const { root, ready } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(root.querySelector("#istu-captcha-code")).not.toBeNull());
  const input = root.querySelector<HTMLInputElement>("#istu-captcha-code")!;
  input.value = "Ab12";
  input.dispatchEvent(new Event("input"));
  await nextTick();
  root.querySelector<HTMLButtonElement>('.istu-challenge button[type="submit"]')!.click();
  await vi.waitFor(() =>
    expect(root.querySelector(".istu-challenge img")?.getAttribute("src")).toContain("revision=2"),
  );
  expect(root.querySelector<HTMLInputElement>("#istu-captcha-code")?.value).toBe("");
  expect(root.textContent).toContain("驗證圖片已更新");
  expect(ready).not.toHaveBeenCalled();
});

test("refresh is explicit and temporarily hides the old image", async () => {
  api.getIStuImport.mockResolvedValue(challenge(1));
  const { root } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(root.querySelector(".istu-challenge img")).not.toBeNull());
  [...root.querySelectorAll<HTMLButtonElement>(".istu-challenge button")]
    .find((button) => button.textContent?.includes("重新取得驗證圖片"))!
    .click();
  await vi.waitFor(() => expect(api.refreshIStuCaptcha).toHaveBeenCalledWith("import-1"));
  await nextTick();
  expect(root.querySelector(".istu-challenge img")).toBeNull();
  expect(api.submitIStuVerification).not.toHaveBeenCalled();
});

test("cancelling during a pending verification ignores its late result", async () => {
  api.getIStuImport.mockResolvedValue(challenge(1));
  let resolveVerify!: (value: ReturnType<typeof challenge>) => void;
  api.submitIStuVerification.mockReturnValue(new Promise((resolve) => (resolveVerify = resolve)));
  const { root, ready } = mountPanel();
  root.querySelector("button")!.click();
  await vi.waitFor(() => expect(root.querySelector("#istu-captcha-code")).not.toBeNull());
  const input = root.querySelector<HTMLInputElement>("#istu-captcha-code")!;
  input.value = "Ab12";
  input.dispatchEvent(new Event("input"));
  await nextTick();
  root.querySelector<HTMLButtonElement>('.istu-challenge button[type="submit"]')!.click();
  [...root.querySelectorAll<HTMLButtonElement>(".istu-actions button")]
    .find((button) => button.textContent?.includes("取消連接"))!
    .click();
  await vi.waitFor(() => expect(root.textContent).toContain("已取消"));
  resolveVerify(challenge(2));
  await nextTick();
  expect(root.querySelector(".istu-challenge img")).toBeNull();
  expect(ready).not.toHaveBeenCalled();
});
