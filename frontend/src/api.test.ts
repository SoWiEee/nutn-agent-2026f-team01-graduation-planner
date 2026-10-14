import { afterEach, expect, test, vi } from "vite-plus/test";
import { askQuestion, getStudentRecords, planningWorkflow } from "./api";

afterEach(() => vi.unstubAllGlobals());

test("student records are fetched from the private no-store endpoint", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ status: "imported", records: [], storage: "local_only" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  await getStudentRecords();

  expect(fetchMock.mock.calls[0][0]).toBe("/api/student-records");
  expect(fetchMock.mock.calls[0][1]).toEqual({ cache: "no-store" });
});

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

test("planning workflow starts with only question and executor", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue({ ok: true, json: async () => ({ status: "needs_input" }) });
  vi.stubGlobal("fetch", fetchMock);

  await planningWorkflow({ question: "幫我規劃" });
  await planningWorkflow({ question: "幫我規劃", executor: "langgraph" });

  expect(fetchMock.mock.calls[0][0]).toBe("/api/planning-workflow");
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    question: "幫我規劃",
    executor: "manual",
  });
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
    question: "幫我規劃",
    executor: "langgraph",
  });
});

test("planning workflow resumes with only session and requested supplements", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue({ ok: true, json: async () => ({ status: "completed" }) });
  vi.stubGlobal("fetch", fetchMock);

  await planningWorkflow({
    session_id: "session-1",
    supplements: { completed_course_ids: [], max_credits: 15 },
  });

  expect(fetchMock.mock.calls[0][0]).toBe("/api/planning-workflow");
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    session_id: "session-1",
    supplements: { completed_course_ids: [], max_credits: 15 },
  });
});
