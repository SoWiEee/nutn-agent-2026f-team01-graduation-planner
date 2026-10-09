import { expect, test } from "vite-plus/test";
import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import DevModeSwitch from "./DevModeSwitch.vue";

test("renders accessible on and off states", async () => {
  for (const enabled of [false, true]) {
    const html = await renderToString(createSSRApp(DevModeSwitch, { enabled }));
    expect(html).toContain('role="switch"');
    expect(html).toContain(`aria-checked="${enabled}"`);
    expect(html).toContain('aria-label="Dev 開發模式"');
    expect(html).toContain('title="顯示本次操作與工具紀錄"');
    expect(html).toContain("Dev");
  }
});
