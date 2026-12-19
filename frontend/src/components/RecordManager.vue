<script setup lang="ts">
import { icons } from "../icons";
import { createFileInputController } from "@ui-sdk/core/file-input";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "@ui-sdk/vue/accordion";
import { Button } from "@ui-sdk/vue/button";
import { FileInput, FileInputTrigger } from "@ui-sdk/vue/file-input";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import {
  ApiError,
  clearStudentRecords,
  getRecordEditor,
  previewRecordImport,
  replaceRecordImport,
  setRecordStatus,
} from "../api";
import type { EditableStudentRecord, RecordEditor, RecordImportPreview } from "../types";
import IStuImportPanel from "./IStuImportPanel.vue";

const emit = defineEmits<{ recordsChanged: [] }>();
const editor = ref<RecordEditor | null>(null);
const preview = ref<RecordImportPreview | null>(null);
const sourceJson = ref("");
const fileName = ref("");
const fileInput = createFileInputController();
const loading = ref(false);
const error = ref("");
const notice = ref("");
const replacePending = ref(false);
const clearPending = ref(false);
const pendingOnly = ref(false);
const openTerms = ref<string[]>([]);
let fileReadVersion = 0;
const groups = computed(() => {
  const byTerm = new Map<string, EditableStudentRecord[]>();
  for (const record of editor.value?.records ?? []) {
    byTerm.set(record.term, [...(byTerm.get(record.term) ?? []), record]);
  }
  return [...byTerm.entries()].sort(([a], [b]) => b.localeCompare(a));
});
const pendingCount = computed(
  () => editor.value?.records.filter((record) => record.status === "unknown").length ?? 0,
);
const visibleGroups = computed(() =>
  pendingOnly.value
    ? groups.value
        .map(
          ([term, records]) =>
            [term, records.filter((record) => record.status === "unknown")] as const,
        )
        .filter(([, records]) => records.length > 0)
    : groups.value,
);
watch(visibleGroups, (next) => {
  const terms = next.map(([term]) => term);
  openTerms.value = pendingOnly.value
    ? terms
    : openTerms.value.filter((term) => terms.includes(term));
  if (terms.length === 1 && openTerms.value.length === 0) openTerms.value = terms;
});
watch(pendingCount, (count) => {
  if (count === 0) pendingOnly.value = false;
});
async function showPendingRecords() {
  if (!editor.value) await reload();
  pendingOnly.value = true;
  openTerms.value = visibleGroups.value.map(([term]) => term);
  await nextTick();
  document.getElementById("record-pending-filter")?.focus({ preventScroll: true });
  document.getElementById("record-pending-filter")?.scrollIntoView({ block: "center" });
}
defineExpose({ showPendingRecords });

function displayTime(value: string | null) {
  if (!value) return "未提供";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "未提供"
    : new Intl.DateTimeFormat("zh-TW", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
}

function sourceName(source: string | null) {
  return source === "iSTU_student_page"
    ? "iSTU 課程清單"
    : source === "iSTU_user_export"
      ? "使用者整理的匯出檔"
      : (source ?? "未提供");
}

function failure(cause: unknown, fallback: string) {
  const detail = cause instanceof Error ? cause.message : fallback;
  return cause instanceof ApiError && /CONFLICT|VERSION|STALE/.test(cause.code)
    ? `${detail} 請重新載入最新資料，再檢查後操作。`
    : detail;
}

async function reload() {
  loading.value = true;
  error.value = "";
  try {
    editor.value = await getRecordEditor();
    replacePending.value = false;
    clearPending.value = false;
  } catch (cause) {
    error.value = failure(cause, "無法載入修課紀錄。");
  } finally {
    loading.value = false;
  }
}

async function chooseFile(files: File[]) {
  const version = ++fileReadVersion;
  preview.value = null;
  replacePending.value = false;
  sourceJson.value = "";
  error.value = "";
  const file = files[0];
  fileName.value = file?.name ?? "";
  if (!file) return;
  if (file.size > 256 * 1024) {
    error.value = "檔案超過 256 KiB，請選擇較小的 JSON 匯出檔。";
    fileInput.clear();
    return;
  }
  try {
    const bytes = await file.arrayBuffer();
    if (version !== fileReadVersion) return;
    sourceJson.value = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    if (version !== fileReadVersion) return;
    fileInput.clear();
    error.value = "檔案須為 UTF-8 編碼的 JSON，請重新匯出後選取。";
  }
}

function rejectFile(rejected: readonly { file: File }[]) {
  fileReadVersion++;
  fileInput.clear();
  preview.value = null;
  replacePending.value = false;
  sourceJson.value = "";
  fileName.value = "";
  error.value = rejected.some(({ file }) => file.size > 256 * 1024)
    ? "檔案超過 256 KiB，請選擇較小的 JSON 匯出檔。"
    : "請選取 JSON 匯出檔。";
}

async function inspectImport() {
  if (!sourceJson.value || loading.value) return;
  loading.value = true;
  error.value = "";
  preview.value = null;
  replacePending.value = false;
  try {
    preview.value = await previewRecordImport(sourceJson.value);
  } catch (cause) {
    error.value = failure(cause, "無法預覽匯入檔。");
  } finally {
    loading.value = false;
  }
}

async function receiveIStuRecords(json: string) {
  fileReadVersion++;
  fileInput.clear();
  sourceJson.value = json;
  fileName.value = "iSTU 即時取得的修課清單";
  preview.value = null;
  replacePending.value = false;
  await inspectImport();
}

async function replaceImport() {
  if (!preview.value || !editor.value || editor.value.status === "invalid" || loading.value) return;
  // Nothing stored yet means nothing to lose, so the first import saves in one step.
  if (!replacePending.value && editor.value.records.length) {
    replacePending.value = true;
    return;
  }
  const firstImport = !editor.value.records.length;
  loading.value = true;
  error.value = "";
  try {
    editor.value = await replaceRecordImport(
      sourceJson.value,
      preview.value.preview_digest,
      editor.value.version,
    );
    preview.value = null;
    sourceJson.value = "";
    fileName.value = "";
    fileReadVersion++;
    fileInput.clear();
    replacePending.value = false;
    notice.value = firstImport
      ? "修課紀錄已保存；請逐筆確認通過狀態與待對照項目。"
      : "修課紀錄已取代；請逐筆確認通過狀態與待對照項目。";
    emit("recordsChanged");
  } catch (cause) {
    error.value = failure(cause, "修課紀錄未取代。");
  } finally {
    loading.value = false;
  }
}

async function changeStatus(record: EditableStudentRecord, event: Event) {
  const control = event.target as HTMLSelectElement;
  const status = control.value as EditableStudentRecord["status"];
  if (!editor.value || status === record.status || loading.value) return;
  loading.value = true;
  error.value = "";
  notice.value = "";
  try {
    editor.value = await setRecordStatus(record.id, status, editor.value.version);
    notice.value = `已將「${record.title}」標示為${status === "passed" ? "通過" : status === "failed" ? "未通過" : status === "in_progress" ? "修課中" : "待確認"}；此為使用者回報。`;
    emit("recordsChanged");
  } catch (cause) {
    control.value = record.status;
    error.value = failure(cause, "修課狀態未更新。");
  } finally {
    loading.value = false;
  }
}

async function clear() {
  if (!editor.value || loading.value) return;
  if (!clearPending.value) {
    clearPending.value = true;
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    editor.value = await clearStudentRecords(editor.value.version);
    clearPending.value = false;
    preview.value = null;
    sourceJson.value = "";
    fileName.value = "";
    fileReadVersion++;
    fileInput.clear();
    notice.value = "本機保存的修課紀錄已清除。";
    emit("recordsChanged");
  } catch (cause) {
    error.value = failure(cause, "修課紀錄未清除。");
  } finally {
    loading.value = false;
  }
}

onMounted(reload);
</script>

<template>
  <section class="record-manager" aria-labelledby="record-manager-heading">
    <h3 id="record-manager-heading">個人修課紀錄</h3>
    <p class="supporting">
      修課明細僅保存在本機，不送給 Gemini。可連接 iSTU 取得清單，或匯入檔案。預覽後再確認是否取代。
    </p>
    <p v-if="loading && !editor" role="status">正在讀取本機修課紀錄…</p>
    <p v-if="error" class="error" role="alert">
      {{ error }}
      <Button data-variant="secondary" type="button" :disabled="loading" @click="reload"
        >重新載入</Button
      >
    </p>
    <p v-if="notice" role="status" class="record-notice">{{ notice }}</p>
    <template v-if="editor">
      <p v-if="editor.status === 'invalid'" role="alert">
        本機檔案無法驗證，為保護原資料已停止更新。請先處理本機檔案。
      </p>
      <p v-else-if="editor.status !== 'not_imported'" class="record-source">
        已保存 {{ editor.records.length }} 筆 · {{ sourceName(editor.source) }} · 保存時間
        <time :datetime="editor.captured_at ?? undefined">{{
          displayTime(editor.captured_at)
        }}</time
        >。修課狀態以使用者回報為準。
      </p>
      <p v-if="editor.partial_failure" class="error" role="alert">
        已停止使用修課紀錄，但部分舊檔未能清除。請檢查本機檔案權限；不會讀回舊資料。
      </p>
      <IStuImportPanel
        :disabled="loading || editor.status === 'invalid'"
        :has-records="editor.status === 'imported'"
        @ready="receiveIStuRecords"
      />
      <details class="record-import-disclosure" :open="editor.status !== 'imported' || !!preview">
        <summary>
          <span>{{ editor.status === "imported" ? "匯入或更新清單" : "匯入你的修課清單" }}</span
          ><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronRight" /></svg>
        </summary>
        <div class="record-import">
          <p class="record-file-label">選取 iSTU 或自行整理的 JSON 檔</p>
          <FileInput
            :controller="fileInput"
            :accept="['.json', 'application/json']"
            :max-size="256 * 1024"
            :disabled="loading"
            @value-change="chooseFile"
            @reject="rejectFile"
          >
            <FileInputTrigger class="record-file-trigger">選取 JSON 檔案</FileInputTrigger>
            <span v-if="fileName" class="record-file-name">{{ fileName }}</span>
          </FileInput>
          <p>支援 UTF-8 JSON，最多 256 KiB、500 筆。預覽不會改動已保存清單。</p>
          <Button
            type="button"
            :data-variant="preview ? 'secondary' : 'primary'"
            :disabled="!sourceJson || loading"
            @click="inspectImport"
          >
            {{ loading ? "處理中…" : "預覽匯入內容" }}
          </Button>
        </div>
        <div v-if="preview" class="record-preview">
          <p class="sr-only" role="status">
            匯入預覽已備妥，共 {{ preview.record_count }} 筆，尚未保存。
          </p>
          <h4>匯入預覽 · {{ preview.record_count }} 筆</h4>
          <p>
            檔案：{{ fileName }} · 來源：{{ sourceName(preview.source) }}。請核對課名、學分與狀態。
          </p>
          <p v-if="replacePending">
            確認後，現有 {{ editor.records.length }} 筆清單會被這
            {{ preview.record_count }} 筆取代；原清單無法在頁面還原。
          </p>
          <div v-if="editor.status !== 'invalid'" class="actions">
            <Button type="button" data-variant="primary" :disabled="loading" @click="replaceImport">
              {{
                !editor.records.length
                  ? `保存這 ${preview.record_count} 筆修課紀錄`
                  : replacePending
                    ? "確認取代修課紀錄"
                    : "準備取代現有紀錄"
              }}
            </Button>
            <Button
              v-if="replacePending"
              type="button"
              data-variant="secondary"
              @click="replacePending = false"
            >
              取消
            </Button>
          </div>
          <div class="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">學期</th>
                  <th scope="col">課程</th>
                  <th scope="col">學分</th>
                  <th scope="col">狀態</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="record in preview.records" :key="record.id">
                  <td>{{ record.term }}</td>
                  <td>{{ record.title }}</td>
                  <td>{{ record.credits }}</td>
                  <td>
                    {{
                      record.status === "unknown"
                        ? "待確認"
                        : record.status === "passed"
                          ? "通過"
                          : record.status === "failed"
                            ? "未通過"
                            : "修課中"
                    }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </details>
      <template v-if="editor.status === 'imported'">
        <Button
          v-if="pendingCount"
          id="record-pending-filter"
          class="pending-filter"
          type="button"
          :aria-pressed="pendingOnly"
          @click="pendingOnly = !pendingOnly"
        >
          {{ pendingOnly ? "顯示全部修課紀錄" : `只看待確認課程 · ${pendingCount} 筆` }}
        </Button>
        <Accordion v-model:value="openTerms" multiple class="record-groups">
          <AccordionItem v-for="[term, records] in visibleGroups" :key="term" :value="term">
            <div class="record-group">
              <AccordionHeader>
                <template #render="{ props }">
                  <h4 v-bind="props" class="record-group-heading">
                    <AccordionTrigger>
                      <strong>{{ term }} 學期</strong>
                      <span>{{ records.length }} 門</span>
                      <span
                        v-if="records.some((record) => record.status === 'unknown')"
                        class="record-group-pending"
                        >{{ records.filter((record) => record.status === "unknown").length }}
                        門待確認</span
                      >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path :d="icons.chevronRight" />
                      </svg>
                    </AccordionTrigger>
                  </h4>
                </template>
              </AccordionHeader>
              <AccordionPanel>
                <div class="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">課程</th>
                        <th scope="col">學分</th>
                        <th scope="col">來源</th>
                        <th scope="col">使用者回報狀態</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="record in records" :key="record.id">
                        <td>
                          {{ record.course_code ? `${record.course_code} ` : "" }}{{ record.title }}
                        </td>
                        <td>{{ record.credits }}</td>
                        <td>
                          {{
                            record.provenance === "user_reported"
                              ? "使用者修正"
                              : sourceName(record.provenance)
                          }}
                        </td>
                        <td>
                          <select
                            :aria-label="`${record.title} 修課狀態`"
                            :value="record.status"
                            :data-status="record.status"
                            :disabled="loading"
                            @change="changeStatus(record, $event)"
                          >
                            <option value="unknown">待確認</option>
                            <option value="passed">通過</option>
                            <option value="failed">未通過</option>
                            <option value="in_progress">修課中</option>
                          </select>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </AccordionPanel>
            </div>
          </AccordionItem>
        </Accordion>
      </template>
      <div v-if="editor.status === 'imported'" class="clear-actions">
        <Button
          type="button"
          data-variant="secondary"
          data-tone="danger"
          :disabled="loading"
          @click="clear"
        >
          {{ clearPending ? "確認清除修課紀錄" : "清除修課紀錄" }}
        </Button>
        <Button
          v-if="clearPending"
          type="button"
          data-variant="secondary"
          @click="clearPending = false"
        >
          取消
        </Button>
        <p v-if="clearPending">
          會移除本機保存的整份修課清單；已保存計畫仍保留當時課程與狀態，請到修課計畫另行刪除。
        </p>
      </div>
    </template>
  </section>
</template>

<style scoped>
.record-manager {
  border-top: 1px solid var(--rule);
  padding-top: 20px;
}
.record-manager h3 {
  margin: 0 0 8px;
  font-size: var(--text-lg);
}
.record-manager h4 {
  margin: 0 0 8px;
  font-size: var(--text-md);
}
.record-manager p {
  line-height: var(--leading-body);
}
.supporting,
.record-source,
.record-import p,
.record-preview p {
  color: var(--muted);
  font-size: var(--text-md);
}
.record-import {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  justify-items: start;
  gap: 8px;
  margin: 20px 0;
}
.record-file-label {
  font-weight: 700;
  margin: 0;
}
.record-file-name {
  margin-left: 12px;
  overflow-wrap: anywhere;
}
.record-manager button,
.record-manager select {
  min-height: 42px;
  padding: 7px 18px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  cursor: pointer;
}
.record-manager button:disabled,
.record-manager select:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.record-manager :is(button, select, input):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.record-preview,
.record-group {
  border-top: 1px solid var(--rule);
  padding-top: 14px;
  margin-top: 20px;
}
.table-scroll {
  max-height: 320px;
  overflow: auto;
}
.table-scroll table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}
.table-scroll th,
.table-scroll td {
  padding: 9px 10px;
  border-bottom: 1px solid var(--rule);
  text-align: left;
  vertical-align: top;
}
.table-scroll th {
  font-weight: 700;
}
.table-scroll td:nth-child(3) {
  white-space: nowrap;
}
.actions,
.clear-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.record-preview .actions {
  margin-bottom: 16px;
}
.clear-actions {
  border-top: 1px solid var(--rule);
  padding-top: 18px;
  margin-top: 20px;
}
.clear-actions p {
  flex-basis: 100%;
}
.record-manager .error {
  color: var(--query-error);
}

.record-manager {
  padding-top: 28px;
}
.record-manager h3 {
  font-size: var(--text-xl);
}
.record-source {
  margin-top: 10px;
  font-variant-numeric: tabular-nums;
}
.record-import-disclosure {
  margin: 24px 0;
  padding: 0 20px;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
}
.record-import-disclosure > summary,
.record-group :deep([data-slot="accordion-trigger"]) {
  display: flex;
  align-items: center;
  min-height: 56px;
  gap: 12px;
  list-style: none;
  cursor: pointer;
  width: 100%;
  text-align: left;
}
.record-import-disclosure summary::-webkit-details-marker {
  display: none;
}
.record-import-disclosure > summary {
  font-size: var(--text-sm);
  font-weight: 700;
}
.record-import-disclosure summary svg,
.record-group :deep([data-slot="accordion-trigger"]) svg {
  margin-left: auto;
  width: 16px;
  height: 16px;
  transition: transform 180ms var(--ease-out);
}
.record-import-disclosure[open] > summary svg,
.record-group :deep([data-slot="accordion-trigger"][data-open]) svg {
  transform: rotate(90deg);
}
.record-import {
  margin-top: 0;
}
.record-import :deep([data-slot="file-input-trigger"]) {
  min-height: 42px;
  padding: 7px 18px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  color: var(--ink);
  background: var(--paper);
  font: inherit;
  cursor: pointer;
}
.record-group {
  margin-top: 0;
  padding-top: 0;
}
.record-group-heading {
  margin: 0;
}
.record-manager .pending-filter {
  margin: 8px 0 16px;
  border-color: var(--warning);
  color: var(--warning);
  font-weight: 700;
}
.record-manager .pending-filter[aria-pressed="true"] {
  background: var(--warning-soft);
}
.record-group :deep([data-slot="accordion-trigger"]) {
  min-height: 64px;
}
.record-group :deep([data-slot="accordion-trigger"]) strong {
  font-size: var(--text-md);
}
.record-group :deep([data-slot="accordion-trigger"]) span {
  font-size: var(--text-xs);
  color: var(--muted);
}
.record-group :deep([data-slot="accordion-trigger"]) .record-group-pending {
  padding: 1px 8px;
  color: var(--warning);
  background: var(--warning-soft);
  border-radius: var(--radius-pill);
  font-weight: 700;
}
.table-scroll {
  scrollbar-color: var(--rule) var(--surface);
}
.table-scroll td {
  vertical-align: middle;
}
.table-scroll tbody tr {
  transition: background 160ms var(--ease-out);
}
.table-scroll tbody tr:hover {
  background: var(--accent-soft);
}
.table-scroll th {
  font-size: var(--text-xs);
  color: var(--muted);
}
.table-scroll td:first-child {
  font-weight: 600;
}
.table-scroll td:nth-child(2) {
  font-variant-numeric: tabular-nums;
}
.table-scroll td:nth-child(3) {
  color: var(--muted);
  font-size: var(--text-xs);
}
.record-manager select[data-status="passed"] {
  color: var(--success);
  background: var(--success-soft);
  border-color: var(--success);
}
.record-manager select[data-status="unknown"],
.record-manager select[data-status="in_progress"] {
  color: var(--warning);
  background: var(--warning-soft);
  border-color: var(--warning);
}
.record-manager select[data-status="failed"] {
  color: var(--query-error);
  border-color: var(--query-error);
}
.record-manager button {
  transition:
    border-color 160ms var(--ease-out),
    background 160ms var(--ease-out);
}
.record-manager button:not(:disabled):hover {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.record-notice {
  margin: 16px 0;
  padding: 12px 16px;
  border-radius: var(--radius-sm);
  color: var(--success);
  background: var(--success-soft);
  font-size: var(--text-sm);
  animation: record-saved var(--dur-fast) var(--ease-out);
}
@keyframes record-saved {
  from {
    opacity: 0.55;
  }
}
@supports (interpolate-size: allow-keywords) {
  .record-group,
  .record-import-disclosure {
    interpolate-size: allow-keywords;
  }
  .record-import-disclosure::details-content {
    block-size: 0;
    overflow: clip;
    transition:
      block-size 220ms var(--ease-out),
      content-visibility 220ms allow-discrete;
  }
  .record-import-disclosure[open]::details-content {
    block-size: auto;
  }
}
@media (max-width: 600px) {
  .record-import-disclosure {
    padding: 0 14px;
  }
  .record-group :deep([data-slot="accordion-trigger"]) {
    flex-wrap: wrap;
    gap: 4px 12px;
    padding: 12px 0;
  }
  .record-group :deep([data-slot="accordion-trigger"]) span {
    font-size: var(--text-xs);
  }
  .record-group .table-scroll {
    max-height: none;
  }
  .record-group table,
  .record-group tbody {
    display: block;
  }
  .record-group thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .record-group tbody tr {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 2px 12px;
    padding: 14px 0;
    border-top: 1px solid var(--rule);
  }
  .record-group tbody td {
    display: block;
    padding: 0;
    border: 0;
  }
  .record-group tbody td:first-child {
    grid-column: 1;
    overflow-wrap: anywhere;
  }
  .record-group tbody td:nth-child(2) {
    grid-column: 1;
    font-size: var(--text-xs);
    color: var(--muted);
  }
  .record-group tbody td:nth-child(2)::after {
    content: " 學分";
  }
  .record-group tbody td:nth-child(3) {
    grid-column: 1;
    white-space: normal;
  }
  .record-group tbody td:last-child {
    grid-column: 2;
    grid-row: 1 / span 3;
    align-self: center;
  }
}
@media (prefers-reduced-motion: reduce) {
  .record-notice {
    animation: none;
  }
  .record-import-disclosure::details-content,
  .record-manager :is(button, summary svg, tbody tr) {
    transition: none;
  }
}
</style>
