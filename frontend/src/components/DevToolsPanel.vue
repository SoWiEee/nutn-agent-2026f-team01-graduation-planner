<script setup lang="ts">
import { ref } from "vue";
import { getMeta, getPreferences, getTools, routeAgentRequest } from "../api";
import type { AgentRouteResponse, UserPreferences } from "../types";

type DevTab = "route" | "memory" | "tools";
const activeTab = ref<DevTab>("route");
const routeQuestion = ref("");
const routeResult = ref<AgentRouteResponse | null>(null);
const routeLoading = ref(false);
const routeError = ref("");
const preferences = ref<UserPreferences | null>(null);
const preferencesError = ref("");
const tools = ref<{ name: string; description: string; inputSchema: Record<string, unknown> }[]>(
  [],
);
const hostWrites = ref<string[]>([]);
const toolsError = ref("");
const memoryLoaded = ref(false);
const toolsLoaded = ref(false);

async function testRoute() {
  routeLoading.value = true;
  routeError.value = "";
  try {
    routeResult.value = await routeAgentRequest(routeQuestion.value.trim());
  } catch (cause) {
    routeResult.value = null;
    routeError.value = cause instanceof Error ? cause.message : "無法執行本機路由測試。";
  } finally {
    routeLoading.value = false;
  }
}

async function loadMemory() {
  preferencesError.value = "";
  try {
    preferences.value = await getPreferences();
    memoryLoaded.value = true;
  } catch (cause) {
    preferencesError.value = cause instanceof Error ? cause.message : "無法讀取偏好記憶。";
  }
}

async function loadTools() {
  toolsError.value = "";
  try {
    const [toolResponse, meta] = await Promise.all([getTools(), getMeta()]);
    tools.value = toolResponse.result?.tools ?? [];
    hostWrites.value = meta.tool_use?.host_writes ?? [];
    toolsLoaded.value = true;
  } catch (cause) {
    toolsError.value = cause instanceof Error ? cause.message : "無法讀取工具清單。";
  }
}

function selectTab(tab: DevTab) {
  activeTab.value = tab;
  if (tab === "memory" && !memoryLoaded.value) void loadMemory();
  if (tab === "tools" && !toolsLoaded.value) void loadTools();
}
</script>

<template>
  <section class="dev-tools-panel" aria-labelledby="dev-tools-heading">
    <header class="dev-tools-heading">
      <div>
        <h3 id="dev-tools-heading">Debug / Dev tools</h3>
        <p>只查看本次路由、已保存偏好與可用工具；不讀取修課紀錄，也不呼叫 Gemini。</p>
      </div>
      <span>本機唯讀檢視</span>
    </header>

    <nav class="dev-tools-tabs" aria-label="開發工具檢視">
      <button type="button" :aria-pressed="activeTab === 'route'" @click="selectTab('route')">
        ① 操作與結果
      </button>
      <button type="button" :aria-pressed="activeTab === 'memory'" @click="selectTab('memory')">
        ② 記憶回填
      </button>
      <button type="button" :aria-pressed="activeTab === 'tools'" @click="selectTab('tools')">
        ③ 工具證據
      </button>
    </nav>

    <section v-if="activeTab === 'route'" class="dev-tools-content" aria-label="本機路由測試">
      <form class="dev-route-form" @submit.prevent="testRoute">
        <label for="dev-route-question">測試需求分流（不會前往分支）</label>
        <textarea
          id="dev-route-question"
          v-model="routeQuestion"
          rows="2"
          maxlength="500"
          placeholder="例如：我想找和 3D 圖形相關的課程"
          :disabled="routeLoading"
        />
        <button type="submit" :disabled="routeLoading || !routeQuestion.trim()">
          {{ routeLoading ? "判斷中…" : "執行本機路由" }}
        </button>
      </form>
      <p v-if="routeError" class="dev-tools-error" role="alert">{{ routeError }}</p>
      <div v-if="routeResult" class="dev-route-result" role="status" aria-live="polite">
        <p>{{ routeResult.message }}</p>
        <ul v-if="routeResult.status === 'needs_clarification'">
          <li v-for="choice in routeResult.choices" :key="choice.intent">
            {{ choice.label }} · {{ choice.destination }}
          </li>
        </ul>
        <p v-else-if="routeResult.choice">
          分流：{{ routeResult.choice.label }} · {{ routeResult.choice.destination }}
        </p>
        <details>
          <summary>查看路由 trace</summary>
          <pre>{{ JSON.stringify(routeResult.trace, null, 2) }}</pre>
        </details>
      </div>
    </section>

    <section v-else-if="activeTab === 'memory'" class="dev-tools-content" aria-label="已保存偏好">
      <div class="dev-tools-actions">
        <p>記憶由使用者明確保存；可在「畢業進度」頁修改或清除。</p>
        <button type="button" @click="loadMemory">重新讀取</button>
      </div>
      <p v-if="preferencesError" class="dev-tools-error" role="alert">{{ preferencesError }}</p>
      <dl v-if="preferences" class="dev-memory-list">
        <div>
          <dt>偏好資料版本</dt>
          <dd>v{{ preferences.version }}</dd>
        </div>
        <div>
          <dt>興趣偏好</dt>
          <dd>{{ preferences.interest || "尚未保存" }}</dd>
        </div>
        <div>
          <dt>規劃設定</dt>
          <dd>
            {{ preferences.entry_year }} 入學 · 每學期 {{ preferences.max_credits }} 學分 ·
            {{ preferences.term_count }} 個學期
          </dd>
        </div>
      </dl>
    </section>

    <section v-else class="dev-tools-content" aria-label="工具清單與確認規則">
      <div class="dev-tools-actions">
        <p>此清單只列出已公開的工具介面；不會從此面板執行寫入。</p>
        <button type="button" @click="loadTools">重新讀取</button>
      </div>
      <p v-if="toolsError" class="dev-tools-error" role="alert">{{ toolsError }}</p>
      <ul v-if="tools.length" class="dev-tool-list">
        <li v-for="tool in tools" :key="tool.name">
          <strong>{{ tool.name }}</strong>
          <span>{{ tool.description }}</span>
          <details>
            <summary>輸入欄位</summary>
            <pre>{{ JSON.stringify(tool.inputSchema, null, 2) }}</pre>
          </details>
        </li>
      </ul>
      <div v-if="hostWrites.length" class="dev-write-boundary">
        <strong>需確認後才能寫入</strong>
        <span v-for="tool in hostWrites" :key="tool">{{ tool }}</span>
      </div>
      <p v-else-if="toolsLoaded && !tools.length">目前沒有可供 MCP 讀取的工具。</p>
    </section>
  </section>
</template>

<style scoped>
.dev-tools-panel {
  margin-top: 18px;
  padding: 16px 18px;
  border-top: 1px solid var(--rule);
  font-size: 14px;
}
.dev-tools-heading,
.dev-tools-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.dev-tools-heading h3 {
  font-size: 16px;
}
.dev-tools-heading p,
.dev-tools-actions p {
  color: var(--muted);
  font-size: 13px;
}
.dev-tools-heading > span {
  color: var(--muted);
  font-size: 12px;
  white-space: nowrap;
}
.dev-tools-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 14px 0;
}
.dev-tools-tabs button,
.dev-tools-content button {
  padding: 6px 10px;
  border: 1px solid var(--rule);
  border-radius: 6px;
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.dev-tools-tabs button[aria-pressed="true"] {
  background: var(--accent);
  color: var(--action-ink);
}
.dev-route-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px 12px;
}
.dev-route-form label {
  grid-column: 1 / -1;
  font-weight: 650;
}
.dev-route-form textarea {
  width: 100%;
  min-height: 64px;
  padding: 8px 10px;
  border: 1px solid var(--rule);
  border-radius: 6px;
  background: var(--paper);
  color: var(--ink);
}
.dev-tools-content {
  display: grid;
  gap: 12px;
}
.dev-tools-content details {
  margin-top: 6px;
}
.dev-tools-content summary {
  color: var(--accent);
}
.dev-tools-content pre {
  max-height: 220px;
  margin: 8px 0 0;
  padding: 10px;
  overflow: auto;
  background: var(--paper);
  border: 1px solid var(--rule);
  font: 12px/1.5 var(--font-mono);
  white-space: pre-wrap;
}
.dev-route-result,
.dev-tool-list li,
.dev-write-boundary {
  padding: 10px 12px;
  border-left: 3px solid var(--accent);
  background: var(--surface);
}
.dev-route-result ul,
.dev-tool-list {
  margin: 8px 0 0;
  padding-left: 20px;
}
.dev-memory-list {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 0;
}
.dev-memory-list > div {
  border-top: 1px solid var(--rule);
  padding-top: 8px;
}
.dev-memory-list dt,
.dev-tool-list strong,
.dev-write-boundary strong {
  font-weight: 700;
}
.dev-memory-list dd {
  margin: 3px 0 0;
  overflow-wrap: anywhere;
}
.dev-tool-list li + li {
  margin-top: 8px;
}
.dev-tool-list span,
.dev-write-boundary span {
  display: block;
  color: var(--muted);
}
.dev-tools-error {
  color: var(--danger, #a22);
}
@media (max-width: 700px) {
  .dev-tools-heading,
  .dev-tools-actions {
    align-items: flex-start;
    flex-direction: column;
  }
  .dev-route-form {
    grid-template-columns: 1fr;
  }
  .dev-memory-list {
    grid-template-columns: 1fr;
  }
}
</style>
