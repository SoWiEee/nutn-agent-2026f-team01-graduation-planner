import { afterEach, expect, test, vi } from "vite-plus/test";
import { askQuestion } from "./api";

afterEach(() => vi.unstubAllGlobals());

test("askQuestion posts the selected executor and defaults to manual", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue({ ok: true, json: async () => ({ status: "answered" }) });
  vi.stubGlobal("fetch", fetchMock);

  await askQuestion("課程內容？", "offline", "course-1");
  await askQuestion("課程內容？", "offline", "course-1", "langgraph");

  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    question: "課程內容？",
    mode: "offline",
    course_id: "course-1",
    executor: "manual",
  });
  expect(JSON.parse(fetchMock.mock.calls[1][1].body).executor).toBe("langgraph");
});
