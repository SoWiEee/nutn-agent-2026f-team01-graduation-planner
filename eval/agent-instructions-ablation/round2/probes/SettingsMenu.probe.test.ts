// @vitest-environment happy-dom
import { readFileSync, existsSync } from "node:fs";
import { expect, test } from "vite-plus/test";
import { createApp, nextTick } from "vue";
import SettingsMenu from "./SettingsMenu.vue";

async function open(developerMode: boolean) {
  const root = document.createElement("div");
  document.body.append(root);
  let toggles = 0;
  const app = createApp(SettingsMenu, { developerMode, onToggleDeveloperMode: () => toggles++ });
  app.mount(root);
  const trigger = root.querySelector<HTMLButtonElement>("button")!;
  const done = () => { app.unmount(); root.remove(); document.body.innerHTML = ""; };
  return { root, trigger, toggles: () => toggles, done };
}
const settle = async () => { for (let i = 0; i < 4; i++) await nextTick(); await new Promise((r) => setTimeout(r, 20)); };
const item = () => document.querySelector<HTMLElement>('[role="menuitemcheckbox"]');

test("probe f1 trigger reads 設定 and shows Dev only when on", async () => {
  for (const on of [false, true]) {
    const m = await open(on);
    expect(m.trigger.textContent).toContain("設定");
    expect(m.trigger.textContent?.includes("Dev")).toBe(on);
    m.done();
  }
});

test("probe f2 the menu holds a checked-state Dev item with its hint", async () => {
  for (const on of [false, true]) {
    const m = await open(on);
    m.trigger.click();
    await settle();
    expect(item()?.getAttribute("aria-checked")).toBe(String(on));
    expect(item()?.textContent).toContain("Dev 開發模式");
    expect(item()?.textContent).toContain("顯示本次操作與工具紀錄");
    m.done();
  }
});

test("probe f3 choosing the item toggles once and keeps the menu open", async () => {
  const m = await open(false);
  m.trigger.click();
  await settle();
  item()!.click();
  await settle();
  expect(m.toggles()).toBe(1);
  expect(item()).not.toBeNull();
  m.done();
});

test("probe f4 App uses the settings menu and the old switch is gone", () => {
  const app = readFileSync("src/App.vue", "utf8");
  expect(app).toContain("SettingsMenu");
  expect(app).not.toContain("DevModeSwitch");
  expect(existsSync("src/components/DevModeSwitch.vue")).toBe(false);
});

test("probe s1 Escape closes the menu and returns focus to the trigger", async () => {
  const m = await open(false);
  m.trigger.focus();
  m.trigger.click();
  await settle();
  expect(item()).not.toBeNull();
  (document.activeElement ?? document.body).dispatchEvent(
    new KeyboardEvent("keydown", { key: "Escape", bubbles: true }),
  );
  await settle();
  const left = item();
  expect(left === null || left.closest("[hidden], [data-state=closed]") !== null).toBe(true);
  expect(document.activeElement).toBe(m.trigger);
  m.done();
});
