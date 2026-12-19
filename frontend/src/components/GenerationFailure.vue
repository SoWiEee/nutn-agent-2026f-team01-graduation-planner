<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { computed } from "vue";
import { generationFailureMessage, selectedFailedEvidence } from "../answerPresentation";
import type { AskResponse } from "../types";

const props = defineProps<{ response: AskResponse; sourceUrl: string }>();
const emit = defineEmits<{ retry: []; edit: [] }>();
const evidence = computed(() => selectedFailedEvidence(props.response));
</script>

<template>
  <section class="recovery" aria-label="Gemini 查詢失敗">
    <h3>這次沒有已核對的回答</h3>
    <p class="query-error">{{ generationFailureMessage(response) }}</p>
    <p>原問題已保留。可以重新查詢或修改問題；重新查詢會再次使用 Gemini 額度。</p>
    <div v-if="evidence.length" aria-label="本機課綱證據">
      <h4>本機課綱證據</h4>
      <p>以下是已收錄的公開課綱片段，不是已驗證的 Gemini 回答。</p>
      <ul>
        <li v-for="candidate in evidence" :key="candidate.chunk_id">
          {{ candidate.locator }}：{{ candidate.text }}
        </li>
      </ul>
      <a class="source-button" :href="sourceUrl" target="_blank" rel="noopener noreferrer"
        >查看官方課綱</a
      >
    </div>
    <div class="result-actions">
      <Button data-variant="secondary" type="button" @click="emit('retry')">重新查詢</Button>
      <Button data-variant="secondary" type="button" @click="emit('edit')">修改問題</Button>
    </div>
  </section>
</template>
