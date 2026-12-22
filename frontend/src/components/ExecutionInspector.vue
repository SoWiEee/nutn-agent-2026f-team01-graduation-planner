<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from "vue";
import { Button } from "@ui-sdk/vue/button";
import {
  Dialog,
  DialogBackdrop,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@ui-sdk/vue/dialog";
import { clearRuns, inspectedRun, runs } from "../executionTrace";
import { download } from "../download";
import { icons } from "../icons";
import {
  clockTime,
  duration,
  presentStatus,
  sectionIcons,
  share,
  traceLine,
} from "../runPresentation";
import UiDisclosure from "./UiDisclosure.vue";

const open = ref(false);
const selected = ref("");
const copied = ref(false);
const details = useTemplateRef<HTMLElement>("details");
const current = computed(() => runs.value.find((r) => r.id === selected.value) ?? runs.value[0]);
const state = computed(() => presentStatus(current.value.status, current.value.http));
const memory = computed(() => runs.value.filter((r) => r.sections.Memory));

watch(inspectedRun, (id) => {
  if (!id) return;
  selected.value = id;
  open.value = true;
  inspectedRun.value = "";
});
watch(current, () => (copied.value = false));

function jump(key: string) {
  const target = Array.from(details.value?.querySelectorAll("section") ?? []).find(
    (el) => el.dataset.topic === key,
  );
  target?.focus({ preventScroll: true });
  target?.scrollIntoView({ block: "start" });
}
async function copyId() {
  try {
    await navigator.clipboard.writeText(current.value.id);
    copied.value = true;
  } catch {
    // The ID stays selectable when the browser blocks clipboard access.
  }
}
function exportTrace() {
  download(JSON.stringify(runs.value, null, 2), "application/json", "execution-trace.json");
}
</script>
<template>
  <Dialog v-model:open="open">
    <DialogTrigger
      class="trace-trigger"
      data-variant="secondary"
      :aria-label="`執行紀錄，${runs.length} 筆`"
      @click="selected = ''"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.history" /></svg>
      <span class="trace-trigger-label">執行紀錄</span>
      <span class="trace-count">{{ runs.length }}</span>
    </DialogTrigger>
    <DialogBackdrop class="run-shade" />
    <DialogContent class="run-dialog">
      <header>
        <div>
          <DialogTitle>執行紀錄</DialogTitle>
          <DialogDescription
            >本分頁最近 30 次請求的摘要，不含提問內容。重新整理或離開 Dev
            模式就會清除。</DialogDescription
          >
        </div>
        <DialogClose data-variant="quiet">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.x" /></svg>
          <span>關閉</span>
        </DialogClose>
      </header>
      <div v-if="current" class="run-layout">
        <nav aria-label="最近執行">
          <Button
            v-for="run in runs"
            :key="run.id"
            data-variant="row"
            class="run-row"
            :aria-pressed="current.id === run.id"
            @click="selected = run.id"
          >
            <svg
              viewBox="0 0 24 24"
              aria-hidden="true"
              :data-state="presentStatus(run.status, run.http).tone"
            >
              <path :d="icons[presentStatus(run.status, run.http).icon]" />
            </svg>
            <strong>{{ run.name }}</strong>
            <time :datetime="run.time">{{ clockTime(run.time) }}</time>
            <span>{{ presentStatus(run.status, run.http).label }}</span>
            <span>{{ duration(run.ms) }}</span>
          </Button>
        </nav>
        <article ref="details" :key="current.id">
          <div class="run-summary">
            <h3>{{ current.name }}</h3>
            <p class="run-state" :data-state="state.tone">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons[state.icon]" /></svg>
              {{ state.label }}
              <code v-if="state.label !== current.status">{{ current.status }}</code>
            </p>
            <dl class="run-facts">
              <div>
                <dt>時間</dt>
                <dd>{{ clockTime(current.time) }}</dd>
              </div>
              <div>
                <dt>耗時</dt>
                <dd>{{ duration(current.ms) }}</dd>
              </div>
              <div>
                <dt>HTTP</dt>
                <dd>{{ current.http || "未連線" }}</dd>
              </div>
              <div class="run-id">
                <dt>Run ID</dt>
                <dd>
                  <code>{{ current.id }}</code>
                  <Button
                    data-variant="icon"
                    type="button"
                    aria-label="複製 Run ID"
                    @click="copyId"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path :d="copied ? icons.check : icons.copy" />
                    </svg>
                  </Button>
                  <span class="sr-only" role="status">{{ copied ? "已複製 Run ID" : "" }}</span>
                </dd>
              </div>
            </dl>
            <div
              v-if="Object.keys(current.sections).length > 2"
              class="run-jumps"
              role="group"
              aria-label="跳到段落"
            >
              <Button
                v-for="key in Object.keys(current.sections)"
                :key="key"
                data-variant="quiet"
                @click="jump(key)"
                ><svg viewBox="0 0 24 24" aria-hidden="true">
                  <path :d="icons[sectionIcons[key] ?? 'info']" /></svg
                >{{ key }}</Button
              >
            </div>
          </div>
          <section
            v-for="(lines, key) in current.sections"
            :key="key"
            tabindex="-1"
            :data-topic="key"
          >
            <h4>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path :d="icons[sectionIcons[key] ?? 'info']" /></svg
              >{{ key }}
            </h4>
            <template v-for="(line, i) in lines.map(traceLine)" :key="i">
              <pre v-if="line.kind === 'json'">{{ line.value }}</pre>
              <p v-else-if="line.kind === 'pair'" class="run-pair">
                <span>{{ line.term }}</span> <span>{{ line.value }}</span>
              </p>
              <p v-else>{{ line.value }}</p>
            </template>
            <ol
              v-if="current.steps && (key === 'Multi-Agent' || key === 'Orchestration')"
              class="run-steps"
              aria-label="各步驟耗時"
            >
              <li v-for="(step, i) in current.steps" :key="i">
                <svg
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                  :data-state="presentStatus(step.status).tone"
                >
                  <path :d="icons[presentStatus(step.status).icon]" />
                </svg>
                <div>
                  <strong>{{ step.label ?? step.id }}</strong>
                  <code v-if="step.label">{{ step.id }}</code>
                  <small
                    >{{ presentStatus(step.status).label
                    }}<template v-if="step.requests != null"
                      >，模型請求 {{ step.requests }} 次</template
                    ></small
                  >
                </div>
                <span>{{ duration(step.ms) }}</span>
                <i aria-hidden="true"
                  ><b :style="{ inlineSize: share(step.ms, current.steps) }"></b
                ></i>
              </li>
            </ol>
          </section>
          <UiDisclosure
            v-if="current.sections.Memory && memory.length > 1"
            class="run-memory"
            :summary="`記憶時間軸 · ${memory.length} 筆`"
          >
            <ol>
              <li v-for="r in memory" :key="r.id" :aria-current="r.id === current.id || undefined">
                <time :datetime="r.time">{{ clockTime(r.time) }}</time>
                <span>{{ r.sections.Memory?.join("，") }}</span>
              </li>
            </ol>
          </UiDisclosure>
        </article>
      </div>
      <div v-else class="run-empty">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.history" /></svg>
        <p>還沒有紀錄。提出問題或執行規劃後，再回來查看。</p>
      </div>
      <footer>
        <Button data-variant="secondary" :disabled="!runs.length" @click="exportTrace"
          ><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.download" /></svg>
          <span>下載去識別化 JSON</span></Button
        ><Button data-variant="quiet" :disabled="!runs.length" @click="clearRuns"
          ><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.eraser" /></svg>
          <span>清除紀錄</span></Button
        >
      </footer>
    </DialogContent>
  </Dialog>
</template>
<style scoped>
.trace-trigger {
  gap: 8px;
  white-space: nowrap;
}
.trace-count {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.run-shade {
  position: fixed;
  inset: 0;
  background: var(--scrim);
  z-index: 80;
}
/* One height for every run, so switching between them never moves the list or the footer. */
.run-dialog:not(#v) {
  position: fixed;
  inset: 0;
  margin: auto;
  z-index: 81;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  width: min(1040px, 94vw);
  height: min(720px, 90dvh);
  gap: 0;
  padding: 0;
  overflow: hidden;
  background: var(--surface);
  color: var(--ink);
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-float);
}
header,
footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  padding: 16px 24px;
}
header {
  align-items: start;
  border-bottom: 1px solid var(--rule);
}
header [data-slot="dialog-title"] {
  margin: 0;
  font-size: var(--text-lg);
}
header [data-slot="dialog-description"] {
  margin: 4px 0 0;
  color: var(--muted);
  font-size: var(--text-sm);
}
header button {
  flex: none;
}
footer {
  border-top: 1px solid var(--rule);
}
button svg,
h4 svg,
.run-state svg,
.run-steps svg {
  width: 18px;
  height: 18px;
}
:is(header, footer, .run-jumps) button {
  gap: 6px;
}
.run-layout {
  display: grid;
  grid-template-columns: 288px minmax(0, 1fr);
  min-height: 0;
}
nav,
article {
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
}
nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px;
  border-right: 1px solid var(--rule);
  background: var(--surface-subtle);
}
.run-row:not(#v) {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr) auto;
  flex: none;
  gap: 2px 10px;
}
nav svg {
  grid-row: span 2;
}
nav :is(time, span) {
  color: var(--muted);
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
}
nav :is(time, span:last-child) {
  text-align: right;
}
nav [aria-pressed="true"] strong {
  color: var(--accent);
}
[data-state="ok"] {
  color: var(--success);
}
[data-state="wait"] {
  color: var(--warning);
}
[data-state="fail"] {
  color: var(--query-error);
}
article {
  padding: 20px 24px 24px;
  overflow-wrap: anywhere;
}
h3,
h4 {
  margin: 0;
}
h3 {
  font-size: var(--text-lg);
}
.run-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 16px;
}
.run-state {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-weight: 600;
}
code,
pre {
  font-family: var(--font-data);
  font-size: var(--text-xs);
}
code {
  color: var(--muted);
  font-weight: 400;
}
.run-facts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 28px;
  width: 100%;
  margin: 0;
}
.run-facts dt {
  color: var(--muted);
  font-size: var(--text-xs);
}
.run-facts dd {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  margin: 0;
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}
.run-facts button:not(#v) {
  width: 28px;
  height: 28px;
  min-height: 28px;
}
.run-jumps {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  width: 100%;
  margin-inline: -8px;
}
section,
.run-memory {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--rule);
}
section:focus-visible {
  outline-offset: 2px;
}
h4 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  font-size: var(--text-md);
}
h4 svg {
  color: var(--accent);
}
section p {
  margin: 4px 0;
  font-size: var(--text-sm);
  line-height: 1.6;
}
.run-pair {
  display: grid;
  grid-template-columns: 9rem minmax(0, 1fr);
  gap: 12px;
}
.run-pair span:first-child {
  color: var(--muted);
}
pre {
  margin: 8px 0;
  padding: 12px;
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
  line-height: 1.6;
  white-space: pre-wrap;
}
ol {
  margin: 0;
  padding: 0;
  list-style: none;
}
.run-steps {
  display: grid;
  gap: 12px;
  margin-top: 12px;
}
.run-steps li {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr) auto;
  gap: 6px 10px;
  align-items: start;
  font-size: var(--text-sm);
}
.run-steps li > svg {
  margin-top: 2px;
}
.run-steps code {
  margin-left: 8px;
}
.run-steps small {
  display: block;
  color: var(--muted);
  font-size: var(--text-xs);
}
.run-steps li > span {
  font-variant-numeric: tabular-nums;
}
.run-steps i {
  grid-column: 2 / -1;
  height: 4px;
  border-radius: 2px;
  background: var(--accent-soft);
}
.run-steps b {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--accent);
}
.run-memory li {
  display: grid;
  grid-template-columns: 9rem minmax(0, 1fr);
  gap: 12px;
  padding: 4px 0;
  font-size: var(--text-sm);
}
.run-memory time {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.run-memory [aria-current] {
  font-weight: 600;
}
.run-empty {
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 8px;
  padding: 24px;
  color: var(--muted);
  text-align: center;
}
@media (max-width: 760px) {
  .trace-trigger-label {
    display: none;
  }
  .trace-trigger:not(#v) {
    padding-inline: 10px;
  }
  .run-dialog:not(#v) {
    height: 92dvh;
  }
  header,
  footer {
    padding: 12px 16px;
  }
  .run-layout {
    grid-template-columns: 1fr;
    grid-template-rows: minmax(0, 30%) minmax(0, 1fr);
  }
  nav {
    padding: 8px;
    border-right: 0;
    border-bottom: 1px solid var(--rule);
  }
  article {
    padding: 16px;
  }
  .run-pair,
  .run-memory li {
    grid-template-columns: 6rem minmax(0, 1fr);
  }
}
</style>
