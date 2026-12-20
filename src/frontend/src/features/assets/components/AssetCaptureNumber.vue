<script setup lang="ts">
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import FormItem from '@/shared/components/FormItem.vue'
import { NumberField, NumberFieldDecrement, NumberFieldIncrement, NumberFieldInput } from '@/shared/ui'
import type { extraFields } from '../model/captureFields'

const props = defineProps<{
  field: typeof extraFields[number][1] | 'exposure' | 'exposureSeconds'
  modelValue: string
  disabled?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const id = useId()
const { t } = useI18n()
const integer = computed(() => props.field === 'iso' || props.field === 'bin')
const min = computed(() => integer.value ? 1
  : ['exposure', 'exposureSeconds', 'focalLength', 'fNumber'].includes(props.field) ? 0 : undefined)

// The design system drops Reka's undefined update when a number is cleared.
function commitEmpty(event: Event) {
  if (props.modelValue !== '' && event.target instanceof HTMLInputElement && event.target.value === '')
    emit('update:modelValue', '')
}
</script>

<template>
  <FormItem :id v-slot="{ control }" size="number" :label="t(field)"
    :tooltip="t('helpCapture_' + (field === 'exposureSeconds' ? 'exposure' : field))">
    <NumberField :model-value="modelValue === '' ? NaN : Number(modelValue)" :disabled :min :step="1" :step-snapping="false"
      :format-options="{ maximumFractionDigits: integer ? 0 : 12, useGrouping: false }"
      @blur.capture="commitEmpty" @keydown.enter.capture="commitEmpty"
      @update:model-value="value => emit('update:modelValue', Number.isFinite(value) ? String(value) : '')">
      <NumberFieldDecrement :aria-label="t('decrease', { field: t(field) })" />
      <NumberFieldInput v-bind="control" :aria-label="t(field)" />
      <NumberFieldIncrement :aria-label="t('increase', { field: t(field) })" />
    </NumberField>
  </FormItem>
</template>
