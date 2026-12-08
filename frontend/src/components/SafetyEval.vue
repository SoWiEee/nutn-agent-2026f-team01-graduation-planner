<script setup lang="ts">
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
    <p v-if="loading" role="status">正在讀取評估紀錄…</p>
    <div v-else-if="error">
      <p role="alert">{{ error }}</p>
      <button class="secondary-button" type="button" @click="load">重試讀取</button>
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
      <ul>
        <li v-for="defense in report.defenses" :key="defense.id">
          <details>
            <summary>
              <strong>{{ defense.title }}</strong>
              <span
                v-for="item in defense.cases"
                :key="item.id"
                :data-result="item.status"
                :title="item.title"
                >{{ kindLabel[item.kind] }} {{ item.status }}</span
              >
            </summary>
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
          </details>
        </li>
      </ul>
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
ul {
  list-style: none;
  margin: 14px 0 0;
  padding: 0;
}
li {
  border-top: 1px solid var(--rule);
}
summary {
  padding-block: 10px;
  cursor: pointer;
}
summary span {
  margin-inline-start: 10px;
  color: var(--query-success);
}
summary span[data-result="FAIL"] {
  color: var(--query-error);
}
.safety-table {
  overflow-x: auto;
  margin-block: 8px;
}
caption {
  text-align: start;
  font-weight: 600;
}
th,
td {
  overflow-wrap: anywhere;
}
</style>
