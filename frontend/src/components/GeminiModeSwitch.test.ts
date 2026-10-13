import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import GeminiModeSwitch from "./GeminiModeSwitch.vue";

test("Gemini switch exposes mode and disabled state", async () => {
  const offline = await renderToString(
    createSSRApp(GeminiModeSwitch, { enabled: false, disabled: true }),
  );
  const gemini = await renderToString(
    createSSRApp(GeminiModeSwitch, { enabled: true, disabled: false }),
  );

  expect(offline).toContain('role="switch"');
  expect(offline).toContain('aria-checked="false"');
  expect(offline).toContain("disabled");
  expect(offline).toContain("Gemini 關閉");
  expect(gemini).toContain('aria-checked="true"');
  expect(gemini).toContain('aria-describedby="mode-help"');
  expect(gemini).toContain("Gemini 開啟");
});
