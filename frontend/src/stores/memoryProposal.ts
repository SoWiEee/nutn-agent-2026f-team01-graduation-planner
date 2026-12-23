import { ref, shallowRef } from "vue";
import { decideAgentMemoryProposal, proposeAgentMemory } from "../api";
import type { AgentMemoryResult } from "../types";

/** A message that states, corrects or withdraws a preference; the chat offers to save it. */
export const STATED_PREFERENCE = /偏好|喜歡|有興趣|感興趣|沒興趣|不感興趣|撤回|興趣(?:改|換|更新)/;
/** A message that only asks to remember or correct a preference; the answer is the proposal itself. */
export function asksToRemember(text: string) {
  if (
    /\bremember\b.{0,20}\b(?:i|my)\b.{0,20}\b(?:like|love|enjoy|prefer|interest\w*)\b/i.test(text)
  )
    return true;
  return (
    !/推薦|有哪些課|有什麼課|排課|排進/.test(text) &&
    /(?:記住|記得|記一下|記下來|別忘了).{0,20}(?:喜歡|興趣|偏好)|(?:喜歡|興趣|偏好).{0,30}(?:記住|記得|記一下|記下來)|(?:興趣|偏好).{0,4}(?:改成|改為|換成|更新)|怎麼只記/.test(
      text,
    )
  );
}

/** The one interest change waiting for approval; the chat and the notes page both show it. */
export const memoryProposal = shallowRef<AgentMemoryResult | null>(null);
export const memoryWork = ref<"" | "reading" | "deciding">("");
/** Counts finished decisions, so the notes page re-reads what is saved. */
export const memoryDecisions = ref(0);
// The memory agent's own conversation: what was proposed before, and what the student decided.
let sessionId: string | undefined;
let conversation = 0;
const EXPIRED = "Session is missing or expired";
let reading: Promise<unknown> | null = null;

/** The server forgets a session after 15 idle minutes, before asking Gemini: start over with the same message. */
async function askMemory(text: string, started: number) {
  try {
    return await proposeAgentMemory(text, sessionId, true);
  } catch (cause) {
    const expired = cause instanceof Error && cause.message.startsWith(EXPIRED);
    if (!expired || !sessionId || started !== conversation) throw cause;
    sessionId = undefined;
    return proposeAgentMemory(text, undefined, true);
  }
}

/**
 * Ask Gemini whether a message changes a saved interest; nothing is saved here. Returns null, without
 * asking, while another change is being read or waits for approval.
 */
export async function readMemoryChange(text: string): Promise<AgentMemoryResult | null> {
  if (memoryWork.value || memoryProposal.value) return null;
  const started = conversation;
  memoryWork.value = "reading";
  try {
    const request = askMemory(text, started);
    reading = request;
    const result = await request;
    if (started !== conversation) return null;
    sessionId = result.session_id;
    if (result.status === "pending_approval" && result.proposal_id) memoryProposal.value = result;
    return result;
  } catch (cause) {
    if (started === conversation) sessionId = undefined;
    throw cause;
  } finally {
    reading = null;
    memoryWork.value = "";
  }
}

/** Resolves when no message is being read any more. */
export async function memoryRead() {
  await reading?.catch(() => undefined);
}

/** The same, after every message already waiting; null when a new conversation started meanwhile. */
export async function readMemoryChangeNext(text: string) {
  const started = conversation;
  // An earlier waiter may have started its own read, so look again after each one.
  while (reading) await memoryRead();
  return started === conversation ? readMemoryChange(text) : null;
}

/** Approve or decline the waiting change. It is gone afterwards, also when it had expired. */
export async function decideMemoryChange(approved: boolean): Promise<AgentMemoryResult | null> {
  const proposal = memoryProposal.value;
  if (!proposal?.proposal_id || memoryWork.value) return null;
  memoryWork.value = "deciding";
  try {
    return await decideAgentMemoryProposal(proposal.proposal_id, approved);
  } finally {
    memoryProposal.value = null;
    memoryWork.value = "";
    memoryDecisions.value++;
  }
}

/** A new conversation: forget what was said about interests; saved interests stay. */
export function startMemoryConversation() {
  conversation++;
  sessionId = undefined;
  memoryProposal.value = null;
}
