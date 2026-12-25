<script setup lang="ts">
import { computed, onBeforeUnmount, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import FormItem from '@/shared/components/FormItem.vue'
import InputSlider from '@/shared/components/InputSlider.vue'
import { numberFormatForStep } from '@/shared/numberFormatForStep'
import {
  ToggleGroup, ToggleGroupItem, NumberField, NumberFieldDecrement, NumberFieldIncrement, NumberFieldInput,
  SingleSelect, Switch,
} from '@/shared/ui'
import type { Field, ViewerActions } from '@/contracts/nodeEditor'

const props = defineProps<{
  field: Field; zh: boolean; write: ViewerActions['write']; disabled?: boolean
  beginSlider?: () => void; endSlider?: () => void
}>()
const { t } = useI18n()
let sliding = false
function start(event: PointerEvent) {
  if (!event.isPrimary || event.button !== 0 || locked.value) return
  sliding = true
  props.beginSlider?.()
}
function finish() {
  if (!sliding) return
  sliding = false
  props.endSlider?.()
}
onBeforeUnmount(finish)
const id = useId()
const locked = computed(() => !!props.disabled || props.field.disabled)
const step = computed(() => props.field.step ?? .01)
const format = computed(() => numberFormatForStep(step.value))
const numberValue = computed(() => {
  const value = props.field.value
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
})
const options = computed(() => props.field.options?.map(value => ({
  value, name: props.field.optionLabels?.find(label => label.value === value)?.[props.zh ? 'zh' : 'en'] ?? value,
})) ?? [])
const size = computed<'compact' | 'number' | 'slider'>(() =>
  props.field.kind === 'slider' ? 'slider' : props.field.kind === 'number' ? 'number' : 'compact')
const helpSummary = computed(() => props.field.help?.summary?.[props.zh ? 'zh' : 'en'])
const helpDescription = computed(() => props.field.help?.description?.[props.zh ? 'zh' : 'en'])
const helpTips = computed(() => props.field.help?.tips?.map(tip => tip[props.zh ? 'zh' : 'en']).filter(Boolean) ?? [])

function update(value: unknown) {
  if (!locked.value && value !== undefined && value !== props.field.value) props.write(props.field.id, value)
}

function updateNumber(value: number | undefined) {
  if (value !== undefined && Number.isFinite(value)) update(value)
}
</script>

<template>
  <div class="parameter-control">
    <FormItem v-if="field.kind !== 'rect' && field.kind !== 'points' && field.kind !== 'regions'" :id :label="field.label" :size="size" dense
      :tooltip="helpSummary" @reset="update(field.default)">
      <template #default="{ control }">
        <Switch v-if="field.kind === 'toggle'" v-bind="control" :aria-label="field.label" :disabled="locked"
          :model-value="field.value === true" @update:model-value="update" />
        <ToggleGroup v-else-if="field.kind === 'select' && field.segmented" :id type="single" :allow-empty="false"
          :disabled="locked" :aria-label="field.label" class="segments" :model-value="String(field.value)"
          @update:model-value="update">
          <ToggleGroupItem v-for="item in options" :key="item.value" :value="item.value">{{ item.name }}</ToggleGroupItem>
        </ToggleGroup>
        <SingleSelect v-else-if="field.kind === 'select'" v-bind="control" :accessible-label="field.label"
          :model-value="typeof field.value === 'string' ? field.value : undefined" :options :disabled="locked"
          @update:model-value="update" />
        <InputSlider v-else-if="field.kind === 'slider' && field.min !== undefined && field.max !== undefined
            && numberValue !== undefined"
          v-bind="control" dense @start="start" @finish="finish" :label="field.label" :min="field.min" :max="field.max" :step :disabled="locked"
          :model-value="numberValue" @update:model-value="updateNumber" />
        <NumberField v-else :min="field.min" :max="field.max" :step :model-value="numberValue"
          :disabled="locked" :format-options="format" @update:model-value="updateNumber">
          <NumberFieldDecrement v-if="field.kind === 'number'" :aria-label="zh ? '减小 ' + field.label : 'Decrease ' + field.label" />
          <NumberFieldInput v-bind="control" />
          <NumberFieldIncrement v-if="field.kind === 'number'" :aria-label="zh ? '增大 ' + field.label : 'Increase ' + field.label" />
        </NumberField>
      </template>
    </FormItem>
    <details v-if="helpDescription || helpTips.length" class="parameter-help">
      <summary>{{ t('nodeParameterDetails') }}</summary>
      <p v-if="helpDescription">{{ helpDescription }}</p>
      <ul v-if="helpTips.length">
        <li v-for="translatedTipKey in helpTips" :key="translatedTipKey">{{ translatedTipKey }}</li>
      </ul>
    </details>
  </div>
</template>

<style scoped>
.parameter-control { min-width: 0; }
.segments { display: flex; flex-wrap: wrap; gap: 3px; justify-content: end; }
.segments :deep(button) { white-space: normal; overflow-wrap: anywhere; font-size: inherit; padding-inline: 6px; min-height: 28px; }
.parameter-help { margin: 0 0 4px 0.5rem; font-size: 0.75rem; color: var(--muted-foreground); }
.parameter-help summary { cursor: pointer; }
.parameter-help p { margin: 4px 0; line-height: 1.4; }
.parameter-help ul { margin: 4px 0 0; padding-left: 1rem; }
</style>
