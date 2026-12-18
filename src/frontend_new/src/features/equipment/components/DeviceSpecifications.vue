<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Input, NumberFieldRoot, NumberFieldDecrement, NumberFieldIncrement, NumberFieldInput, SingleSelect } from '@/shared/ui'
import { specifications, steps, units, type DeviceKind, type Specification } from '../model/deviceSpecifications'
import type { DeviceInput } from '../model/types'
import type { FieldErrors } from '../composables/useEquipmentEditor'

const props = defineProps<{ kind: DeviceKind, draft: DeviceInput, errors: FieldErrors, disabled: boolean }>()
const emit = defineEmits<{
  change: [key: Specification, value: string | number | null]
  typing: [active: boolean]
}>()
const { t } = useI18n()
const groups = computed(() => {
  const keys = specifications[props.kind]
  if (props.kind !== 'camera') return [{ title: 'specs', keys }]
  return [
    { title: 'sensor', keys: keys.filter(key => !key.startsWith('resolution_')) },
    { title: 'resolution', keys: keys.filter(key => key.startsWith('resolution_')) },
  ]
})
const colors = computed(() => ['unspecified', 'color', 'mono'].map(value => ({ name: t(value), value })))
const numeric = (key: Specification): key is keyof typeof units => Object.hasOwn(units, key)
// Reka emits undefined both for an empty field and for incomplete text such as "-".
// Start with null to keep new fields controlled and preserve valid values during incomplete edits.
let editing: { key: Specification, empty: boolean } | undefined
function trackNumber(key: Specification, event: Event) {
  editing = { key, empty: (event.target as HTMLInputElement).value === '' }
  emit('typing', true)
}
function commitNumber(key: Specification, value?: number) {
  if (value === undefined && editing?.key === key && !editing.empty) return
  emit('change', key, value ?? null)
}
</script>

<template>
  <SettingGroup v-for="group in groups" :key="group.title" :title="t(group.title)">
    <FormItem
      v-for="key in group.keys"
      :id="'ap-device-' + key"
      :key="key"
      v-slot="{ control }"
      :label="t(key)"
      :error="errors[key] && t(errors[key])"
    >
      <SingleSelect
        v-if="key === 'sensor_color'"
        size="lg"
        v-bind="control"
        :disabled
        :accessible-label="t(key)"
        :options="colors"
        :model-value="draft.sensor_color ?? 'unspecified'"
        @update:model-value="emit('change', key, $event === 'color' || $event === 'mono' ? $event : null)"
      />
      <!-- The Design System root drops undefined, which must clear an optional specification. -->
      <NumberFieldRoot
        v-else-if="numeric(key)"
        data-slot="number-field"
        class="measurement"
        disable-wheel-change
        :disabled
        :model-value="draft[key] ?? null"
        :step="steps[key]"
        :starting-value="steps[key]"
        :step-snapping="false"
        :format-options="{ useGrouping: false, maximumFractionDigits: 15 }"
        @update:model-value="commitNumber(key, $event)"
      >
        <NumberFieldDecrement type="button" :aria-label="t('decrease', { field: t(key) })" />
        <NumberFieldInput
          v-bind="control"
          :aria-label="t(key)"
          @input="trackNumber(key, $event)"
          @blur="emit('typing', false)"
        />
        <span class="unit">{{ units[key] }}</span>
        <NumberFieldIncrement type="button" :aria-label="t('increase', { field: t(key) })" />
      </NumberFieldRoot>
      <Input
        v-else
        v-bind="control"
        :disabled
        :maxlength="120"
        :model-value="draft[key] ?? ''"
        @update:model-value="emit('change', key, String($event ?? '') || null)"
      />
    </FormItem>
  </SettingGroup>
</template>

<style scoped>
.measurement {
  height: 2.5rem;
  border-radius: 0.5rem;
  background: var(--secondary);
  color: var(--foreground);
}
.measurement:hover { background: var(--accent); }
.measurement:focus-within { outline: 1px solid var(--ring); }
.unit {
  color: var(--muted-foreground);
  font-size: var(--text-xs, 0.75rem);
}
</style>
