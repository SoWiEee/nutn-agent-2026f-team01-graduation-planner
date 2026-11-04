import type { ToolTrace } from "./types";

function record(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

export function safeToolTrace(trace: ToolTrace): string {
  const proposal = record(trace.model_proposal);
  const result = record(trace.tool_result);
  const response = record(trace.function_response);
  return JSON.stringify(
    {
      tool: typeof proposal?.name === "string" ? proposal.name : "unknown",
      host_validation: typeof trace.host_validation === "string" ? trace.host_validation : null,
      outcome: response?.error ? "error" : response?.result ? "returned" : "unknown",
      persisted: typeof result?.persisted === "boolean" ? result.persisted : undefined,
      replayed: typeof result?.replayed === "boolean" ? result.replayed : undefined,
      stop_code: trace.stop_code ?? null,
      retries: trace.retries ?? 0,
      max_retries: trace.max_retries ?? 0,
    },
    null,
    2,
  );
}
