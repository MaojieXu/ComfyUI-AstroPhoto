<script setup lang="ts">
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import FormItem from '@/shared/components/FormItem.vue'
import { NumberField, NumberFieldInput } from '@/shared/ui'
import type { extraFields } from '../model/captureFields'

const props = defineProps<{
  field: typeof extraFields[number][1] | 'exposure' | 'exposureSeconds'
  modelValue: string
  disabled?: boolean
  shouldShowHelp?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [captureText: string] }>()
const id = useId()
const { t } = useI18n()
const captureUnits = { exposureSeconds: 's', temperature: '°C', focalLength: 'mm' }
const captureUnit = computed(() => {
  const fieldKey = props.field
  return !props.shouldShowHelp && (fieldKey === 'exposureSeconds' || fieldKey === 'temperature' || fieldKey === 'focalLength')
    ? captureUnits[fieldKey] : undefined
})
const captureLabel = computed(() => t(captureUnit.value ? 'captureLabel_' + props.field : props.field))
const integer = computed(() => props.field === 'iso' || props.field === 'bin')
const min = computed(() => integer.value ? 1
  : ['exposure', 'exposureSeconds', 'focalLength', 'fNumber'].includes(props.field) ? 0 : undefined)

// The design system drops Reka's undefined update when a number is cleared.
function clearEmptyCaptureValue(event: Event) {
  if (props.modelValue !== '' && event.target instanceof HTMLInputElement && event.target.value === '')
    emit('update:modelValue', '')
}
</script>

<template>
  <FormItem :id v-slot="{ control: captureControl }" size="number" :label="captureLabel"
    :tooltip="shouldShowHelp ? t('helpCapture_' + (field === 'exposureSeconds' ? 'exposure' : field)) : undefined">
    <NumberField class="flex items-center" :model-value="modelValue === '' ? NaN : Number(modelValue)" :disabled :min :step="1" :step-snapping="false"
      :format-options="{ maximumFractionDigits: integer ? 0 : 12, useGrouping: false }"
      @blur.capture="clearEmptyCaptureValue" @keydown.enter.capture="clearEmptyCaptureValue"
      @update:model-value="captureNumber => emit('update:modelValue', Number.isFinite(captureNumber) ? String(captureNumber) : '')">
      <NumberFieldInput v-bind="captureControl" class="min-w-0 flex-1 text-end" :aria-label="t(field)" />
      <span v-if="captureUnit" class="text-muted-foreground shrink-0 pe-3" aria-hidden="true">{{ captureUnit }}</span>
    </NumberField>
  </FormItem>
</template>
