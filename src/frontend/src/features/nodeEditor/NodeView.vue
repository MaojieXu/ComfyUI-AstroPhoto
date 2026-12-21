<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import ImageInspector from '@/shared/components/image/ImageInspector.vue'
import { Button, SingleSelect } from '@/shared/ui'
import type { ViewProps } from '@/contracts/nodeEditor'
import { isResettable, resourceControls } from '@/contracts/nodeEditor'
import GeometryEditor from './GeometryEditor.vue'
import ParameterControl from './ParameterControl.vue'
import PreviewToolbar from './PreviewToolbar.vue'

const props = defineProps<ViewProps>()
const contentId = useId()
const activeFieldId = ref<string>()
const unavailable = computed(() => props.disabled || props.subgraph)
const source = computed(() => props.state.sources[props.state.selected])
const resetFields = computed(() => props.fields.filter(isResettable))
const canReset = computed(() => !props.disabled && resetFields.value.some(field =>
  !field.disabled && !Object.is(field.value, field.default),
))
const resetLabel = computed(() => props.zh ? '重置全部参数' : 'Reset all parameters')
const parameters = computed(() => props.fields.filter(field => field.kind !== 'rect' && field.kind !== 'points' && !resourceControls.includes(field.kind)))
const geometry = computed(() => {
  const selected = source.value
  if (unavailable.value || selected?.direction !== 'input') return []
  return props.fields.filter(field =>
    (field.kind === 'rect' || field.kind === 'points')
    && field.view === props.viewerId && field.relativeTo === selected.port,
  )
})
const geometryOptions = computed(() => geometry.value.map(field => ({ value: field.id, name: field.label })))
const activeField = computed(() => geometry.value.find(field => field.id === activeFieldId.value) ?? geometry.value[0])
const editablePicture = computed(() => !props.state.busy && !props.state.stale ? props.state.image : undefined)
const pictureMaxWidth = computed(() => {
  const image = props.state.image
  return image ? (320 * image.width / image.height) + 'px' : '100%'
})
const placeholder = computed(() => {
  const { zh, state } = props
  if (props.disabled) return zh ? '软件已停用，请在软件管理中启用。' : 'Enable this software in Software settings to preview.'
  if (props.subgraph) return zh ? '子图内暂不支持预览，请在根画布使用。' : 'Preview is available on the root canvas.'
  if (state.status) return state.status
  if (state.busy) return zh ? '正在加载预览…' : 'Loading preview…'
  if (state.stale) return zh ? '预览已过期，请刷新。' : 'Preview is out of date. Refresh to update.'
  if (source.value?.direction === 'input') return zh ? '连接或选择输入后刷新预览。' : 'Connect or select an input, then refresh.'
  if (source.value) return zh ? '刷新以查看输出预览。' : 'Refresh to preview the output.'
  return zh ? '没有可预览的图像端口。' : 'No image ports are available to preview.'
})
const overlayStatus = computed(() => {
  const { zh, state } = props
  if (state.busy) return zh ? '正在加载…' : 'Loading…'
  if (state.stale) return zh ? '预览已过期' : 'Preview out of date'
  return ''
})
const compactStatus = computed(() => {
  const { zh, state } = props
  if (props.disabled || props.subgraph) return placeholder.value
  if (state.busy) return zh ? '正在加载…' : 'Loading…'
  if (state.stale) return zh ? '预览已过期' : 'Preview out of date'
  return state.status
})

function selectGeometry(value: string | number | undefined) {
  if (typeof value === 'string') activeFieldId.value = value
}
</script>

<template>
  <section class="astrophoto-ui ap-node-view" @pointerdown.stop @wheel.stop @keydown.stop>
    <div class="node-actions">
      <Button class="preview-toggle" type="button" size="sm" variant="secondary" :disabled="unavailable && !state.expanded" :aria-expanded="state.expanded"
        :aria-controls="state.expanded ? contentId : undefined" @click="actions.expand(!state.expanded)">
        <i class="chevron icon-[lucide--chevron-right]" :class="{ open: state.expanded }" aria-hidden="true" />
        {{ zh ? '预览' : 'Preview' }}
      </Button>
      <small v-if="!state.expanded && compactStatus" role="status">{{ compactStatus }}</small>
      <Button v-if="resetFields.length" class="reset-parameters" type="button" size="unset" variant="textonly"
        icon="icon-[lucide--rotate-ccw]" :aria-label="resetLabel" :title="resetLabel"
        :disabled="!canReset" @click="actions.reset()" />
    </div>
    <div v-if="state.expanded" :id="contentId" class="preview-content">
      <PreviewToolbar v-if="!unavailable" :zh :state :actions />
      <SingleSelect v-if="editablePicture && geometryOptions.length > 1" :options="geometryOptions"
        :accessible-label="zh ? '图像选区' : 'Geometry field'" :model-value="activeField?.id"
        @update:model-value="selectGeometry" />
      <div v-if="state.image && !unavailable" class="viewport" :aria-busy="state.busy">
        <div class="picture">
          <img :src="state.image.url" :alt="source?.label || title" :width="state.image.width"
            :height="state.image.height" draggable="false">
          <div v-if="activeField && editablePicture" class="geometry-layer">
            <GeometryEditor :key="activeField.id" :field="activeField" :picture="editablePicture" :zoom="1" :zh
              :write="actions.write" />
          </div>
        </div>
        <span v-if="overlayStatus" class="progress" role="status">{{ overlayStatus }}</span>
      </div>
      <div v-else class="placeholder" role="status">{{ placeholder }}</div>
      <small v-if="state.image && !unavailable && state.status" role="status">{{ state.status }}</small>
      <template v-if="editablePicture">
        <GeometryEditor v-for="field in geometry" :key="field.id" :field :picture="editablePicture" :zoom="1" :zh
          :write="actions.write" fields-only />
      </template>
    </div>
  </section>

  <ImageInspector v-if="state.inspector" v-bind="props">
    <template #toolbar>
      <PreviewToolbar :zh :state :actions :disabled="unavailable" inspector />
    </template>
    <template #parameters>
      <div class="parameters">
        <small v-if="!state.status && (unavailable || !state.image || overlayStatus)" role="status">
          {{ unavailable || !state.image ? placeholder : overlayStatus }}
        </small>
        <div v-if="resetFields.length">
          <Button type="button" size="sm" variant="secondary" :disabled="!canReset"
            @click="actions.reset()">{{ resetLabel }}</Button>
        </div>
        <ParameterControl v-for="field in parameters" :key="field.id" :field :zh :disabled
          :write="actions.write" />
        <template v-if="editablePicture">
          <SingleSelect v-if="geometryOptions.length > 1" :options="geometryOptions"
            :accessible-label="zh ? '图像选区' : 'Geometry field'" :model-value="activeField?.id"
            @update:model-value="selectGeometry" />
          <GeometryEditor v-for="field in geometry" :key="field.id" :field :picture="editablePicture" :zoom="1" :zh
            :write="actions.write" fields-only />
        </template>
      </div>
    </template>
    <template v-if="activeField && editablePicture" #editor="{ zoom }">
      <GeometryEditor :key="activeField.id" :field="activeField" :picture="editablePicture" :zoom :zh
        :write="actions.write" />
    </template>
  </ImageInspector>
</template>

<style scoped>
.ap-node-view, .preview-content, .parameters {
  display: grid;
  min-width: 0;
  gap: .375rem;
}
.ap-node-view {
  height: auto;
  padding: .25rem;
  color: var(--foreground, var(--input-text, #eee));
  font-size: .8125rem;
  container-type: inline-size;
}
.node-actions {
  display: flex;
  align-items: center;
  gap: .5rem;
  min-width: 0;
}
.node-actions small {
  min-width: 0;
  color: var(--muted-foreground);
  text-align: end;
  overflow-wrap: anywhere;
}
.preview-toggle {
  margin-inline-end: auto;
  display: inline-flex;
  align-items: center;
  gap: .25rem;
}
.reset-parameters {
  flex: none;
  width: 28px;
  height: 28px;
  padding: 0;
}
.reset-parameters :deep(i) { font-size: 16px; }
.reset-parameters:active { transform: scale(.94); }
.chevron {
  flex: none;
  transition: transform .12s ease;
}
.chevron.open { transform: rotate(90deg); }
@media (prefers-reduced-motion: reduce) {
  .chevron { transition: none; }
}
.viewport {
  position: relative;
  display: grid;
  place-items: center;
  overflow: hidden;
  background: var(--secondary, var(--comfy-input-bg, #333));
  border-radius: .25rem;
}
.parameters { container-type: inline-size; }
.picture {
  position: relative;
  width: min(100%, v-bind(pictureMaxWidth));
}
.picture img {
  display: block;
  width: 100%;
  height: auto;
}
.geometry-layer {
  position: absolute;
  inset: 0;
}
.progress, small {
  overflow-wrap: anywhere;
}
.placeholder {
  padding: .125rem 0;
  color: var(--muted-foreground);
  font-size: var(--text-xs, .75rem);
  line-height: 1rem;
}
.progress {
  position: absolute;
  inset: .375rem .375rem auto auto;
  padding: .25rem .5rem;
  border-radius: .25rem;
  background: var(--background, #222);
  pointer-events: none;
}
</style>
