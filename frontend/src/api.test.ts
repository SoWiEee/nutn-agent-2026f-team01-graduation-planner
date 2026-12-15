import { afterEach, expect, test, vi } from "vite-plus/test";
import {
  askQuestion,
  buildSemesterPlan,
  compareCourses,
  findInterestMatches,
  getAgentMemory,
  proposeAgentMemory,
  decideAgentMemoryProposal,
  savePreferences,
  clearPreferences,
  savePlanDraft,
  getStudentRecords,
  planningWorkflow,
  routeAgentRequest,
  createSemesterPlan,
  deleteSemesterPlan,
  getSemesterPlan,
  listSemesterPlans,
  compareSemesterPlans,
  updateSemesterPlan,
} from "./api";

test("planning preference writes contain planning defaults only", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);
  const planning = { entry_year: 112, max_credits: 18, term_count: 4, start_term: "115-1" };

  await savePreferences(planning, 3);
  await clearPreferences(4);

  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    values: planning,
    expected_version: 3,
  });
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ expected_version: 4 });
});

afterEach(() => vi.unstubAllGlobals());

test("A/B comparison sends only saved IDs with no-store and never resubmits private snapshots", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);
  await compareSemesterPlans("a", "b");
  expect(fetchMock).toHaveBeenCalledExactlyOnceWith("/api/semester-plans/compare", {
    method: "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ plan_a_id: "a", plan_b_id: "b" }),
  });
});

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
    gemini_enabled: false,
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
  await askQuestion("課程內容？", "gemini_enterprise", "course-1", "langgraph", true);

  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    question: "課程內容？",
    mode: "offline",
    course_id: "course-1",
    executor: "manual",
    gemini_enabled: false,
  });
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toMatchObject({
    executor: "langgraph",
    gemini_enabled: true,
  });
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

test("agent memory reads are scoped, and proposed changes require an explicit decision", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ status: "completed", action: "read", interest: "3D 圖學" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  await getAgentMemory();
  await proposeAgentMemory("我對 3D 圖學沒興趣了", undefined, true);
  await decideAgentMemoryProposal("0123456789abcdef0123456789abcdef", true);

  expect(fetchMock.mock.calls[0]).toEqual(["/api/agent/memory", { cache: "no-store" }]);
  expect(fetchMock.mock.calls[1][0]).toBe("/api/agent/memory");
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
    message: "我對 3D 圖學沒興趣了",
    gemini_enabled: true,
  });
  expect(fetchMock.mock.calls[2][0]).toBe("/api/agent/memory/decide");
  expect(JSON.parse(fetchMock.mock.calls[2][1].body)).toEqual({
    proposal_id: "0123456789abcdef0123456789abcdef",
    approved: true,
  });
});

test("a draft save confirms the exact arguments with the host digest", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce({
      ok: false,
      json: async () => ({
        status: "tool_failed",
        error: { code: "CONFIRMATION_REQUIRED", details: { arguments_digest: "abc123" } },
      }),
    })
    .mockResolvedValueOnce({ ok: true, json: async () => ({ status: "tool_executed" }) });
  vi.stubGlobal("fetch", fetchMock);
  const args = { request_id: "r-1", course_id: "c", semester: "116-1", plan_note: "" };

  await savePlanDraft(args);

  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    tool: "save_plan_draft",
    arguments: args,
  });
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
    tool: "save_plan_draft",
    arguments: args,
    confirmed: true,
    confirmation_digest: "abc123",
  });
});

test("a draft save stops when the host refuses before confirmation", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: false,
    json: async () => ({ error: { code: "INVALID_ARGUMENTS", message: "格式不符" } }),
  });
  vi.stubGlobal("fetch", fetchMock);

  await expect(
    savePlanDraft({ request_id: "r-2", course_id: "c", semester: "bad", plan_note: "" }),
  ).rejects.toMatchObject({ code: "INVALID_ARGUMENTS" });
  expect(fetchMock).toHaveBeenCalledOnce();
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
