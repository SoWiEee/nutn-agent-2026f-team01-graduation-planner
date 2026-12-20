<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { onMounted, onUnmounted, ref } from "vue";
import { getGeminiBenchmark, getStudentBenchmark } from "../api";
import type { GeminiBenchmarkReport, StudentBenchmarkReport } from "../types";
import UiDisclosure from "./UiDisclosure.vue";

const report = ref<StudentBenchmarkReport>();
const loading = ref(true);
const error = ref("");
const controller = new AbortController();
const live = ref<GeminiBenchmarkReport>();
const liveLoading = ref(true);

function describe(value: unknown) {
  return value === undefined ? "—" : JSON.stringify(value);
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    report.value = await getStudentBenchmark(controller.signal);
  } catch {
    if (!controller.signal.aborted) error.value = "暫時無法讀取已保存的評估紀錄。";
  } finally {
    loading.value = false;
  }
}

async function loadLive() {
  liveLoading.value = true;
  try {
    live.value = await getGeminiBenchmark(controller.signal);
  } catch {
    live.value = undefined;
  } finally {
    liveLoading.value = false;
  }
}

onMounted(() => {
  void load();
  void loadLive();
});
onUnmounted(() => controller.abort());
</script>

<template>
  <section class="student-benchmark" aria-labelledby="student-benchmark-heading">
    <h2 id="student-benchmark-heading">Week 13 學生流程評估</h2>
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
        · 離線基準
      </p>
      <p class="benchmark-version">
        <time :datetime="report.generated_at">{{ report.generated_at }}</time>
        · 基底版本 <code>{{ report.source_commit.slice(0, 8) }}</code>
        <span v-if="report.source_state === 'working_tree'">（含工作區變更）</span>
      </p>
      <ul>
        <li v-for="item in report.cases" :key="item.id">
          <UiDisclosure>
            <template #summary>
              <strong>{{ item.title }}</strong>
              <span :data-result="item.status">{{ item.status }} · {{ item.elapsed_ms }} ms</span>
            </template>
            <div class="benchmark-table">
              <table>
                <thead>
                  <tr>
                    <th scope="col">檢查項目</th>
                    <th scope="col">預期</th>
                    <th scope="col">實際</th>
                  </tr>
                </thead>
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
            <pre
              v-if="item.evidence"
            ><code>{{ JSON.stringify(item.evidence, null, 2) }}</code></pre>
          </UiDisclosure>
        </li>
      </ul>
    </template>
    <section class="live-benchmark" aria-labelledby="gemini-benchmark-heading">
      <h3 id="gemini-benchmark-heading">Gemini 真實評估</h3>
      <p v-if="liveLoading" role="status">
        <span data-slot="spinner" data-size="sm" aria-hidden="true"
          ><span data-slot="spinner-ring"></span></span
        >正在讀取 Gemini 紀錄…
      </p>
      <p v-else-if="!live">無法讀取已保存的 Gemini 實測紀錄。</p>
      <template v-else>
        <p>
          <strong>{{ live.status }} · {{ live.passed }}／{{ live.total }} 次符合條件</strong>
          · {{ live.model }} · {{ live.executor }} · 每案 {{ live.attempts_per_case }} 次
        </p>
        <p class="benchmark-version">
          <time :datetime="live.generated_at">{{ live.generated_at }}</time>
          · 基底版本 <code>{{ live.source_commit.slice(0, 8) }}</code>
        </p>
        <ul>
          <li v-for="item in live.cases" :key="item.id">
            <UiDisclosure>
              <template #summary>{{ item.question }}</template>
              <ol>
                <li v-for="(attempt, index) in item.attempts" :key="index">
                  <strong>{{ attempt.status }}</strong> · {{ attempt.elapsed_ms }} ms
                  <pre><code>{{ JSON.stringify(attempt.actual, null, 2) }}</code></pre>
                </li>
              </ol>
            </UiDisclosure>
          </li>
        </ul>
      </template>
    </section>
  </section>
</template>

<style scoped>
.student-benchmark {
  margin-block: 24px;
  padding: 20px;
  background: var(--surface);
  border-radius: var(--radius-md);
}
.student-benchmark > p {
  margin-block: 6px;
}
.benchmark-version {
  color: var(--muted);
}
.live-benchmark {
  margin-top: 24px;
}
ul {
  list-style: none;
  margin: 14px 0 0;
  padding: 0;
}
li {
  border-top: 1px solid var(--rule);
}
:deep(.ui-disclosure-trigger) {
  padding-block: 10px;
  cursor: pointer;
}
:deep(.ui-disclosure-trigger) span {
  margin-inline-start: 10px;
  color: var(--query-success);
}
:deep(.ui-disclosure-trigger) span[data-result="FAIL"] {
  color: var(--query-error);
}
.benchmark-table {
  overflow-x: auto;
  margin-block: 8px;
}
th,
td {
  overflow-wrap: anywhere;
}
pre {
  overflow-x: auto;
  padding: 8px;
  background: var(--paper);
}
</style>
