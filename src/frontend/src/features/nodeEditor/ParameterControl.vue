<script setup lang="ts">
import { computed, useId } from 'vue'
import FormItem from '@/shared/components/FormItem.vue'
import {
  NumberField, NumberFieldDecrement, NumberFieldIncrement, NumberFieldInput,
  SingleSelect, SliderRange, SliderRoot, SliderThumb, SliderTrack, Switch,
} from '@/shared/ui'
import type { Field, ViewerActions } from '@/contracts/nodeEditor'

const props = defineProps<{ field: Field; zh: boolean; write: ViewerActions['write']; disabled?: boolean }>()
const id = useId()
const locked = computed(() => !!props.disabled || props.field.disabled)
const step = computed(() => props.field.step ?? .01)
const format = computed(() => {
  const [mantissa, exponent] = step.value.toString().split('e')
  const decimals = (mantissa.split('.')[1]?.length ?? 0) - Number(exponent ?? 0)
  return { useGrouping: false, maximumFractionDigits: Math.min(20, Math.max(3, decimals)) }
})
const numberValue = computed(() => {
  const value = props.field.value
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
})
const options = computed(() => props.field.options?.map(value => ({ value, name: value })) ?? [])

function update(value: unknown) {
  if (!locked.value && value !== undefined && value !== props.field.value) props.write(props.field.id, value)
}

function updateNumber(value: number | undefined) {
  if (value !== undefined && Number.isFinite(value)) update(value)
}
</script>

<template>
  <FormItem v-if="field.kind !== 'rect' && field.kind !== 'points'" :id :label="field.label" size="compact">
    <template #default="{ control }">
      <Switch v-if="field.kind === 'toggle'" v-bind="control" :aria-label="field.label" :disabled="locked"
        :model-value="field.value === true" @update:model-value="update" />
      <SingleSelect v-else-if="field.kind === 'select'" v-bind="control" :accessible-label="field.label"
        :model-value="typeof field.value === 'string' ? field.value : undefined" :options :disabled="locked"
        @update:model-value="update" />
      <div v-else class="numeric">
        <SliderRoot v-if="field.kind === 'slider' && field.min !== undefined && field.max !== undefined
            && numberValue !== undefined"
          data-slot="slider" :min="field.min" :max="field.max" :step :model-value="[numberValue]"
          :disabled="locked" @update:model-value="updateNumber($event?.[0])">
          <SliderTrack data-slot="slider-track"><SliderRange data-slot="slider-range" /></SliderTrack>
          <SliderThumb data-slot="slider-thumb" :aria-label="field.label" />
        </SliderRoot>
        <NumberField :min="field.min" :max="field.max" :step :model-value="numberValue"
          :disabled="locked" :format-options="format" @update:model-value="updateNumber">
          <NumberFieldDecrement v-if="field.kind === 'number'" :aria-label="zh ? '减小 ' + field.label : 'Decrease ' + field.label" />
          <NumberFieldInput v-bind="control" />
          <NumberFieldIncrement v-if="field.kind === 'number'" :aria-label="zh ? '增大 ' + field.label : 'Increase ' + field.label" />
        </NumberField>
      </div>
    </template>
  </FormItem>
</template>

<style scoped>
.numeric {
  display: flex;
  align-items: center;
  gap: .375rem;
}
.numeric > * {
  min-width: 0;
}
[data-slot="slider"] {
  width: 4.5rem;
  user-select: none;
}
.numeric :deep([data-slot="number-field-input"]) {
  width: 4.5rem;
}
</style>
