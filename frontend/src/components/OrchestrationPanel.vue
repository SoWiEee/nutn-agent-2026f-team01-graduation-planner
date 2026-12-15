<script setup lang="ts">
import { Radio, RadioGroup, RadioIndicator } from "@ui-sdk/vue/radio";
import type { AskExecutor, Orchestration } from "../types";

defineProps<{
  modelValue: AskExecutor;
  disabled: boolean;
  orchestration: Orchestration | null;
  resultsOnly?: boolean;
}>();
const emit = defineEmits<{ "update:modelValue": [value: AskExecutor] }>();

function changeExecutor(value: string | null) {
  if (value === "manual" || value === "langgraph") emit("update:modelValue", value);
}
</script>

<template>
  <section class="orchestration-panel" aria-label="問答執行方式與紀錄">
    <fieldset v-if="!resultsOnly" :disabled="disabled">
      <legend id="executor-legend">下一次提問的執行方式</legend>
      <RadioGroup
        class="executor-choices"
        name="ask-executor"
        aria-labelledby="executor-legend"
        :value="modelValue"
        @value-change="changeExecutor"
      >
        <label>
          <Radio value="manual"><RadioIndicator /></Radio>
          Manual
        </label>
        <label>
          <Radio value="langgraph"><RadioIndicator /></Radio>
          LangGraph
        </label>
      </RadioGroup>
    </fieldset>
    <p v-if="!resultsOnly" class="panel-note">
      切換只影響下一次提問，不會立即執行。啟用 Gemini 時送出提問會使用模型額度。
    </p>

    <div v-if="resultsOnly && orchestration" class="run-result">
      <h3>最近一次結果 · {{ orchestration.executor }}</h3>
      <dl>
        <div>
          <dt>執行編號</dt>
          <dd>{{ orchestration.run_id }}</dd>
        </div>
        <div>
          <dt>框架版本</dt>
          <dd>{{ orchestration.framework_version ?? "不適用" }}</dd>
        </div>
        <div>
          <dt>總耗時</dt>
          <dd>{{ orchestration.elapsed_ms }} ms</dd>
        </div>
        <div>
          <dt>停止原因</dt>
          <dd>{{ orchestration.stop_reason }}</dd>
        </div>
        <div>
          <dt>模型請求</dt>
          <dd>{{ orchestration.model_requests }}</dd>
        </div>
        <div>
          <dt>重試</dt>
          <dd>
            {{ orchestration.retries ?? (orchestration.model_requests === 0 ? 0 : "未提供") }}
          </dd>
        </div>
      </dl>
      <div class="node-table-wrap">
        <table>
          <caption>
            本次節點執行順序
          </caption>
          <thead>
            <tr>
              <th scope="col">順序</th>
              <th scope="col">節點</th>
              <th scope="col">狀態</th>
              <th scope="col">耗時</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(node, index) in orchestration.nodes" :key="index">
              <td>{{ index + 1 }}</td>
              <td>{{ node.name }}</td>
              <td>{{ node.status }}</td>
              <td>{{ node.elapsed_ms }} ms</td>
            </tr>
            <tr v-if="!orchestration.nodes.length">
              <td colspan="4">本次沒有節點紀錄。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<style scoped>
.orchestration-panel {
  margin-top: 18px;
  padding: 16px 18px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  corner-shape: superellipse(1.5);
  background: var(--surface);
  font-size: var(--text-sm);
}
fieldset {
  border: 0;
  padding: 0;
  margin: 0;
}
legend {
  font-weight: 700;
  color: var(--ink);
  margin-bottom: 8px;
}
.executor-choices {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.executor-choices label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 6px 18px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  color: var(--ink);
  cursor: pointer;
}
.executor-choices label:has([data-checked]) {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.executor-choices label :deep([data-slot="radio"]) {
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  padding: 0;
  border: 1px solid var(--rule);
  border-radius: 50%;
  background: var(--surface);
}
.executor-choices label :deep([data-slot="radio"][data-checked]) {
  border-color: var(--accent);
}
.executor-choices label :deep([data-slot="radio-indicator"]) {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--accent);
}
fieldset:disabled label {
  opacity: 0.6;
  cursor: not-allowed;
}
.panel-note {
  margin-top: 8px;
  color: var(--muted);
}
.run-result {
  border-top: 1px solid var(--rule);
  margin-top: 16px;
  padding-top: 16px;
}
.run-result h3 {
  font-size: var(--text-md);
  margin-bottom: 12px;
}
.run-result dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 8px 16px;
}
.run-result dt {
  color: var(--muted);
}
.run-result dd {
  margin: 0;
  overflow-wrap: anywhere;
  font-variant-numeric: tabular-nums;
}
.node-table-wrap {
  overflow-x: auto;
  margin-top: 16px;
}
table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-variant-numeric: tabular-nums;
}
caption {
  text-align: left;
  font-weight: 700;
  padding-bottom: 8px;
}
th,
td {
  padding: 8px 12px 8px 0;
  border-bottom: 1px solid var(--rule);
  white-space: nowrap;
}
th {
  color: var(--muted);
  font-weight: 600;
}
</style>
