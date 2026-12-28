<script setup lang="ts">
import { computed, useId } from 'vue'
import FormItem from '@/shared/components/FormItem.vue'
import { useI18n } from 'vue-i18n'
import { SingleSelect } from '@/shared/ui'

const props = defineProps<{ modelValue: string; defaultRole?: string; disabled?: boolean }>()
defineEmits<{ 'update:modelValue': [calibrationValue: string] }>()
const { t } = useI18n()
const calibrationId = useId()
const calibrationOptions = computed(() => {
  const states = ['uncalibrated', 'calibrated', 'undeclared'].map(calibrationKey => ({ value: calibrationKey, name: t('calibration_' + calibrationKey) }))
  if (!props.defaultRole) return states
  const defaultCalibration = props.defaultRole === 'capture' ? 'uncalibrated' : props.defaultRole === 'master' ? 'calibrated' : 'undeclared'
  const defaultLabel = t('calibration_' + defaultCalibration) + ' · ' + t('importDefault')
  return [...states, { value: 'none', name: defaultLabel }]
})
</script>

<template>
  <FormItem :id="calibrationId" v-slot="{ control: calibrationControl }" :label="t('calibrationState')"
    :tooltip="t(defaultRole ? 'helpCalibrationImport' : 'helpCalibration')">
    <SingleSelect v-bind="calibrationControl" size="lg" :disabled :accessible-label="t('calibrationState')" :model-value
      :options="calibrationOptions" @update:model-value="$emit('update:modelValue', String($event))" />
  </FormItem>
</template>
