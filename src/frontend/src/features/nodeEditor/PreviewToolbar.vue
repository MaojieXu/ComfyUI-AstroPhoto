<script setup lang="ts">
import { computed } from 'vue'
import { Button, SingleSelect, Switch } from '@/shared/ui'
import type { DisplayMode, ViewerActions, ViewState } from '@/contracts/nodeEditor'

const props = defineProps<{
  zh: boolean
  state: ViewState
  actions: ViewerActions
  inspector?: boolean
  disabled?: boolean
}>()

const sources = computed(() => props.state.sources.map((source, index) => ({
  value: index,
  name: source.label,
  direction: source.direction,
})))
const inputs = computed(() => sources.value.filter(source => source.direction === 'input'))
const current = computed(() => props.state.sources[props.state.selected])
const frames = computed(() => Array.from({ length: current.value?.sequence ? props.state.count : 0 }, (_, index) => ({
  value: index,
  name: props.zh ? '第 ' + (index + 1) + ' 帧' : 'Frame ' + (index + 1),
})))
const modes: { id: DisplayMode; en: string; zh: string }[] = [
  { id: 'none', en: 'None', zh: '无' },
  { id: 'normal', en: 'Normal', zh: '常规' },
  { id: 'strong', en: 'Strong', zh: '增强' },
]

function select(value: string | number | undefined) {
  if (value !== undefined && Number(value) !== props.state.selected) props.actions.select(Number(value))
}

function compare(value: string | number | undefined) {
  if (value !== undefined && Number(value) !== props.state.comparison) props.actions.compare(Number(value))
}

function frame(value: string | number | undefined) {
  if (value !== undefined && Number(value) !== props.state.frame) props.actions.frame(Number(value))
}
</script>

<template>
  <div class="preview-toolbar">
    <div class="row">
      <div v-if="sources.length === 2" class="row" role="group" :aria-label="zh ? '预览来源' : 'Preview source'">
        <Button v-for="option in sources" :key="option.value" type="button" size="sm"
          :disabled :variant="state.selected === option.value ? 'primary' : 'secondary'"
          :aria-pressed="state.selected === option.value" @click="select(option.value)">{{ option.name }}</Button>
      </div>
      <SingleSelect v-else-if="sources.length > 2" :accessible-label="zh ? '预览来源' : 'Preview source'"
        :model-value="state.selected" :options="sources" :disabled @update:model-value="select" />
      <Button type="button" size="sm" variant="secondary" :disabled="disabled || !current || state.busy"
        @click="actions.refresh()">{{ zh ? '刷新预览' : 'Refresh preview' }}</Button>
    </div>
    <label v-if="inspector && current?.direction === 'output' && state.comparison >= 0 && inputs.length > 1" class="row">
      {{ zh ? '对照输入' : 'Compare with' }}
      <SingleSelect :accessible-label="zh ? '对照输入' : 'Compare with'" :model-value="state.comparison"
        :options="inputs" :disabled @update:model-value="compare" />
    </label>
    <div v-if="frames.length > 1" class="row" role="group" :aria-label="zh ? '序列帧' : 'Sequence frames'">
      <SingleSelect :accessible-label="zh ? '序列帧' : 'Sequence frame'" :model-value="state.frame"
        :options="frames" :disabled @update:model-value="frame" />
      <Button type="button" size="sm" variant="secondary" :disabled="disabled || state.frame <= 0"
        :aria-label="zh ? '上一帧' : 'Previous frame'" @click="actions.frame(state.frame - 1)">◀</Button>
      <span>{{ state.frame + 1 }} / {{ frames.length }}</span>
      <Button type="button" size="sm" variant="secondary" :disabled="disabled || state.frame >= frames.length - 1"
        :aria-label="zh ? '下一帧' : 'Next frame'" @click="actions.frame(state.frame + 1)">▶</Button>
    </div>
    <div v-if="current" class="row">
      <div class="row" role="group" :aria-label="zh ? '显示拉伸' : 'Display stretch'">
        <span>{{ zh ? '显示拉伸' : 'Stretch' }}</span>
        <Button v-for="mode in modes" :key="mode.id" type="button" size="sm" :disabled
          :variant="state.mode === mode.id ? 'primary' : 'secondary'" :aria-pressed="state.mode === mode.id"
          @click="state.mode !== mode.id && actions.display(mode.id, state.linked)">{{ zh ? mode.zh : mode.en }}</Button>
      </div>
      <label class="row">
        <Switch :aria-label="zh ? '联动通道' : 'Link channels'" :disabled="disabled || state.mode === 'none'"
          :model-value="state.linked" @update:model-value="actions.display(state.mode, $event)" />
        {{ zh ? '联动通道' : 'Link channels' }}
      </label>
    </div>
  </div>
</template>

<style scoped>
.preview-toolbar {
  display: grid;
  min-width: 0;
  gap: .375rem;
}
.row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: .375rem;
  min-width: 0;
}
</style>
