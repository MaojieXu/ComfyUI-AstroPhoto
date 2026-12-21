<script setup lang="ts">
import { computed, useId } from 'vue'
import FormItem from '@/shared/components/FormItem.vue'
import InputSlider from '@/shared/components/InputSlider.vue'
import { numberFormatForStep } from '@/shared/numberFormatForStep'
import {
  NumberField, NumberFieldDecrement, NumberFieldIncrement, NumberFieldInput,
  SingleSelect, Switch,
} from '@/shared/ui'
import type { Field, ViewerActions } from '@/contracts/nodeEditor'

const props = defineProps<{ field: Field; zh: boolean; write: ViewerActions['write']; disabled?: boolean }>()
const id = useId()
const locked = computed(() => !!props.disabled || props.field.disabled)
const step = computed(() => props.field.step ?? .01)
const format = computed(() => numberFormatForStep(step.value))
const numberValue = computed(() => {
  const value = props.field.value
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
})
const options = computed(() => props.field.options?.map(value => ({ value, name: value })) ?? [])
const size = computed<'compact' | 'number' | 'slider'>(() =>
  props.field.kind === 'slider' ? 'slider' : props.field.kind === 'number' ? 'number' : 'compact')

function update(value: unknown) {
  if (!locked.value && value !== undefined && value !== props.field.value) props.write(props.field.id, value)
}

function updateNumber(value: number | undefined) {
  if (value !== undefined && Number.isFinite(value)) update(value)
}
</script>

<template>
  <FormItem v-if="field.kind !== 'rect' && field.kind !== 'points'" :id :label="field.label" :size="size">
    <template #default="{ control }">
      <Switch v-if="field.kind === 'toggle'" v-bind="control" :aria-label="field.label" :disabled="locked"
        :model-value="field.value === true" @update:model-value="update" />
      <SingleSelect v-else-if="field.kind === 'select'" v-bind="control" :accessible-label="field.label"
        :model-value="typeof field.value === 'string' ? field.value : undefined" :options :disabled="locked"
        @update:model-value="update" />
      <InputSlider v-else-if="field.kind === 'slider' && field.min !== undefined && field.max !== undefined
          && numberValue !== undefined"
        v-bind="control" :label="field.label" :min="field.min" :max="field.max" :step :disabled="locked"
        :model-value="numberValue" @update:model-value="updateNumber" />
      <NumberField v-else :min="field.min" :max="field.max" :step :model-value="numberValue"
        :disabled="locked" :format-options="format" @update:model-value="updateNumber">
        <NumberFieldDecrement v-if="field.kind === 'number'" :aria-label="zh ? '减小 ' + field.label : 'Decrease ' + field.label" />
        <NumberFieldInput v-bind="control" />
        <NumberFieldIncrement v-if="field.kind === 'number'" :aria-label="zh ? '增大 ' + field.label : 'Increase ' + field.label" />
      </NumberField>
    </template>
  </FormItem>
</template>
