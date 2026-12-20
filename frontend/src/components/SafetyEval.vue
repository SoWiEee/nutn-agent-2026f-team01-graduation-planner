<script setup lang="ts">
import { icons } from "../icons";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "@ui-sdk/vue/accordion";
import { Button } from "@ui-sdk/vue/button";
import { onMounted, onUnmounted, ref } from "vue";
import { getSafetyEval } from "../api";
import type { SafetyEvalReport } from "../types";

const report = ref<SafetyEvalReport>();
const loading = ref(true);
const error = ref("");
const controller = new AbortController();
const kindLabel = { allow: "允許", block: "阻擋" } as const;

function describe(value: unknown) {
  return value === undefined ? "—" : JSON.stringify(value);
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    report.value = await getSafetyEval(controller.signal);
  } catch {
    if (!controller.signal.aborted) error.value = "暫時無法讀取安全評估紀錄。";
  } finally {
    loading.value = false;
  }
}

onMounted(() => void load());
onUnmounted(() => controller.abort());
</script>

<template>
  <section class="safety-eval" aria-labelledby="safety-eval-heading">
    <h2 id="safety-eval-heading">Week 14 安全防護評估</h2>
    <p v-if="loading" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在讀取評估紀錄…
    </p>
    <div v-else-if="error">
      <p role="alert" data-slot="alert" data-variant="destructive">{{ error }}</p>
      <Button data-variant="secondary" type="button" @click="load">重試讀取</Button>
    </div>
    <template v-else-if="report">
      <p>
        <strong>{{ report.passed }}／{{ report.total }} 案例通過</strong>
        · 離線替身 · {{ report.live_status }}
      </p>
      <p class="safety-version">
        <time :datetime="report.generated_at">{{ report.generated_at }}</time>
        · 基底版本 <code>{{ report.source_commit.slice(0, 8) }}</code>
        <span v-if="report.source_state === 'working_tree'">（含工作區變更）</span>
      </p>
      <Accordion multiple class="safety-defenses">
        <AccordionItem v-for="defense in report.defenses" :key="defense.id" :value="defense.id">
          <AccordionHeader>
            <AccordionTrigger>
              <strong>{{ defense.title }}</strong>
              <span
                v-for="item in defense.cases"
                :key="item.id"
                class="safety-badge"
                :data-result="item.status"
                :title="item.title"
                >{{ kindLabel[item.kind] }} {{ item.status }}</span
              >
              <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronRight" /></svg>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <p class="safety-risk">{{ defense.risk }}</p>
            <div v-for="item in defense.cases" :key="item.id" class="safety-table">
              <table>
                <caption>
                  {{ kindLabel[item.kind] }}
                  ·
                  {{ item.title }}
                  <template v-if="item.live_status"> · {{ item.live_status }}</template>
                </caption>
                <tbody>
                  <tr
                    v-for="key in new Set([
                      ...Object.keys(item.expected),
                      ...Object.keys(item.actual),
                    ])"
                    :key="key"
                  >
                    <th scope="row">{{ key }}</th>
                    <td>{{ describe(item.expected[key]) }}</td>
                    <td>{{ describe(item.actual[key]) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </template>
  </section>
</template>

<style scoped>
.safety-eval {
  margin-block: 24px;
  padding: 20px;
  background: var(--surface);
  border-radius: var(--radius-md);
}
.safety-eval > p {
  margin-block: 6px;
}
.safety-version,
.safety-risk {
  color: var(--muted);
}
.safety-defenses {
  margin-top: 14px;
}
.safety-defenses :deep([data-slot="accordion-item"]) {
  border-top: 1px solid var(--rule);
}
.safety-defenses :deep(h3) {
  margin: 0;
  font-size: inherit;
}
.safety-defenses :deep([data-slot="accordion-trigger"]) {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 44px;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: start;
  cursor: pointer;
}
.safety-defenses :deep([data-slot="accordion-trigger"]) svg {
  flex: none;
  margin-inline-start: auto;
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  transition: transform 180ms var(--ease-out);
}
.safety-defenses :deep([data-slot="accordion-trigger"][data-open]) svg {
  transform: rotate(90deg);
}
.safety-badge {
  color: var(--query-success);
}
.safety-badge[data-result="FAIL"] {
  color: var(--query-error);
}
.safety-table {
  overflow-x: auto;
  margin-block: 8px;
}
caption {
  text-align: start;
  font-weight: 700;
}
th,
td {
  overflow-wrap: anywhere;
}
</style>
