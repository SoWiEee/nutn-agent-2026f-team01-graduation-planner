<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { icons } from "../icons";
import { ref } from "vue";
import { decideAgentMemoryProposal, proposeAgentMemory } from "../api";
import { chatMemoryChanges, STATED_PREFERENCE } from "../stores/planSelection";
import type { AgentMemoryResult } from "../types";

const emit = defineEmits<{ decided: [reply: string] }>();
const proposal = ref<AgentMemoryResult | null>(null);
const note = ref("");
const busy = ref(false);
let sessionId: string | undefined;

/** Ask Gemini whether this chat message changes a saved interest; nothing is saved here. */
async function consider(text: string, gemini: boolean) {
  note.value = "";
  if (!gemini || busy.value || proposal.value || !STATED_PREFERENCE.test(text)) return;
  busy.value = true;
  try {
    const result = await proposeAgentMemory(text, sessionId, true);
    sessionId = result.session_id;
    if (result.status === "pending_approval" && result.proposal_id) proposal.value = result;
    else if (result.status === "unchanged" && result.action === "add")
      note.value = "這項偏好之前就記住了，不用再批准一次。";
  } catch {
    // An expired memory session starts over next time; the chat answer is unaffected.
    sessionId = undefined;
  } finally {
    busy.value = false;
  }
}

async function decide(approved: boolean) {
  const current = proposal.value;
  if (!current?.proposal_id || busy.value) return;
  busy.value = true;
  try {
    await decideAgentMemoryProposal(current.proposal_id, approved);
    if (approved) chatMemoryChanges.value++;
    const after = current.candidate_interests?.map((item) => item.value).join("、") ?? "";
    emit(
      "decided",
      !approved
        ? "好，偏好記憶沒有變更。"
        : current.action === "revoke"
          ? "已移除這項偏好；按「新對話」後，Agent 就不會再參考它。"
          : `已記住：${after}。按「新對話」後，Agent 會參考這些偏好。`,
    );
  } catch {
    emit("decided", "偏好記憶沒有更新，提案可能已過期；請再說一次你的偏好。");
  } finally {
    proposal.value = null;
    busy.value = false;
  }
}

function reset() {
  sessionId = undefined;
  proposal.value = null;
  note.value = "";
}

/** The message is only about remembering, so say in the chat what became of it. */
async function remember(text: string, gemini: boolean): Promise<string> {
  if (proposal.value)
    return "下面這張還在等你決定。按「批准並記住」或「不要記住」之後，再告訴我要改成什麼。";
  if (!gemini) return "要從對話記住偏好，需要先開啟 Gemini 來判讀；現在沒有寫入任何內容。";
  note.value = "";
  busy.value = true;
  try {
    const result = await proposeAgentMemory(text, sessionId, true);
    sessionId = result.session_id;
    if (result.status === "pending_approval" && result.proposal_id) {
      proposal.value = result;
      return "要記住的內容列在下面，按「批准並記住」才會寫入。";
    }
    if (result.status === "unchanged") return "這項偏好之前就記住了，不用再批准一次。";
    return `${result.message}想記住的話，直接說「記住我喜歡…」就可以。`;
  } catch {
    sessionId = undefined;
    return "偏好記憶暫時無法判讀，沒有寫入任何內容；請再說一次。";
  } finally {
    busy.value = false;
  }
}

defineExpose({ consider, remember, reset, busy, proposal });
</script>

<template>
  <section v-if="proposal" class="agent-memory-proposal" aria-label="偏好記憶提案">
    <p class="agent-memory-status">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.brain" /></svg>
      <span>要記住這個偏好嗎？批准前不會寫入。</span>
    </p>
    <dl>
      <div>
        <dt>目前</dt>
        <dd>{{ proposal.interest || "尚無偏好" }}</dd>
      </div>
      <div>
        <dt>批准後</dt>
        <dd>
          {{ proposal.candidate_interests?.map((item) => item.value).join("、") || "沒有偏好" }}
        </dd>
      </div>
    </dl>
    <Button data-variant="primary" type="button" :disabled="busy" @click="decide(true)">{{
      proposal.action === "revoke" ? "批准移除" : "批准並記住"
    }}</Button>
    <Button data-variant="secondary" type="button" :disabled="busy" @click="decide(false)"
      >不要記住</Button
    >
  </section>
  <p v-else-if="note" class="agent-memory-note" role="status">{{ note }}</p>
</template>

<style scoped>
.agent-memory-proposal {
  padding: 12px 8px;
  border-top: 1px solid var(--rule);
}
.agent-memory-note {
  margin: 0;
  padding: 8px;
  color: var(--muted);
  font-size: var(--text-sm);
}
.agent-memory-status {
  display: flex;
  gap: 8px;
  margin: 0 0 8px;
  font-weight: 700;
}
.agent-memory-status svg {
  color: var(--accent);
}
.agent-memory-proposal dl {
  margin: 0 0 8px;
  display: grid;
  gap: 4px;
}
.agent-memory-proposal dl > div {
  display: flex;
  gap: 8px;
}
.agent-memory-proposal dt {
  color: var(--muted);
  flex-shrink: 0;
}
.agent-memory-proposal dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.agent-memory-proposal button {
  margin: 4px 8px 0 0;
}
</style>
