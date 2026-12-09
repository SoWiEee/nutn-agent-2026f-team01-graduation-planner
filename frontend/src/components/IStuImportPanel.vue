<script setup lang="ts">
import { Button } from "@ui-sdk/vue/button";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import {
  cancelIStuImport,
  getIStuImport,
  refreshIStuCaptcha,
  startIStuImport,
  submitIStuVerification,
} from "../api";
import type { IStuImportState } from "../types";

// With records already imported, fetching again is an update, not the page's main action.
const props = defineProps<{ disabled?: boolean; hasRecords?: boolean }>();
const emit = defineEmits<{ ready: [sourceJson: string] }>();
const state = ref<IStuImportState | null>(null);
const starting = ref(false);
const verifying = ref(false);
const refreshing = ref(false);
const code = ref("");
const captchaInput = ref<HTMLInputElement | null>(null);
const error = ref("");
const imageError = ref("");
const active = computed(
  () => state.value && ["waiting_verification", "retrieving"].includes(state.value.status),
);
const challengeVisible = computed(
  () =>
    state.value?.status === "waiting_verification" &&
    state.value.challenge_available &&
    Number.isInteger(state.value.challenge_revision) &&
    (state.value.challenge_revision ?? 0) > 0 &&
    !state.value.submitting,
);
const canSubmitCode = computed(() => /^[A-Za-z0-9]{4}$/.test(code.value));
const captchaSrc = computed(() =>
  challengeVisible.value
    ? `/api/student-records/istu/${encodeURIComponent(state.value!.id)}/captcha?revision=${state.value!.challenge_revision ?? 0}`
    : "",
);
let timer: ReturnType<typeof setTimeout> | undefined;
let disposed = false;
let generation = 0;

watch(
  () => (challengeVisible.value ? state.value?.challenge_revision : 0),
  (revision) => {
    if (!revision || disposed || !captchaInput.value) return;
    captchaInput.value.scrollIntoView?.({ block: "center" });
    captchaInput.value.focus({ preventScroll: true });
  },
  { flush: "post" },
);

function stopPolling() {
  if (timer !== undefined) clearTimeout(timer);
  timer = undefined;
}

function accept(result: IStuImportState, run: number) {
  if (disposed || run !== generation) return;
  if (!result.challenge_available || result.challenge_revision !== state.value?.challenge_revision)
    code.value = "";
  if (result.challenge_revision !== state.value?.challenge_revision) imageError.value = "";
  state.value = result;
  if (result.status === "ready") {
    if (!result.source_json) throw new Error("iSTU 未回傳可預覽的清單，請重新連接。");
    error.value = "";
    imageError.value = "";
    const source = result.source_json;
    state.value = { ...result, source_json: undefined };
    emit("ready", source);
    void cancelIStuImport(result.id).catch(() => undefined);
  } else if (active.value) {
    timer = setTimeout(() => void poll(result.id, run), 1500);
  }
}

async function poll(id: string, run: number) {
  try {
    const result = await getIStuImport(id);
    accept(result, run);
  } catch (cause) {
    if (disposed || run !== generation) return;
    error.value = cause instanceof Error ? cause.message : "無法取得匯入進度，請取消後重新連接。";
    stopPolling();
  }
}

async function start() {
  if (props.disabled || starting.value || active.value) return;
  starting.value = true;
  verifying.value = false;
  refreshing.value = false;
  error.value = "";
  state.value = null;
  code.value = "";
  imageError.value = "";
  const run = ++generation;
  try {
    const result = await startIStuImport();
    if (disposed || run !== generation) {
      void cancelIStuImport(result.id).catch(() => undefined);
      return;
    }
    state.value = result;
    await poll(result.id, run);
  } catch (cause) {
    if (!disposed && run === generation)
      error.value = cause instanceof Error ? cause.message : "無法連接 iSTU，請稍後再試。";
  } finally {
    if (!disposed && run === generation) starting.value = false;
  }
}

async function submitVerification() {
  const current = state.value;
  if (
    !current ||
    !challengeVisible.value ||
    !canSubmitCode.value ||
    verifying.value ||
    refreshing.value
  )
    return;
  const answer = code.value;
  code.value = "";
  verifying.value = true;
  error.value = "";
  stopPolling();
  const run = ++generation;
  try {
    accept(await submitIStuVerification(current.id, answer, current.challenge_revision ?? 0), run);
  } catch (cause) {
    if (disposed || run !== generation) return;
    error.value = cause instanceof Error ? cause.message : "驗證碼未送出，請查看目前圖片後重試。";
    await poll(current.id, run);
  } finally {
    if (!disposed && run === generation) verifying.value = false;
  }
}

async function refreshCaptcha() {
  const current = state.value;
  if (!current || !challengeVisible.value || refreshing.value || verifying.value) return;
  code.value = "";
  refreshing.value = true;
  error.value = "";
  imageError.value = "";
  stopPolling();
  const run = ++generation;
  try {
    accept(await refreshIStuCaptcha(current.id), run);
  } catch (cause) {
    if (disposed || run !== generation) return;
    error.value = cause instanceof Error ? cause.message : "無法更新驗證圖片，請稍後再試。";
    await poll(current.id, run);
  } finally {
    if (!disposed && run === generation) refreshing.value = false;
  }
}

async function cancel() {
  if (!state.value) return;
  ++generation;
  starting.value = false;
  verifying.value = false;
  refreshing.value = false;
  stopPolling();
  error.value = "";
  code.value = "";
  imageError.value = "";
  try {
    state.value = await cancelIStuImport(state.value.id);
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "無法確認取消狀態，請稍後再試。";
  }
}

onBeforeUnmount(() => {
  disposed = true;
  ++generation;
  stopPolling();
  if (active.value && state.value) void cancelIStuImport(state.value.id).catch(() => undefined);
});
</script>

<template>
  <div class="istu-import-panel">
    <h4>從 iSTU 取得修課紀錄</h4>
    <p class="supporting">由本機服務以這台電腦設定的憑證登入；驗證圖片會顯示在這裡，請親自輸入。</p>
    <div class="istu-actions">
      <Button
        type="button"
        :class="hasRecords ? 'secondary-button' : 'primary-button'"
        :disabled="disabled || starting || !!active"
        @click="start"
      >
        {{
          starting || active
            ? "正在連接 iSTU…"
            : hasRecords
              ? "從 iSTU 更新清單"
              : "連接 iSTU 並取得清單"
        }}
      </Button>
      <Button v-if="active" type="button" @click="cancel">取消連接</Button>
    </div>
    <p v-if="state" class="istu-status" role="status" aria-live="polite">{{ state.message }}</p>
    <form v-if="challengeVisible" class="istu-challenge" @submit.prevent="submitVerification">
      <img
        :src="captchaSrc"
        alt="iSTU 登入驗證碼圖片"
        @error="imageError = '驗證圖片無法顯示，請按重新取得驗證圖片。'"
        @load="imageError = ''"
      />
      <p v-if="imageError" class="error" role="alert">{{ imageError }}</p>
      <label for="istu-captcha-code">輸入圖片上的 4 位英數驗證碼</label>
      <div class="istu-challenge-actions">
        <input
          id="istu-captcha-code"
          ref="captchaInput"
          v-model="code"
          type="text"
          minlength="4"
          maxlength="4"
          pattern="[A-Za-z0-9]{4}"
          title="請輸入圖片上的 4 位英文字母或數字"
          autocomplete="off"
          autocapitalize="off"
          :spellcheck="false"
          :disabled="disabled || verifying || refreshing || state?.submitting"
          required
        />
        <Button
          type="submit"
          class="primary-button"
          :disabled="disabled || verifying || refreshing || state?.submitting || !canSubmitCode"
        >
          {{ verifying ? "正在送出驗證碼…" : "送出驗證碼" }}
        </Button>
        <Button
          type="button"
          :disabled="disabled || verifying || refreshing || state?.submitting"
          @click="refreshCaptcha"
        >
          {{ refreshing ? "正在更新圖片…" : "重新取得驗證圖片" }}
        </Button>
      </div>
    </form>
    <p v-else-if="state?.status === 'waiting_verification'" role="status">
      {{ state.submitting ? "正在核對驗證碼…" : "正在取得驗證圖片…" }}
    </p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p class="supporting">
      只匯入課名、學期與學分；缺少的通過狀態仍須確認。連接不會自動保存或取代資料。
    </p>
  </div>
</template>

<style scoped>
.istu-import-panel {
  display: grid;
  gap: 12px;
  margin: 20px 0;
  max-width: 72ch;
}
.istu-import-panel h4,
.istu-import-panel p {
  margin: 0;
}
.istu-import-panel p {
  line-height: var(--leading-body);
}
.istu-import-panel .supporting {
  color: var(--muted);
  font-size: var(--text-sm);
}
.istu-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.istu-status {
  font-weight: 600;
}
.istu-challenge {
  display: grid;
  justify-items: start;
  gap: 10px;
  padding: 14px 20px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
}
.istu-challenge img {
  max-width: 100%;
  height: auto;
}
.istu-challenge label {
  font-weight: 700;
}
.istu-challenge-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.istu-challenge input {
  box-sizing: border-box;
  width: 180px;
  min-height: var(--control-height);
  padding: var(--control-padding-block) 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
}
.istu-challenge button {
  min-height: var(--control-height);
}
.istu-actions button,
.istu-challenge button {
  padding: var(--control-padding-block) var(--control-padding-inline);
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
}
.istu-actions button:not(.primary-button) {
  border-color: var(--pencil-soft);
  border-radius: 11px 13px 10px 12px / 12px 10px 13px 11px;
}
.istu-actions .primary-button,
.istu-challenge .primary-button {
  background: var(--action);
  border-color: var(--action);
  color: var(--action-ink);
  font-weight: 700;
}
.istu-actions .primary-button:not(:disabled):hover,
.istu-challenge .primary-button:not(:disabled):hover {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}
.istu-challenge :is(input, button):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
</style>
