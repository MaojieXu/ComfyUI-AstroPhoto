<script setup lang="ts">
import { computed } from 'vue'
import {
  Button, PopoverContent, PopoverRoot, PopoverTrigger, SingleSelect, Switch, ToggleGroup, ToggleGroupItem,
} from '@/shared/ui'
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
  { id: 'none', en: 'Linear', zh: '不拉伸' },
  { id: 'normal', en: 'Normal', zh: '常规' },
  { id: 'strong', en: 'Extreme', zh: '暴力拉伸' },
]

function selectSource(value: unknown) {
  if (typeof value !== 'string' && typeof value !== 'number') return
  const index = Number(value)
  if (Number.isInteger(index) && index !== props.state.selected) props.actions.select(index)
}

function compare(value: string | number | undefined) {
  if (value !== undefined && Number(value) !== props.state.comparison) props.actions.compare(Number(value))
}

function selectFrame(value: string | number | undefined) {
  if (value !== undefined && Number(value) !== props.state.frame) props.actions.frame(Number(value))
}

function selectDisplay(value: unknown) {
  if (value === 'none' || value === 'normal' || value === 'strong') props.actions.display(value, props.state.linked)
}

function setLinked(value: boolean) {
  props.actions.display(props.state.mode, value)
}
</script>

<template>
  <div class="preview-toolbar" :class="{ inspector }">
    <div class="row primary">
      <div v-if="sources.length" class="source-nav">
        <ToggleGroup v-if="sources.length === 2" class="source-toggle" type="single" :allow-empty="false" :disabled
          :aria-label="zh ? '预览来源' : 'Preview source'" :model-value="String(state.selected)"
          @update:model-value="selectSource">
          <ToggleGroupItem v-for="sourceOption in sources" :key="sourceOption.value" :value="String(sourceOption.value)">
            {{ sourceOption.name }}
          </ToggleGroupItem>
        </ToggleGroup>
        <SingleSelect v-else-if="sources.length > 2" :accessible-label="zh ? '预览来源' : 'Preview source'"
          :model-value="state.selected" :options="sources" :disabled @update:model-value="selectSource" />
      </div>
      <div class="actions">
        <Button type="button" size="icon-sm" variant="secondary" icon="icon-[lucide--refresh-cw]"
          :disabled="disabled || !current || state.busy" :aria-label="zh ? '刷新预览' : 'Refresh preview'"
          :title="zh ? '刷新预览' : 'Refresh preview'" @click="actions.refresh()" />
        <PopoverRoot :modal="false">
          <PopoverTrigger as-child>
            <Button type="button" size="icon-sm" variant="secondary" icon="icon-[lucide--sliders-horizontal]"
              :disabled="disabled || !current" :aria-label="zh ? '显示设置' : 'Display settings'"
              :title="zh ? '显示设置' : 'Display settings'" />
          </PopoverTrigger>
          <PopoverContent side="bottom" align="end" :side-offset="4" :collision-padding="8"
            class="astrophoto-node-display-popover astrophoto-scroll-surface"
            :aria-label="zh ? '显示设置' : 'Display settings'">
            <div class="display-field">
              <span>{{ zh ? '显示拉伸' : 'Stretch' }}</span>
              <ToggleGroup class="mode-toggle" type="single" :allow-empty="false" :disabled="disabled"
                :aria-label="zh ? '显示拉伸' : 'Display stretch'" :model-value="state.mode"
                @update:model-value="selectDisplay">
                <ToggleGroupItem v-for="stretchMode in modes" :key="stretchMode.id" :value="stretchMode.id">
                  {{ zh ? stretchMode.zh : stretchMode.en }}
                </ToggleGroupItem>
              </ToggleGroup>
            </div>
            <label class="display-field">
              <span>{{ zh ? '联动通道' : 'Link channels' }}</span>
              <Switch :aria-label="zh ? '联动通道' : 'Link channels'" :disabled="disabled || state.mode === 'none'"
                :model-value="state.linked" @update:model-value="setLinked" />
            </label>
            <label v-if="inspector && current?.direction === 'output' && state.comparison >= 0" class="display-field">
              <span>{{ zh ? '对照拉伸' : 'Comparison stretch' }}</span>
              <ToggleGroup class="scope-toggle" type="single" :allow-empty="false" :disabled="disabled || state.mode === 'none'"
                :aria-label="zh ? '对照拉伸' : 'Comparison stretch'" :model-value="state.sharedStretch ? 'shared' : 'independent'"
                @update:model-value="actions.display(state.mode, state.linked, $event === 'shared')">
                <ToggleGroupItem value="independent">{{ zh ? '独立' : 'Independent' }}</ToggleGroupItem>
                <ToggleGroupItem value="shared">{{ zh ? '统一（以输入为准）' : 'Use input curve' }}</ToggleGroupItem>
              </ToggleGroup>
            </label>
          </PopoverContent>
        </PopoverRoot>
        <Button v-if="!inspector" type="button" size="icon-sm" variant="secondary" icon="icon-[lucide--maximize-2]"
          :disabled="disabled" :aria-label="zh ? '打开检查器' : 'Open inspector'"
          :title="zh ? '打开检查器' : 'Open inspector'" @click="actions.inspect(true)" />
      </div>
    </div>
    <label v-if="inspector && current?.direction === 'output' && state.comparison >= 0 && inputs.length > 1" class="row">
      {{ zh ? '对照输入' : 'Compare with' }}
      <SingleSelect :accessible-label="zh ? '对照输入' : 'Compare with'" :model-value="state.comparison"
        :options="inputs" :disabled @update:model-value="compare" />
    </label>
    <div v-if="frames.length > 1" class="row" role="group" :aria-label="zh ? '序列帧' : 'Sequence frames'">
      <SingleSelect :accessible-label="zh ? '序列帧' : 'Sequence frame'" :model-value="state.frame"
        :options="frames" :disabled @update:model-value="selectFrame" />
      <Button type="button" size="icon-sm" variant="secondary" icon="icon-[lucide--chevron-left]"
        :disabled="disabled || state.frame <= 0" :aria-label="zh ? '上一帧' : 'Previous frame'"
        :title="zh ? '上一帧' : 'Previous frame'" @click="actions.frame(state.frame - 1)" />
      <span class="frame-count">{{ state.frame + 1 }} / {{ frames.length }}</span>
      <Button type="button" size="icon-sm" variant="secondary" icon="icon-[lucide--chevron-right]"
        :disabled="disabled || state.frame >= frames.length - 1" :aria-label="zh ? '下一帧' : 'Next frame'"
        :title="zh ? '下一帧' : 'Next frame'" @click="actions.frame(state.frame + 1)" />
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
.preview-toolbar.inspector {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 12px;
}
.inspector :deep([role="combobox"]) { height: 30px; min-height: 0; padding-block: 0; }
.primary { justify-content: space-between; }
.source-nav { min-width: 0; max-width: 100%; }
.source-toggle, .mode-toggle {
  display: flex;
  flex-wrap: wrap;
  height: auto;
  max-width: 100%;
  padding: .125rem;
  border-radius: .375rem;
  background: var(--secondary, var(--comfy-input-bg, #333));
}
.source-toggle :deep(button), .mode-toggle :deep(button) {
  flex: 1 1 auto;
  height: auto;
  min-width: 0;
  padding: .25rem .5rem;
  white-space: normal;
  overflow-wrap: anywhere;
}
.actions {
  display: flex;
  align-items: center;
  gap: .25rem;
  margin-inline-start: auto;
}
.frame-count {
  color: var(--muted-foreground);
  font-size: var(--text-xs, .75rem);
  white-space: nowrap;
}
/* The Design System portal forwards the class to its content, outside the scoped root. */
:global(.astrophoto-node-display-popover) {
  box-sizing: border-box;
  width: min(16rem, calc(100vw - 16px));
  display: grid;
  gap: .5rem;
  padding: .625rem .75rem;
  font-size: var(--text-sm, .875rem);
  line-height: 1.25rem;
}
.display-field {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: .5rem;
  min-width: 0;
}
.display-field > span {
  color: var(--muted-foreground);
  font-size: var(--text-xs, .75rem);
}
</style>
