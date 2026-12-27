<script setup lang="ts">
import { computed, onBeforeUnmount, useId } from 'vue'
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
const parameterTooltip = computed(() => {
  const help = props.field.help
  if (!help) return
  const language = props.zh ? 'zh' : 'en'
  const summary = help.summary?.[language].trim()
  const description = help.description?.[language].trim()
  // The SDK can derive the summary from the first sentence of the description.
  const lines = new Set<string>()
  if (summary && !description?.startsWith(summary)) lines.add(summary)
  if (description) lines.add(description)
  for (const tip of help.tips ?? []) {
    const advice = tip[language].trim()
    if (advice) lines.add(advice)
  }
  return [...lines].join('\n') || undefined
})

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
      :tooltip="parameterTooltip" @reset="update(field.default)">
      <template #default="{ control: fieldAttributes }">
        <Switch v-if="field.kind === 'toggle'" v-bind="fieldAttributes" :aria-label="field.label" :disabled="locked"
          :model-value="field.value === true" @update:model-value="update" />
        <ToggleGroup v-else-if="field.kind === 'select' && field.segmented" :id type="single" :allow-empty="false"
          :disabled="locked" :aria-label="field.label" class="segments" :model-value="String(field.value)"
          @update:model-value="update">
          <ToggleGroupItem v-for="choice in options" :key="choice.value" :value="choice.value">{{ choice.name }}</ToggleGroupItem>
        </ToggleGroup>
        <SingleSelect v-else-if="field.kind === 'select'" v-bind="fieldAttributes" :accessible-label="field.label"
          :model-value="typeof field.value === 'string' ? field.value : undefined" :options :disabled="locked"
          @update:model-value="update" />
        <InputSlider v-else-if="field.kind === 'slider' && field.min !== undefined && field.max !== undefined
            && numberValue !== undefined"
          v-bind="fieldAttributes" dense @start="start" @finish="finish" :label="field.label" :min="field.min" :max="field.max" :step :disabled="locked"
          :model-value="numberValue" @update:model-value="updateNumber" />
        <NumberField v-else :min="field.min" :max="field.max" :step :model-value="numberValue"
          :disabled="locked" :format-options="format" @update:model-value="updateNumber">
          <NumberFieldDecrement v-if="field.kind === 'number'" :aria-label="zh ? '减小 ' + field.label : 'Decrease ' + field.label" />
          <NumberFieldInput v-bind="fieldAttributes" />
          <NumberFieldIncrement v-if="field.kind === 'number'" :aria-label="zh ? '增大 ' + field.label : 'Increase ' + field.label" />
        </NumberField>
      </template>
    </FormItem>
  </div>
</template>

<style scoped>
.parameter-control { min-width: 0; }
.segments { display: flex; flex-wrap: wrap; gap: 3px; justify-content: end; }
.segments :deep(button) { white-space: normal; overflow-wrap: anywhere; font-size: inherit; padding-inline: 6px; min-height: 28px; }
</style>
