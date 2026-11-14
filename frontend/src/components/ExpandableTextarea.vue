<script setup lang="ts">
import {
  Dialog,
  DialogBackdrop,
  DialogClose,
  DialogContent,
  DialogTitle,
  DialogTrigger,
} from "@ui-sdk/vue/dialog";
import { Textarea } from "@ui-sdk/vue/textarea";

defineOptions({ inheritAttrs: false });
const props = defineProps<{
  id: string;
  label: string;
  maxlength: number;
  rows: number;
  disabled?: boolean;
}>();
const model = defineModel<string>({ required: true });
</script>

<template>
  <div class="expandable-field">
    <Dialog>
      <Textarea
        :id="props.id"
        v-model:value="model"
        :maxlength="props.maxlength"
        :rows="props.rows"
        :disabled="props.disabled"
        v-bind="$attrs"
      />
      <DialogTrigger
        class="expand-input"
        :aria-label="`展開${props.label}輸入區`"
        :disabled="props.disabled"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M8 4H4v4m0-4 6 6m6 10h4v-4m0 4-6-6" />
        </svg>
      </DialogTrigger>
      <DialogBackdrop class="input-dialog-backdrop" />
      <DialogContent class="input-dialog" :initial-focus="`#${props.id}-dialog-input`">
        <div class="input-dialog-header">
          <DialogTitle :id="`${props.id}-dialog-title`">{{ props.label }}</DialogTitle>
          <DialogClose class="icon-button" aria-label="關閉放大輸入區">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M19 5 5 19" /></svg>
          </DialogClose>
        </div>
        <Textarea
          :id="`${props.id}-dialog-input`"
          v-model:value="model"
          :maxlength="props.maxlength"
          :disabled="props.disabled"
          :placeholder="$attrs.placeholder as string"
          :aria-label="props.label"
          :aria-describedby="$attrs['aria-describedby'] as string | undefined"
          rows="10"
        />
        <p>{{ model.length }} / {{ props.maxlength }} 字</p>
        <DialogClose class="secondary-button">完成輸入</DialogClose>
      </DialogContent>
    </Dialog>
  </div>
</template>

<style scoped>
:global(.input-dialog-backdrop) {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: rgb(0 0 0 / 0.5);
}
:global(.input-dialog) {
  position: fixed;
  inset: 50% auto auto 50%;
  z-index: 51;
  height: fit-content;
  margin: 0;
  overflow-y: auto;
  translate: -50% -50%;
}
:global(.input-dialog[data-open]) {
  animation: input-expand 160ms var(--ease-out);
}
</style>
