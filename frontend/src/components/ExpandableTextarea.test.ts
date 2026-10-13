import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import ExpandableTextarea from "./ExpandableTextarea.vue";

test("expanded input shares the draft limit and disabled state", async () => {
  const html = await renderToString(
    createSSRApp(ExpandableTextarea, {
      id: "question",
      label: "你的問題",
      modelValue: "已輸入的問題",
      maxlength: 500,
      rows: 3,
      disabled: true,
      placeholder: "輸入問題",
      "aria-describedby": "question-help query-status",
    }),
  );

  expect(html.match(/maxlength="500"/g)).toHaveLength(2);
  expect(html.match(/disabled/g)).toHaveLength(3);
  expect(html).toContain('aria-label="展開你的問題輸入區"');
  expect(html).toContain('aria-labelledby="question-dialog-title"');
  expect(html.match(/已輸入的問題/g)).toHaveLength(2);
  expect(html.match(/aria-describedby="question-help query-status"/g)).toHaveLength(2);
});
