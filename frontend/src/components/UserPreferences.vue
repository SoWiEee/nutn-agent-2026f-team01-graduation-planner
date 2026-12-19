<script setup lang="ts">
import { icons } from "../icons";
import { Button } from "@ui-sdk/vue/button";
import { Field, FieldDescription, FieldLabel } from "@ui-sdk/vue/field";
import { Input } from "@ui-sdk/vue/input";
import { NumberInput, NumberInputControl, NumberInputGroup } from "@ui-sdk/vue/number-input";
import { nextTick, onMounted, reactive, ref, watch } from "vue";
import { usePreferencesStore } from "../stores/preferences";

const emit = defineEmits<{ changed: [] }>();
const props = defineProps<{ reveal?: boolean }>();
const store = usePreferencesStore();
const panel = ref<HTMLDetailsElement | null>(null);
const form = reactive({
  entry_year: 112 as number | null,
  max_credits: 18 as number | null,
  term_count: 4 as number | null,
  start_term: null,
});
const startTermText = ref("");
const notice = ref("");
const startTermError = ref("");
const clearPending = ref(false);

function copySaved() {
  if (!store.preferences) return;
  Object.assign(form, {
    entry_year: store.preferences.entry_year,
    max_credits: store.preferences.max_credits,
    term_count: store.preferences.term_count,
    start_term: store.preferences.start_term,
  });
  startTermText.value = store.preferences.start_term ?? "";
}

async function reload() {
  try {
    await store.load();
    copySaved();
    clearPending.value = false;
  } catch {
    // The store exposes the recovery message.
  }
}

async function save() {
  if (
    store.loading ||
    !store.preferences ||
    form.entry_year === null ||
    form.max_credits === null ||
    form.term_count === null
  )
    return;
  // Our own message instead of the browser's pattern tooltip, which is easy to miss.
  const startTerm = startTermText.value.trim();
  startTermError.value =
    startTerm && !/^\d{3}-[12]$/.test(startTerm) ? "開始學期請寫成「115-1」或「115-2」。" : "";
  if (startTermError.value) return;
  notice.value = "";
  clearPending.value = false;
  try {
    await store.save({
      entry_year: form.entry_year,
      max_credits: form.max_credits,
      term_count: form.term_count,
      start_term: startTermText.value.trim() || null,
    });
    copySaved();
    notice.value = "偏好設定已保存，後續建立計畫時可使用這些預設值。";
    emit("changed");
  } catch {
    // Keep the entered values available for correction or retry.
  }
}

async function clear() {
  if (!clearPending.value) {
    clearPending.value = true;
    return;
  }
  notice.value = "";
  try {
    await store.clear();
    copySaved();
    clearPending.value = false;
    notice.value = "已清除保存的偏好，顯示預設值。";
    emit("changed");
  } catch {
    // Keep the confirmation and show the store error.
  }
}

watch(
  () => props.reveal,
  async (reveal) => {
    if (!reveal) return;
    await nextTick();
    if (panel.value) {
      panel.value.open = true;
      panel.value.scrollIntoView?.({ block: "start" });
    }
  },
  { immediate: true },
);
onMounted(reload);
</script>

<template>
  <section class="preferences" aria-labelledby="preferences-heading">
    <details ref="panel" class="preferences-panel">
      <summary>
        <h3 id="preferences-heading">規劃偏好</h3>
        <span v-if="store.preferences"
          >{{ store.preferences.entry_year }} 入學 · 上限 {{ store.preferences.max_credits }} 學分 ·
          {{ store.preferences.term_count }} 學期</span
        ><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.chevronRight" /></svg>
      </summary>
      <div class="preferences-content">
        <p>
          這些預設值用於建立計畫，不會傳送到
          Gemini。課程興趣請至「方向探索」提出變更，經你批准後才會更新。
        </p>
        <p v-if="store.loading && !store.preferences" role="status">正在載入偏好…</p>
        <p v-if="store.error" class="error" role="alert">
          {{ store.error }}
          <Button data-variant="secondary" type="button" @click="reload">重新載入</Button>
        </p>
        <form v-if="store.preferences" class="preferences-form" @submit.prevent="save">
          <Field
            ><FieldLabel>入學年度（民國）</FieldLabel
            ><NumberInput
              v-model:value="form.entry_year"
              :min="100"
              :max="199"
              required
              :disabled="store.loading"
              ><NumberInputGroup><NumberInputControl /></NumberInputGroup></NumberInput
          ></Field>
          <div class="preferences-row">
            <Field
              ><FieldLabel>每學期學分上限</FieldLabel
              ><NumberInput
                v-model:value="form.max_credits"
                :min="3"
                :max="24"
                required
                :disabled="store.loading"
                ><NumberInputGroup><NumberInputControl /></NumberInputGroup></NumberInput
              ><FieldDescription>3–24 學分，超出範圍會自動調整</FieldDescription></Field
            >
            <Field
              ><FieldLabel>規劃學期數</FieldLabel
              ><NumberInput
                v-model:value="form.term_count"
                :min="1"
                :max="8"
                required
                :disabled="store.loading"
                ><NumberInputGroup><NumberInputControl /></NumberInputGroup></NumberInput
            ></Field>
            <Field
              ><FieldLabel>開始學期（選填）</FieldLabel
              ><Input
                v-model="startTermText"
                type="text"
                placeholder="例如 115-1"
                :aria-invalid="startTermError ? true : undefined"
                :disabled="store.loading"
                @input="startTermError = ''"
              /><FieldDescription v-if="startTermError" role="alert" class="preferences-error">{{
                startTermError
              }}</FieldDescription></Field
            >
          </div>
          <div class="preferences-actions">
            <Button data-variant="primary" type="submit" :disabled="store.loading">
              保存規劃預設值
            </Button>
            <Button data-variant="secondary" type="button" :disabled="store.loading" @click="clear">
              {{ clearPending ? "確認恢復規劃預設值" : "恢復規劃預設值" }}
            </Button>
            <Button
              data-variant="secondary"
              v-if="clearPending"
              type="button"
              @click="clearPending = false"
              >取消</Button
            >
          </div>
          <p v-if="clearPending">
            只會恢復入學年度、學分上限、規劃學期數與起始學期；不會更動 Agent 保存的課程興趣。
          </p>
        </form>
        <p v-if="notice" role="status" class="preferences-notice">{{ notice }}</p>
      </div>
    </details>
  </section>
</template>

<style scoped>
.preferences {
  border-top: 1px solid var(--rule);
  padding-top: 20px;
}
.preferences h3 {
  margin: 0 0 6px;
  font-size: var(--text-lg);
}
.preferences p {
  color: var(--muted);
  font-size: var(--text-sm);
}
.preferences-form {
  display: grid;
  gap: 14px;
  margin-top: 18px;
  max-width: 720px;
}
.preferences-form [data-slot="field"] {
  display: grid;
  gap: 5px;
  font-size: var(--text-sm);
  font-weight: 700;
}
.preferences-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.preferences-row [data-slot="field"] {
  flex: 1 1 150px;
}
.preferences-form :is(input, textarea) {
  box-sizing: border-box;
  width: 100%;
  min-height: 44px;
  padding: 9px 11px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  font: inherit;
}
.preferences-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.preferences-actions button,
.error button {
  min-height: 42px;
  padding: 7px 18px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  color: var(--ink);
  background: var(--surface);
  font: inherit;
  cursor: pointer;
}
.preferences :is(button, input, textarea):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.preferences button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.preferences .error {
  color: var(--query-error);
}

.preferences {
  padding-top: 0;
}
.preferences-panel > summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 20px;
  min-height: 72px;
  padding: 20px 0;
  list-style: none;
  cursor: pointer;
}
.preferences-panel > summary::-webkit-details-marker {
  display: none;
}
.preferences-panel h3 {
  margin: 0;
  font-size: var(--text-xl);
}
.preferences-panel summary span {
  color: var(--muted);
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
}
.preferences-panel summary svg {
  width: 16px;
  height: 16px;
  margin-left: auto;
  transition: transform 180ms var(--ease-out);
}
.preferences-panel[open] summary svg {
  transform: rotate(90deg);
}
.preferences-form {
  grid-template-columns: minmax(0, 0.6fr) minmax(0, 1.4fr);
  max-width: none;
  gap: 20px 28px;
  margin: 20px 0;
}
.preferences-row,
.preferences-actions,
.preferences-form > p {
  grid-column: 1 / -1;
}
.preferences-form input,
.preferences-form textarea,
.preferences-actions button {
  transition:
    border-color var(--dur-fast) var(--ease-out),
    background var(--dur-fast) var(--ease-out);
}
.preferences-form input:hover,
.preferences-form textarea:hover,
.preferences-actions button:not(:disabled):hover {
  border-color: var(--accent);
}
.preferences .preferences-error {
  color: var(--query-error);
}
.preferences .preferences-notice {
  padding: 12px 16px;
  color: var(--success);
  background: var(--success-soft);
  border-radius: var(--radius-sm);
}
.preferences-content {
  padding-bottom: 24px;
}
@supports (interpolate-size: allow-keywords) {
  .preferences-panel {
    interpolate-size: allow-keywords;
  }
  .preferences-panel::details-content {
    block-size: 0;
    overflow: clip;
    transition:
      block-size 220ms var(--ease-out),
      content-visibility 220ms allow-discrete;
  }
  .preferences-panel[open]::details-content {
    block-size: auto;
  }
}
@media (max-width: 600px) {
  .preferences-form {
    grid-template-columns: minmax(0, 1fr);
  }
  .preferences-panel summary span {
    order: 3;
    flex-basis: 100%;
  }
}
@media (prefers-reduced-motion: reduce) {
  .preferences-panel::details-content,
  .preferences :is(input, textarea, button, summary svg) {
    transition: none;
  }
}
</style>
