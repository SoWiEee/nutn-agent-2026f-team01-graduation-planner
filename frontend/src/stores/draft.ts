import { computed, ref } from "vue";
import { defineStore } from "pinia";
import { ApiError, savePlanDraft } from "../api";
import type { PlanDraftResult, ToolCallError, ToolTrace } from "../types";

const semesterPattern = /^\d{3}-[12]$/;

export const useDraftStore = defineStore("draft", () => {
  const courseId = "computer-graphics";
  const savedDraft = ref<PlanDraftResult | null>(null);
  const semester = ref("116-1");
  const planNote = ref("");
  const saving = ref(false);
  const toolCallStatus = ref("");
  const toolCallState = ref<"running" | "success" | "error" | "">("");
  const resultMessage = ref("");
  const evidenceStatus = ref("尚無保存紀錄。");
  const evidenceState = ref<"success" | "error" | "">("");
  const toolTrace = ref<ToolTrace | null>(null);
  const traceOpen = ref(false);
  let statusTimer: number | undefined;

  const canSave = computed(() => semesterPattern.test(semester.value.trim()) && !saving.value);

  function showToolCallStatus(message: string, state: "running" | "success" | "error") {
    if (statusTimer !== undefined) window.clearTimeout(statusTimer);
    toolCallStatus.value = message;
    toolCallState.value = state;
    if (state !== "running") {
      statusTimer = window.setTimeout(() => {
        toolCallStatus.value = "";
        toolCallState.value = "";
      }, 1800);
    }
  }

  function requestId() {
    return `vue-${globalThis.crypto?.randomUUID?.() ?? Date.now()}`;
  }

  function errorFrom(cause: unknown) {
    if (cause instanceof ApiError && cause.payload && typeof cause.payload === "object") {
      const payload = cause.payload as { error?: ToolCallError; trace?: ToolTrace };
      return {
        code: payload.error?.code || cause.code,
        message: payload.error?.message || cause.message,
        trace: payload.trace || null,
      };
    }
    return {
      code: "TOOL_CALL_FAILED",
      message: cause instanceof Error ? cause.message : "工具呼叫失敗。",
      trace: null,
    };
  }

  async function save() {
    if (!canSave.value) return;
    saving.value = true;
    resultMessage.value = "正在保存修課規劃…";
    evidenceStatus.value = "工具呼叫中…";
    evidenceState.value = "";
    toolTrace.value = null;
    traceOpen.value = false;
    showToolCallStatus("工具呼叫中 · save_plan_draft", "running");

    try {
      const response = await savePlanDraft({
        request_id: requestId(),
        course_id: courseId,
        semester: semester.value.trim(),
        plan_note: planNote.value.trim(),
      });
      savedDraft.value = response.result;
      toolTrace.value = response.trace;
      traceOpen.value = true;
      evidenceState.value = "success";
      evidenceStatus.value = `工具完成 · save_plan_draft（${response.result.draft_id}）`;
      resultMessage.value = `修課規劃已保存至服務所在的電腦，編號：${response.result.draft_id}。`;
      showToolCallStatus("工具完成 · save_plan_draft", "success");
      semester.value = "116-1";
      planNote.value = "";
    } catch (cause) {
      const failure = errorFrom(cause);
      toolTrace.value = failure.trace;
      traceOpen.value = Boolean(failure.trace);
      evidenceState.value = "error";
      evidenceStatus.value = `工具停止 · ${failure.code}：${failure.message}`;
      resultMessage.value =
        cause instanceof ApiError
          ? `修課規劃保存失敗：${failure.message} 本次輸入仍保留。`
          : `修課規劃保存狀態未知：${failure.message} 請勿直接重試；本次輸入仍保留。`;
      showToolCallStatus(`工具停止 · ${failure.code}`, "error");
    } finally {
      saving.value = false;
    }
  }

  function setTraceOpen(open: boolean) {
    traceOpen.value = open;
  }

  return {
    courseId,
    savedDraft,
    semester,
    planNote,
    saving,
    toolCallStatus,
    toolCallState,
    resultMessage,
    evidenceStatus,
    evidenceState,
    toolTrace,
    traceOpen,
    canSave,
    save,
    setTraceOpen,
  };
});
