<script setup lang="ts">
/**
 * A credit bar: ui-sdk Meter with a track and fill, named for screen readers.
 * The fill colour comes from --meter-fill (default accent) and the track from
 * --meter-track, so a caller tints it by state without restyling the parts.
 */
import { Meter, MeterIndicator, MeterTrack } from "@ui-sdk/vue/meter";

const props = defineProps<{
  value: number;
  max: number;
  label: string;
  /** What a screen reader hears instead of a percentage, e.g. "62 / 70 學分". */
  valueText?: string;
}>();
</script>

<template>
  <Meter
    class="ui-meter"
    :value="Math.min(props.value, props.max)"
    :max="props.max || 1"
    :aria-label="props.label"
    :get-value-label="props.valueText ? () => props.valueText! : undefined"
  >
    <MeterTrack class="ui-meter-track"><MeterIndicator class="ui-meter-fill" /></MeterTrack>
  </Meter>
</template>

<style scoped>
.ui-meter {
  display: block;
  min-width: 0;
}
.ui-meter-track {
  position: relative;
  height: var(--meter-height, 6px);
  background: var(--meter-track, color-mix(in srgb, var(--accent) 18%, var(--surface)));
  box-shadow: none;
}
.ui-meter-fill {
  height: 100%;
  background: var(--meter-fill, var(--accent));
}
</style>
