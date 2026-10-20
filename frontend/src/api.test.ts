import { afterEach, expect, test, vi } from "vite-plus/test";
import {
  askQuestion,
  buildSemesterPlan,
  compareCourses,
  findInterestMatches,
  getStudentRecords,
  planningWorkflow,
  routeAgentRequest,
  createSemesterPlan,
  deleteSemesterPlan,
  getSemesterPlan,
  listSemesterPlans,
  updateSemesterPlan,
} from "./api";

afterEach(() => vi.unstubAllGlobals());

test("saved plans use private CRUD routes and optimistic revisions", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);
  const payload = {
    id: "plan-1",
    title: "我的計畫",
    basis_version: "version",
    assignments: { "required:one": null },
    options: { max_credits: 15, term_count: 6, start_term: "115-2", completed_course_ids: [] },
  };
  await listSemesterPlans();
  await createSemesterPlan(payload);
  await getSemesterPlan(payload.id);
  await updateSemesterPlan(payload.id, {
    title: payload.title,
    basis_version: "version",
    assignments: payload.assignments,
    expected_revision: 2,
  });
  await deleteSemesterPlan(payload.id);
  expect(fetchMock.mock.calls[0]).toEqual(["/api/semester-plans", { cache: "no-store" }]);
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual(payload);
  expect(fetchMock.mock.calls[2][1]).toEqual({ cache: "no-store" });
  expect(fetchMock.mock.calls[3][1].method).toBe("PUT");
  expect(JSON.parse(fetchMock.mock.calls[3][1].body).expected_revision).toBe(2);
  expect(fetchMock.mock.calls[4][1].method).toBe("DELETE");
});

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

test("course comparison and local interest matching send only their inputs", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);

  await compareCourses(["computer-graphics", "calculus-i"]);
  await findInterestMatches("想學圖學和 OpenGL");

  expect(fetchMock.mock.calls[0][0]).toBe("/api/course-comparison");
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    course_ids: ["computer-graphics", "calculus-i"],
  });
  expect(fetchMock.mock.calls[1][0]).toBe("/api/interest-matches");
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
    query: "想學圖學和 OpenGL",
    mode: "offline",
  });
});

test("semester planner sends only term and credit preferences", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue({ ok: true, json: async () => ({ status: "conditional_preview" }) });
  vi.stubGlobal("fetch", fetchMock);

  await buildSemesterPlan({ max_credits: 15, term_count: 6 });

  expect(fetchMock.mock.calls[0][0]).toBe("/api/semester-plan");
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ max_credits: 15, term_count: 6 });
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

test("overview agent routing posts only the user's request locally", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      status: "routed",
      trace: { model_requests: 0, private_data_read: false },
    }),
  });
  vi.stubGlobal("fetch", fetchMock);

  await routeAgentRequest("計算機圖學課綱有哪些主題？");

  expect(fetchMock.mock.calls[0][0]).toBe("/api/agent/route");
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    question: "計算機圖學課綱有哪些主題？",
  });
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
