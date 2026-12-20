<script setup lang="ts">
import FieldHelp from '@/shared/components/FieldHelp.vue'
import { useI18n } from 'vue-i18n'
import { ToggleGroup, ToggleGroupItem } from '@/shared/ui'

defineProps<{ modelValue: string; allowDefault?: boolean; disabled?: boolean }>()
defineEmits<{ 'update:modelValue': [value: string] }>()
const { t } = useI18n()
</script>

<template>
  <fieldset class="calibration" :class="{ 'with-default': allowDefault }">
    <legend>
      {{ t('calibrationState') }}
      <FieldHelp :label="t('calibrationState')" :text="t(allowDefault ? 'helpCalibrationImport' : 'helpCalibration')" />
    </legend>
    <ToggleGroup type="single" :allow-empty="false" :disabled :aria-label="t('calibrationState')"
      :model-value @update:model-value="value => $emit('update:modelValue', String(value))">
      <ToggleGroupItem v-if="allowDefault" value="none">{{ t('importDefault') }}</ToggleGroupItem>
      <ToggleGroupItem v-for="state in ['undeclared', 'uncalibrated', 'calibrated']" :key="state" :value="state">
        {{ t('calibration_' + state) }}
      </ToggleGroupItem>
    </ToggleGroup>
  </fieldset>
</template>

<style scoped>
.calibration { margin: 0; padding: 0; border: none; min-width: 0; }
legend { color: var(--muted-foreground); padding: 0; }
.calibration > div { display: flex; flex-wrap: wrap; height: auto; background: var(--secondary); border-radius: .5rem; padding: .125rem; margin-top: .5rem; }
.calibration > div :deep(button) { flex: 1; min-width: 0; padding: .35rem; white-space: normal; height: auto; overflow-wrap: anywhere; }
@container (width < 21rem) {
  .with-default > div :deep(button) { flex-basis: 42%; }
}
</style>
