<script setup lang="ts">
import { computed } from 'vue'
import { isFieldVisible, isResettable, resourceControls, type Field, type ViewProps } from '@/contracts/nodeEditor'
import { Button } from '@/shared/ui'
import ParameterControl from './ParameterControl.vue'
import ParameterGroup from './ParameterGroup.vue'

const props = defineProps<{ view: ViewProps; canReset: boolean; resetLabel?: string }>()
const groups = computed(() => {
  const { fields, zh } = props.view
  const filters = fields.flatMap(field => field.regions?.autoFilter && field.view === props.view.viewerId
    && props.view.state.sources[props.view.state.selected]?.direction === 'input'
    && field.relativeTo === props.view.state.sources[props.view.state.selected]?.port
    && props.view.state.image && !props.view.state.busy && !props.view.state.stale ? [field.regions.autoFilter] : [])
  const basic: Field[] = []
  const advanced: Field[] = []
  const named = new Map<string, Field[]>()
  for (const field of fields) {
    if (filters.includes(field.id)) continue
    if (resourceControls.includes(field.kind) || ['points', 'regions', 'rect'].includes(field.kind)) continue
    if (!isFieldVisible(field, fields)) continue
    if (field.group) {
      const key = field.group.en
      if (!named.has(key)) named.set(key, [])
      named.get(key)!.push(field)
    } else if (field.advanced) advanced.push(field)
    else basic.push(field)
  }
  return [
    { key: 'basic', title: zh ? '基础参数' : 'Basic parameters', fields: basic },
    ...Array.from(named, ([key, items]) => ({
      key: 'group-' + key, title: items[0].group![zh ? 'zh' : 'en'], fields: items,
    })),
    { key: 'advanced', title: zh ? '高级参数' : 'Advanced parameters', fields: advanced },
  ].filter(group => group.fields.length)
})
function changed(fields: Field[]) {
  return !props.view.disabled && fields.some(f => !f.disabled && isResettable(f) && f.value !== f.default)
}
</script>

<template>
  <div class="parameter-panel">
    <header v-if="resetLabel">
      <strong>{{ view.zh ? '参数' : 'Parameters' }}</strong>
      <Button size="sm" variant="secondary" :disabled="!canReset" @click="view.actions.reset()">{{ resetLabel }}</Button>
    </header>
    <template v-for="group in groups" :key="group.key">
      <template v-if="group.key === 'basic' && groups.length === 1">
        <ParameterControl v-for="field in group.fields" :key="field.id" :field :zh="view.zh"
          :disabled="view.disabled" :write="view.actions.write" :begin-slider="view.actions.beginSlider" :end-slider="view.actions.endSlider" />
      </template>
      <ParameterGroup v-else :title="group.title" :expanded="group.key === 'basic'"
        :reset-label="changed(group.fields) ? (view.zh ? '重置' : 'Reset ') + group.title : undefined"
        @reset="view.actions.reset(group.fields.map(f => f.id))">
        <ParameterControl v-for="field in group.fields" :key="field.id" :field :zh="view.zh"
          :disabled="view.disabled" :write="view.actions.write" :begin-slider="view.actions.beginSlider" :end-slider="view.actions.endSlider" />
      </ParameterGroup>
    </template>
    <slot />
  </div>
</template>

<style scoped>
.parameter-panel { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; container-type: inline-size; }
header { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
</style>
