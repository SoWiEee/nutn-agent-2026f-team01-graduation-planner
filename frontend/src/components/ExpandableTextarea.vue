<script setup lang="ts">
import { nextTick, ref } from "vue";

defineOptions({ inheritAttrs: false });
const props = defineProps<{
  id: string;
  label: string;
  maxlength: number;
  rows: number;
  disabled?: boolean;
}>();
const model = defineModel<string>({ required: true });
const dialog = ref<HTMLDialogElement | null>(null);
const expandButton = ref<HTMLButtonElement | null>(null);
const dialogInput = ref<HTMLTextAreaElement | null>(null);

async function expand() {
  dialog.value?.showModal();
  await nextTick();
  dialogInput.value?.focus();
}

function close() {
  dialog.value?.close();
}
</script>

<template>
  <div class="expandable-field">
    <textarea
      :id="props.id"
      v-model="model"
      :maxlength="props.maxlength"
      :rows="props.rows"
      :disabled="props.disabled"
      v-bind="$attrs"
    ></textarea>
    <button
      ref="expandButton"
      class="expand-input"
      type="button"
      :aria-label="`展開${props.label}輸入區`"
      :disabled="props.disabled"
      @click="expand"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M8 4H4v4m0-4 6 6m6 10h4v-4m0 4-6-6" />
      </svg>
    </button>
    <dialog
      ref="dialog"
      class="input-dialog"
      :aria-labelledby="`${props.id}-dialog-title`"
      @close="expandButton?.focus()"
    >
      <div class="input-dialog-header">
        <h2 :id="`${props.id}-dialog-title`">{{ props.label }}</h2>
        <button type="button" class="icon-button" aria-label="關閉放大輸入區" @click="close">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M19 5 5 19" /></svg>
        </button>
      </div>
      <textarea
        ref="dialogInput"
        v-model="model"
        :maxlength="props.maxlength"
        :disabled="props.disabled"
        :placeholder="$attrs.placeholder as string"
        :aria-label="props.label"
        :aria-describedby="$attrs['aria-describedby'] as string | undefined"
        rows="10"
      ></textarea>
      <p>{{ model.length }} / {{ props.maxlength }} 字</p>
      <button type="button" class="secondary-button" @click="close">完成輸入</button>
    </dialog>
  </div>
</template>
