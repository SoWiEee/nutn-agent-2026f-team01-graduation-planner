// @vitest-environment happy-dom
import { createApp, h, nextTick, ref } from "vue";
import { expect, test, vi } from "vite-plus/test";
import ExpandableTextarea from "./ExpandableTextarea.vue";

test("expanded input shares the draft limit and disabled state", async () => {
  const draft = ref("已輸入的問題");
  const disabled = ref(false);
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp({
    render: () =>
      h(ExpandableTextarea, {
        id: "question",
        label: "你的問題",
        modelValue: draft.value,
        "onUpdate:modelValue": (value: string) => {
          draft.value = value;
        },
        maxlength: 500,
        rows: 3,
        disabled: disabled.value,
        placeholder: "輸入問題",
        "aria-describedby": "question-help query-status",
      }),
  });
  app.mount(host);
  try {
    const trigger = host.querySelector<HTMLButtonElement>(".expand-input")!;
    trigger.click();
    await vi.waitFor(() =>
      expect(document.querySelector(".input-dialog[data-open]")).not.toBeNull(),
    );
    const fields = [
      ...document.querySelectorAll<HTMLTextAreaElement>(
        ".expandable-field textarea, .input-dialog textarea",
      ),
    ];
    expect(fields).toHaveLength(2);
    expect(fields.every((field) => field.maxLength === 500)).toBe(true);
    expect(fields.every((field) => field.value === "已輸入的問題")).toBe(true);
    expect(
      fields.every(
        (field) => field.getAttribute("aria-describedby") === "question-help query-status",
      ),
    ).toBe(true);
    expect(trigger.getAttribute("aria-label")).toBe("展開你的問題輸入區");
    expect(document.querySelector(".input-dialog")?.getAttribute("aria-labelledby")).toBe(
      "question-dialog-title",
    );
    fields[1].value = "改過的草稿";
    fields[1].dispatchEvent(new Event("input", { bubbles: true }));
    await nextTick();
    expect(draft.value).toBe("改過的草稿");
    expect(fields[0].value).toBe("改過的草稿");
    disabled.value = true;
    await nextTick();
    expect(fields.every((field) => field.disabled)).toBe(true);
    expect(trigger.disabled).toBe(true);
  } finally {
    app.unmount();
    host.remove();
  }
});

test("dialog opens with focus in the shared draft and returns focus to its trigger", async () => {
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(ExpandableTextarea, {
    id: "question",
    label: "你的問題",
    modelValue: "原本的草稿",
    maxlength: 500,
    rows: 3,
  });
  app.mount(host);
  try {
    const trigger = host.querySelector<HTMLButtonElement>(".expand-input")!;
    trigger.click();
    await vi.waitFor(() =>
      expect(document.querySelector(".input-dialog[data-open]")).not.toBeNull(),
    );
    const expanded = document.querySelector<HTMLTextAreaElement>("#question-dialog-input")!;
    expect(expanded.value).toBe("原本的草稿");
    expect(document.activeElement).toBe(expanded);
    document.querySelector<HTMLButtonElement>(".input-dialog [data-variant='secondary']")!.click();
    await nextTick();
    expect(document.querySelector(".input-dialog[data-open]")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  } finally {
    app.unmount();
    host.remove();
  }
});
