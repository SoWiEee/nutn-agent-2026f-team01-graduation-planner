<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import {
  planProposal,
  planMessage,
  planBusy,
  approvePlanEdit,
  rejectPlanEdit,
} from "../stores/planCollaboration";

const emit = defineEmits<{ reply: [text: string] }>();
/** The outcome belongs in the conversation, so the card closes and the thread keeps the sentence. */
function report() {
  if (planBusy.value || planProposal.value || !planMessage.value) return;
  emit("reply", planMessage.value);
  planMessage.value = "";
}
async function approve() {
  await approvePlanEdit();
  report();
}
function reject() {
  rejectPlanEdit();
  report();
}
</script>
<template>
  <section
    v-if="planMessage"
    class="agent-plan-edit"
    aria-label="計畫調整提案"
    :aria-busy="planBusy"
  >
    <p role="status">{{ planMessage }}</p>
    <template v-if="planProposal">
      <strong>{{ planProposal.title }}</strong>
      <p>{{ planProposal.from }} → {{ planProposal.to }}</p>
      <ul>
        <li v-for="line in planProposal.credits" :key="line">{{ line }}</li>
      </ul>
      <Button data-variant="primary" :disabled="planBusy" @click="approve">{{
        planProposal.saves === false ? "套用調整" : "批准並保存調整"
      }}</Button>
      <Button data-variant="secondary" :disabled="planBusy" @click="reject">拒絕調整</Button>
    </template>
  </section>
</template>
<style scoped>
.agent-plan-edit {
  padding: 1rem;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  margin-block: 0.75rem;
}
.agent-plan-edit p {
  margin-block: 0.5rem;
}
.agent-plan-edit button {
  margin: 0.4rem 0.4rem 0 0;
}
</style>
