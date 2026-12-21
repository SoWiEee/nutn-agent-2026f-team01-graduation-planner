<script setup lang="ts">
import { computed, ref } from "vue";
import { Button } from "@ui-sdk/vue/button";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
  DialogBackdrop,
  DialogClose,
} from "@ui-sdk/vue/dialog";
import { runs, clearRuns } from "../executionTrace";
import { download } from "../download";
const selected = ref("");
const details = ref<HTMLElement>();
function jump(key: string) {
  const target = Array.from(details.value?.querySelectorAll("section") ?? []).find(
    (el) => el.dataset.topic === key,
  );
  target?.focus({ preventScroll: true });
  target?.scrollIntoView({ block: "nearest" });
}
const current = computed(() => runs.value.find((r) => r.id === selected.value) ?? runs.value[0]);
const memory = computed(() => runs.value.filter((r) => r.sections.Memory));
function exportTrace() {
  download(JSON.stringify(runs.value, null, 2), "application/json", "execution-trace.json");
}
</script>
<template>
  <Dialog>
    <DialogTrigger class="trace-trigger" data-variant="secondary" @click="selected = ''"
      >執行紀錄 · {{ runs.length }}</DialogTrigger
    >
    <DialogBackdrop class="run-shade" />
    <DialogContent class="run-dialog">
      <header>
        <DialogTitle>執行紀錄</DialogTitle><DialogClose data-variant="quiet">關閉</DialogClose>
      </header>
      <p>僅保留本分頁最近 30 次請求摘要。重新整理或離開 Dev 模式即清除。</p>
      <div v-if="current" class="run-jumps">
        <Button
          v-for="key in Object.keys(current.sections)"
          :key="key"
          data-variant="quiet"
          @click="jump(key)"
          >{{ key }}</Button
        >
      </div>
      <div v-if="current" class="run-layout">
        <nav aria-label="最近執行">
          <Button
            v-for="run in runs"
            :key="run.id"
            data-variant="quiet"
            :aria-pressed="current.id === run.id"
            @click="selected = run.id"
          >
            <span
              >{{ run.name }} · {{ run.time.slice(11, 19) }} UTC<br />{{ run.status }}</span
            ></Button
          >
        </nav>
        <article ref="details" :key="current.id" aria-live="polite">
          <h3>{{ current.name }} · {{ current.status }}</h3>
          <p>Run {{ current.id }} · HTTP {{ current.http || "未連線" }} · {{ current.ms }} ms</p>
          <section
            v-for="(lines, key) in current.sections"
            :key="key"
            tabindex="-1"
            :data-topic="key"
          >
            <h4>{{ key }}</h4>
            <p v-for="(line, i) in lines" :key="i">{{ line }}</p>
          </section>
          <section v-if="current.sections.Memory && memory.length > 1">
            <h4>記憶時間軸 · UTC</h4>
            <p v-for="r in memory" :key="r.id">
              {{ r.time.slice(11, 19) }} · {{ r.sections.Memory?.join(" · ") }}
            </p>
          </section>
        </article>
      </div>
      <p v-else>在 Dev 模式提出問題或執行規劃，完成後回來查看。</p>
      <footer>
        <Button data-variant="secondary" :disabled="!runs.length" @click="exportTrace"
          >下載去識別化 JSON</Button
        ><Button data-variant="quiet" :disabled="!runs.length" @click="clearRuns">清除紀錄</Button>
      </footer>
    </DialogContent>
  </Dialog>
</template>
<style scoped>
.run-shade {
  position: fixed;
  inset: 0;
  background: var(--scrim);
  z-index: 80;
}
.run-dialog {
  position: fixed;
  inset: 0;
  margin: auto;
  z-index: 81;
  width: min(940px, 94vw);
  height: fit-content;
  max-height: 90dvh;
  overflow: auto;
  padding: 24px;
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
  gap: 8px;
  flex-wrap: wrap;
}
.run-layout {
  display: grid;
  grid-template-columns: minmax(180px, 30%) minmax(0, 1fr);
  gap: 20px;
  margin: 16px 0;
}
nav,
article {
  overflow: auto;
  max-height: 54dvh;
  overflow-wrap: anywhere;
}
nav {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 4px;
}
.run-jumps {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
nav [aria-pressed] {
  white-space: normal;
  min-width: 0;
  overflow-wrap: anywhere;
  flex-shrink: 0;
  justify-content: flex-start;
  text-align: left;
  font-variant-numeric: tabular-nums;
}
nav [aria-pressed="true"]:not(#v) {
  background: var(--accent-soft);
}
section {
  border-top: 1px solid var(--rule);
  margin-top: 12px;
  padding-top: 12px;
}
p {
  white-space: pre-wrap;
  font-size: var(--text-sm);
  line-height: 1.55;
  margin: 5px 0;
}
h3,
h4 {
  margin: 0;
  color: var(--accent);
}
@media (max-width: 700px) {
  .run-layout {
    grid-template-columns: 1fr;
  }
  nav {
    max-height: 15dvh;
  }
}
</style>
