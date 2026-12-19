// @vitest-environment happy-dom
import { expect, test } from "vite-plus/test";
import { createApp, nextTick } from "vue";
import SettingsMenu from "./SettingsMenu.vue";

test("the settings menu toggles developer mode and shows when it is on", async () => {
  for (const developerMode of [false, true]) {
    const root = document.createElement("div");
    document.body.append(root);
    let toggles = 0;
    const app = createApp(SettingsMenu, {
      developerMode,
      onToggleDeveloperMode: () => toggles++,
    });
    app.mount(root);
    const trigger = root.querySelector<HTMLButtonElement>("button")!;
    expect(trigger.textContent).toContain("設定");
    expect(trigger.textContent?.includes("Dev")).toBe(developerMode);
    trigger.click();
    await nextTick();
    await nextTick();
    const item = document.querySelector<HTMLElement>('[role="menuitemcheckbox"]')!;
    expect(item.getAttribute("aria-checked")).toBe(String(developerMode));
    expect(item.textContent).toContain("Dev 開發模式");
    item.click();
    await nextTick();
    expect(toggles).toBe(1);
    app.unmount();
    root.remove();
  }
});
