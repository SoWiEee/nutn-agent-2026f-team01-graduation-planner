<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { ref } from "vue";
import { decideAgentMemoryProposal, proposeAgentMemory } from "../api";
import type { AgentMemoryResult } from "../types";

const emit = defineEmits<{ decided: [reply: string] }>();
const proposal = ref<AgentMemoryResult | null>(null);
const busy = ref(false);
let sessionId: string | undefined;

// Only a message that states, corrects or withdraws a preference is sent for interpretation.
const PREFERENCE = /偏好|喜歡|有興趣|感興趣|沒興趣|不感興趣|撤回/;

/** Ask Gemini whether this chat message changes a saved interest; nothing is saved here. */
async function consider(text: string, gemini: boolean) {
  if (!gemini || busy.value || proposal.value || !PREFERENCE.test(text)) return;
  busy.value = true;
  try {
    const result = await proposeAgentMemory(text, sessionId, true);
    sessionId = result.session_id;
    if (result.status === "pending_approval" && result.proposal_id) proposal.value = result;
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
}

defineExpose({ consider, reset, busy, proposal });
</script>

<template>
  <section v-if="proposal" class="agent-memory-proposal" aria-label="偏好記憶提案">
    <p class="agent-memory-status">要記住這個偏好嗎？批准前不會寫入。</p>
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
</template>

<style scoped>
.agent-memory-proposal {
  padding: 12px 0;
  border-top: 1px solid var(--rule);
}
.agent-memory-status {
  margin: 0 0 8px;
  font-weight: 600;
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
