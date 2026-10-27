import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import DevToolsPanel from "./DevToolsPanel.vue";

test("dev tools separate route, memory, and tool inspection without implicit model calls", async () => {
  const html = await renderToString(createSSRApp(DevToolsPanel));

  expect(html).toContain("Debug / Dev tools");
  expect(html).toContain("① 操作與結果");
  expect(html).toContain("② 記憶回填");
  expect(html).toContain("③ 工具證據");
  expect(html).toContain("不讀取修課紀錄，也不呼叫 Gemini");
  expect(html).toContain("執行本機路由");
});
