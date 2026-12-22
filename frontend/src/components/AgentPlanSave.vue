<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { icons } from "../icons";
import { ref } from "vue";
import { proposePlanSave } from "../api";
import { planSaveTarget } from "../stores/planSave";
import type { PlanSaveProposal } from "../types";

const emit = defineEmits<{ reply: [text: string] }>();
const proposal = ref<PlanSaveProposal | null>(null);
const busy = ref(false);

/** A request to save the plan on screen; the planner's save runs only after the button. */
function asksToSave(text: string) {
  return /保存|儲存|存起來|存下來|存檔|存一下/.test(text) && text.includes("計畫");
}

async function handle(text: string, gemini: boolean): Promise<boolean> {
  if (!asksToSave(text)) return false;
  if (busy.value) return true;
  const summary = planSaveTarget.value?.summary();
  if (!summary) {
    emit("reply", "目前沒有可以保存的試排。先到「修課計畫」產生候選計畫，再跟我說保存。");
    return true;
  }
  busy.value = true;
  proposal.value = null;
  try {
    const result = await proposePlanSave(text, summary, gemini);
    if (result.status === "pending_approval") proposal.value = result;
    else emit("reply", result.message);
  } catch {
    emit("reply", "保存提案暫時無法建立，計畫沒有保存；可以直接在修課計畫按「保存計畫」。");
  } finally {
    busy.value = false;
  }
  return true;
}

async function decide(approved: boolean) {
  const current = proposal.value;
  if (!current?.title || busy.value) return;
  if (!approved) {
    proposal.value = null;
    emit("reply", "好，計畫沒有保存。");
    return;
  }
  busy.value = true;
  try {
    const ok = (await planSaveTarget.value?.save(current.title)) ?? false;
    emit(
      "reply",
      ok
        ? `已保存「${current.title}」到這台電腦。沒有送出選課，也沒有傳送至 Gemini。`
        : "保存沒有完成，計畫保留在畫面上；請在修課計畫查看原因後再試。",
    );
  } finally {
    proposal.value = null;
    busy.value = false;
  }
}

function reset() {
  proposal.value = null;
}

defineExpose({ handle, reset, busy, proposal });
</script>

<template>
  <section v-if="proposal" class="agent-plan-save" aria-label="保存計畫提案">
    <p class="agent-plan-save-status">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.save" /></svg>
      <span
        >{{
          proposal.update ? "要保存這份計畫的修改嗎？" : "要保存這份計畫嗎？"
        }}按「保存」前不會寫入。</span
      >
    </p>
    <dl>
      <div>
        <dt>名稱</dt>
        <dd>{{ proposal.title }}</dd>
      </div>
      <div>
        <dt>內容</dt>
        <dd>{{ proposal.term_count }} 學期 · {{ proposal.course_count }} 門課</dd>
      </div>
    </dl>
    <Button data-variant="primary" type="button" :disabled="busy" @click="decide(true)">{{
      busy ? "保存中…" : "保存"
    }}</Button>
    <Button data-variant="secondary" type="button" :disabled="busy" @click="decide(false)"
      >先不要</Button
    >
  </section>
</template>

<style scoped>
.agent-plan-save {
  padding: 12px 8px;
  border-top: 1px solid var(--rule);
}
.agent-plan-save-status {
  display: flex;
  gap: 8px;
  margin: 0 0 8px;
  font-weight: 700;
}
.agent-plan-save-status svg {
  color: var(--accent);
}
.agent-plan-save dl {
  margin: 0 0 8px;
  display: grid;
  gap: 4px;
}
.agent-plan-save dl > div {
  display: flex;
  gap: 8px;
}
.agent-plan-save dt {
  color: var(--muted);
  flex-shrink: 0;
}
.agent-plan-save dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.agent-plan-save button {
  margin: 4px 8px 0 0;
}
</style>
