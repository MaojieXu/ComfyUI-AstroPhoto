<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { numberFormatForStep } from '@/shared/numberFormatForStep'
import {
  NumberField,
  NumberFieldDecrement,
  NumberFieldIncrement,
  NumberFieldInput,
  SliderRange,
  SliderRoot,
  SliderThumb,
  SliderTrack,
} from '@/shared/ui'

defineOptions({ inheritAttrs: false })
const props = defineProps<{ label: string; min: number; max: number; step: number; disabled?: boolean; dense?: boolean }>()
defineEmits<{ start: [event: PointerEvent]; finish: [] }>()
const value = defineModel<number>({ required: true })
const { t } = useI18n()
const format = computed(() => numberFormatForStep(props.step))

function updateSlider(next: number[] | undefined) {
  if (next?.length) value.value = next[0]
}
</script>

<template>
  <div class="input-slider" :class="{ dense }">
    <!-- The design-system Slider forwards labels to its root, not its focusable thumb. -->
    <SliderRoot
      data-slot="slider"
      @pointerdown.capture="$emit('start', $event)"
      @pointerup="$emit('finish')" @lostpointercapture="$emit('finish')" @pointercancel="$emit('finish')"
      :model-value="[value]"
      :min
      :max
      :step
      :disabled
      @update:model-value="updateSlider"
    >
      <SliderTrack data-slot="slider-track">
        <SliderRange data-slot="slider-range" />
      </SliderTrack>
      <SliderThumb data-slot="slider-thumb" :aria-label="label" />
    </SliderRoot>
    <NumberField
      v-model="value"
      :min
      :max
      :step
      :disabled
      step-snapping
      :format-options="format"
    >
      <NumberFieldDecrement v-if="!dense" :aria-label="t('decrease', { field: label })" />
      <NumberFieldInput v-bind="$attrs" :aria-label="label" />
      <NumberFieldIncrement v-if="!dense" :aria-label="t('increase', { field: label })" />
    </NumberField>
  </div>
</template>

<style scoped>
.input-slider {
  display: grid;
  grid-template-columns: minmax(3rem, 1fr) min(8rem, 65%);
  align-items: center;
  gap: 0.5rem;
}
.input-slider > * {
  min-width: 0;
}
[data-slot="slider"] {
  user-select: none;
}
[data-slot="slider-track"], [data-slot="slider-range"] {
  border-radius: 999px;
}
[data-slot="slider-thumb"] {
  cursor: grab;
}
[data-slot="slider-thumb"]:active {
  cursor: grabbing;
}
[data-slot="slider-thumb"]:focus-visible {
  outline: 2px solid var(--ring, var(--foreground));
  outline-offset: 2px;
}
.input-slider.dense { grid-template-columns: minmax(0, 1fr) 72px; gap: 6px; }
.dense :deep(input) { text-align: right; padding-inline: 5px; height: 30px; font-variant-numeric: tabular-nums; }
</style>
