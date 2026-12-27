<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Switch } from '@/shared/ui'
import ParameterGroup from './ParameterGroup.vue'
import ParameterControl from './ParameterControl.vue'
import type { Field, Picture, Rect, Size, ViewerActions } from '@/contracts/nodeEditor'
import {
  drawRect, edge, fits, handleCenter, handles, type Handle, type Point,
} from '../geometry/coordinates'
import {
  applySizeCentered, autoGrid, channelModeFromFields, dragRegion,
  gridSizeFromFields, pointRegion, readRegions, rectOf, regionReportState,
  replaceRegion, resizeRegionGeometry, sameRect, withEnabled, withGeometry,
  withOverride, withoutOverride,
  type ChannelMode, type Region, type RegionOverride, type RegionReport, type RegionReportState,
} from '../model/regions'

const props = defineProps<{
  field: Field
  picture: Picture
  zoom: number
  zh: boolean
  write: ViewerActions['write']
  fieldsOnly?: boolean
  hidden?: boolean
  fields: Field[]
  selected: number
  focusRegion?: (box: Rect) => void
  reports?: RegionReport[]
  detect?: () => void
  ratioLocked?: boolean
  defaultSize?: Size
}>()

const settingsOpen = defineModel<boolean>('settingsOpen', { default: false })
const emit = defineEmits<{
  hide: []
  select: [index: number]
  lock: [value: boolean]
  defaultSizeChanged: [regionSize: Size]
}>()

type RegionDrag = {
  kind: 'region'
  pointer: number
  start: Point
  index: number
  region: Region
  box: Rect
  handle: Handle
}
type DrawDrag = {
  kind: 'draw'
  pointer: number
  start: Point
  startEdge: Point
}
type Drag = RegionDrag | DrawDrag
type RegionDraft = { index: number; region: Region }
type InvalidKind = 'input' | 'apply'

const svg = useTemplateRef<SVGSVGElement>('overlay')
const size = computed<Size>(() => props.picture.original)
const gridSize = computed(() => gridSizeFromFields(props.fields, props.field.regions?.grid))
const gridRegions = computed(() => gridSize.value === undefined ? [] : autoGrid(size.value, gridSize.value))
const automatic = computed(() => props.field.value === null && gridSize.value !== undefined)
const regions = computed<Region[]>(() => {
  if (props.field.value === null) return automatic.value ? gridRegions.value : []
  return Array.isArray(props.field.value) ? readRegions(props.field.value) : []
})
const selectedIndex = computed(() => (
  Number.isInteger(props.selected) && props.selected >= 0 && props.selected < regions.value.length
    ? props.selected
    : -1
))
const selectedRegion = computed(() => selectedIndex.value >= 0 ? regions.value[selectedIndex.value] : undefined)
const filter = computed(() => props.fields.find(field => field.id === props.field.regions?.autoFilter))
const excluded = computed(() => regions.value.filter(region => region.enabled === false).length)
const reviewing = computed(() => !!filter.value && !filter.value.value && props.picture.detected
  && props.reports?.length === regions.value.length)
const suggestions = computed(() => new Set(reviewing.value ? props.reports?.flatMap((report, index) =>
  regions.value[index].enabled !== false && regionReportState(report) === 'rejected' ? [index] : []) : []))

function applyFilter(restore: boolean) {
  if (props.field.disabled || !(restore ? excluded.value : suggestions.value.size)) return
  const next = regions.value.map((region, index) => {
    if (restore && region.enabled === false) return withEnabled(region, true)
    return !restore && suggestions.value.has(index) ? withEnabled(region, false) : region
  })
  props.write(props.field.id, next)
}

const getRegionReport = (regionIndex: number) => props.reports?.[regionIndex]
const selectedReport = computed(() => selectedIndex.value >= 0 ? getRegionReport(selectedIndex.value) : undefined)
const selectedRect = computed<Rect>(() => selectedRegion.value ? rectOf(selectedRegion.value) : [0, 0, 0, 0])
const selectedOverrides = computed<RegionOverride>(() => selectedRegion.value?.override ?? {})
const hasOverride = computed(() => Object.keys(selectedOverrides.value).length > 0)

const localRatioLocked = ref(false)
const ratioLocked = computed(() => props.ratioLocked ?? localRatioLocked.value)
const localDefaultSize = ref<Size>(props.field.regions?.defaultSize ?? [32, 32])
const manualSize = computed<Size>(() => props.defaultSize ?? localDefaultSize.value)
const invalid = ref<InvalidKind>()
function toggleRatioLocked() {
  if (props.field.disabled) return
  const next = !ratioLocked.value
  localRatioLocked.value = next
  emit('lock', next)
}

function changeDefaultSize(event: Event, column: 0 | 1) {
  const input = event.currentTarget as HTMLInputElement
  const value = input.valueAsNumber
  const previous = manualSize.value[column]
  if (!Number.isSafeInteger(value) || value < 1) {
    input.value = String(previous)
    invalid.value = 'input'
    return
  }
  invalid.value = undefined
  if (value === previous) return
  const next: Size = [...manualSize.value]
  next[column] = value
  if (ratioLocked.value) next[1 - column] = Math.max(1, Math.round(next[1 - column] * value / previous))
  localDefaultSize.value = next
  emit('defaultSizeChanged', next)
}

const drag = shallowRef<Drag>()
const draft = shallowRef<RegionDraft>()
const drawBox = shallowRef<Rect>()

const overlayRegions = computed(() => {
  if (!draft.value) return regions.value
  return replaceRegion(regions.value, draft.value.index, draft.value.region)
})
const drawableRegions = computed(() => overlayRegions.value
  .map((region, regionIndex) => ({ region, index: regionIndex }))
  .filter(({ region }) => fits(rectOf(region), size.value)))
const activeIndex = computed(() => drag.value?.kind === 'region' ? drag.value.index : selectedIndex.value)
const activeRegion = computed(() => activeIndex.value >= 0 ? overlayRegions.value[activeIndex.value] : undefined)

function statusAt(index: number, region?: Region): RegionReportState | 'suggested' {
  if (region?.enabled === false) return 'disabled'
  if (suggestions.value.has(index)) return 'suggested'
  const report = getRegionReport(index)
  if (filter.value && !filter.value.value && !reviewing.value) return 'pending'
  if (report) return regionReportState(report)
  return 'pending'
}

const radius = shallowRef<Point>([1, 1])
function measure() {
  const overlay = svg.value
  if (!overlay) return
  const matrix = typeof overlay.getScreenCTM === 'function' ? overlay.getScreenCTM() : null
  if (matrix) {
    const sx = Math.hypot(matrix.a, matrix.b)
    const sy = Math.hypot(matrix.c, matrix.d)
    if (sx > 0 && sy > 0) radius.value = [5 / sx, 5 / sy]
    return
  }
  const bounds = overlay.getBoundingClientRect()
  if (bounds.width > 0 && bounds.height > 0 && size.value[0] > 0 && size.value[1] > 0) {
    radius.value = [5 * size.value[0] / bounds.width, 5 * size.value[1] / bounds.height]
  }
}
watch(svg, (element, _, onCleanup) => {
  if (!element) return
  if (typeof ResizeObserver !== 'undefined') {
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    onCleanup(() => observer.disconnect())
  }
  measure()
}, { flush: 'post' })
watch(() => props.zoom, measure, { flush: 'post' })

const boxRadius = computed<Point>(() => {
  const region = activeRegion.value
  if (!region) return radius.value
  return [
    Math.min(radius.value[0], region.width / 5),
    Math.min(radius.value[1], region.height / 5),
  ]
})

function position(event: PointerEvent): Point | undefined {
  const overlay = svg.value
  if (!overlay) return
  const matrix = typeof overlay.getScreenCTM === 'function' ? overlay.getScreenCTM() : null
  if (matrix && typeof DOMPoint !== 'undefined') {
    try {
      const { x, y } = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse())
      if (Number.isFinite(x) && Number.isFinite(y)) return [x, y]
    } catch {
      // Fall back to the rendered bounds when CTM data is unavailable.
    }
  }
  const bounds = overlay.getBoundingClientRect()
  if (bounds.width <= 0 || bounds.height <= 0) return
  const x = (event.clientX - bounds.left) * size.value[0] / bounds.width
  const y = (event.clientY - bounds.top) * size.value[1] / bounds.height
  if (Number.isFinite(x) && Number.isFinite(y)) return [x, y]
}

function regionTarget(target: EventTarget | null) {
  const element = target instanceof Element ? target.closest<SVGElement>('[data-region]') : null
  if (!element) return
  const index = Number(element.dataset.region)
  if (!Number.isInteger(index) || index < 0 || index >= regions.value.length) return
  const raw = element.dataset.handle
  const handle: Handle = raw === 'move' || !raw
    ? 'move'
    : handles.find(side => side === raw) ?? 'move'
  return { index, handle }
}

function start(event: PointerEvent) {
  const overlay = svg.value
  if (!overlay || event.button !== 0 || event.ctrlKey || drag.value || props.field.disabled) return
  const startPoint = position(event)
  if (!startPoint) return
  const target = automatic.value && !reviewing.value ? undefined : regionTarget(event.target)
  event.preventDefault()
  event.stopPropagation()
  overlay.focus({ preventScroll: true })
  try {
    overlay.setPointerCapture(event.pointerId)
  } catch {
    // Synthetic pointer events may not own an active pointer.
  }
  if (target) {
    if (target.index !== selectedIndex.value) emit('select', target.index)
    const region = regions.value[target.index]
    drag.value = {
      kind: 'region',
      pointer: event.pointerId,
      start: startPoint,
      index: target.index,
      region,
      box: rectOf(region),
      handle: target.handle,
    }
  } else {
    drag.value = {
      kind: 'draw',
      pointer: event.pointerId,
      start: startPoint,
      startEdge: edge(startPoint, size.value),
    }
  }
}

function move(event: PointerEvent) {
  const active = drag.value
  if (!active || active.pointer !== event.pointerId) return
  event.stopPropagation()
  const current = position(event)
  if (!current) return
  const dx = current[0] - active.start[0]
  const dy = current[1] - active.start[1]
  if (active.kind === 'region') {
    const region = dragRegion(
      active.region,
      active.handle,
      [dx, dy],
      size.value,
      ratioLocked.value || event.shiftKey,
    )
    if (sameRect(rectOf(region), active.box)) {
      draft.value = undefined
      return
    }
    draft.value = { index: active.index, region }
    return
  }
  const box = drawRect(active.startEdge, edge(current, size.value))
  drawBox.value = box[2] > 0 || box[3] > 0 ? box : undefined
}

function cancel() {
  const pointer = drag.value?.pointer
  drag.value = undefined
  draft.value = undefined
  drawBox.value = undefined
  const overlay = svg.value
  if (pointer !== undefined && overlay) {
    try {
      if (overlay.hasPointerCapture(pointer)) overlay.releasePointerCapture(pointer)
    } catch {
      // The pointer may already have been released by the browser.
    }
  }
}

function cancelPointer(event: PointerEvent) {
  if (drag.value?.pointer === event.pointerId) cancel()
}

function escape(event: KeyboardEvent) {
  if (drag.value) {
    event.preventDefault()
    event.stopPropagation()
    cancel()
    return
  }
  if (selectedIndex.value >= 0) {
    event.preventDefault()
    event.stopPropagation()
    emit('select', -1)
  }
}

function appendRegion(region: Region) {
  if (props.field.disabled) return
  const next = [...(automatic.value && !reviewing.value ? [] : regions.value), region]
  invalid.value = undefined
  props.write(props.field.id, next)
  emit('select', next.length - 1)
}

function finish(event: PointerEvent) {
  const active = drag.value
  if (!active || active.pointer !== event.pointerId) return
  move(event)
  const regionDraft = draft.value
  const box = drawBox.value
  cancel()
  if (props.field.disabled) return
  if (active.kind === 'region') {
    if (regionDraft && !sameRect(rectOf(regionDraft.region), active.box)) {
      invalid.value = undefined
      props.write(props.field.id, replaceRegion(regions.value, active.index, regionDraft.region))
    }
    return
  }
  if (box) {
    if (box[2] > 0 && box[3] > 0 && fits(box, size.value)) {
      appendRegion({ x: box[0], y: box[1], width: box[2], height: box[3] })
    }
    return
  }
  appendRegion(pointRegion(active.start, size.value, manualSize.value))
}

function focusAt(index: number) {
  if (props.field.disabled) return
  const region = regions.value[index]
  if (region) props.focusRegion?.(rectOf(region))
}

function generateGrid() {
  if (props.field.disabled || !gridRegions.value.length) return
  invalid.value = undefined
  props.write(props.field.id, autoGrid(size.value, gridSize.value!, manualSize.value))
  if (selectedIndex.value >= 0) emit('select', -1)
}

function clearRegions() {
  if (props.field.disabled || !regions.value.length) return
  invalid.value = undefined
  props.write(props.field.id, [])
  if (props.selected !== -1) emit('select', -1)
}

function addCenterRegion() {
  if (props.field.disabled || size.value[0] <= 0 || size.value[1] <= 0) return
  appendRegion(pointRegion([size.value[0] / 2, size.value[1] / 2], size.value, manualSize.value))
}

function deleteRegion(index: number) {
  if (props.field.disabled || index < 0 || index >= regions.value.length) return
  const next = regions.value.filter((_, itemIndex) => itemIndex !== index)
  invalid.value = undefined
  props.write(props.field.id, next)
  if (props.selected === index) emit('select', next.length ? Math.min(index, next.length - 1) : -1)
  else if (props.selected > index) emit('select', props.selected - 1)
}

function replaceSelected(region: Region) {
  if (props.field.disabled || selectedIndex.value < 0) return
  invalid.value = undefined
  props.write(props.field.id, replaceRegion(regions.value, selectedIndex.value, region))
}

function changeGeometry(event: Event, column: number) {
  const input = event.currentTarget as HTMLInputElement
  const region = selectedRegion.value
  if (!region) return
  const previous = rectOf(region)
  const nextValue = input.valueAsNumber
  if (column >= 2) {
    const box = resizeRegionGeometry(
      region,
      column as 2 | 3,
      nextValue,
      size.value,
      ratioLocked.value,
    )
    if (!box) {
      input.value = String(previous[column])
      invalid.value = 'input'
      return
    }
    invalid.value = undefined
    if (!sameRect(box, previous)) replaceSelected(withGeometry(region, box))
    return
  }
  const next: Rect = [...previous]
  next[column] = nextValue
  if (!fits(next, size.value)) {
    input.value = String(previous[column])
    invalid.value = 'input'
    return
  }
  invalid.value = undefined
  if (next[column] !== previous[column]) replaceSelected(withGeometry(region, next))
}

function applyAllSize() {
  const region = selectedRegion.value
  if (props.field.disabled || !region || !regions.value.length) return
  const next = applySizeCentered(regions.value, region.width, region.height, size.value)
  if (!next) {
    invalid.value = 'apply'
    return
  }
  invalid.value = undefined
  if (next.some((item, index) => !sameRect(rectOf(item), rectOf(regions.value[index])))) {
    props.write(props.field.id, next)
  }
}

function restoreInheritance() {
  const region = selectedRegion.value
  if (props.field.disabled || !region || !hasOverride.value) return
  replaceSelected(withoutOverride(region))
}

function numberKey(event: KeyboardEvent, value: number) {
  const input = event.currentTarget as HTMLInputElement
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    input.value = String(value)
    invalid.value = undefined
    input.blur()
  } else if (event.key === 'Enter') {
    input.blur()
  }
}

function setEnabled(enabled: boolean) {
  const region = selectedRegion.value
  if (region) replaceSelected(withEnabled(region, enabled))
}

const overrides = computed(() => Object.entries(props.field.regions?.overrides ?? {}).flatMap(([key, id]) => {
  const field = props.fields.find(item => item.id === id)
  return field ? [{ key, field: { ...field, value: selectedOverrides.value[key] ?? field.value } }] : []
}))

function updateOverride(key: string, value: unknown) {
  const region = selectedRegion.value
  const field = overrides.value.find(item => item.key === key)?.field
  if (!region || !field || field.disabled || props.field.disabled) return
  if (value !== undefined && typeof value !== 'string' && typeof value !== 'number') return
  if (typeof value === 'number' && (!Number.isFinite(value) || value < (field.min ?? -Infinity)
    || value > (field.max ?? Infinity))) return
  replaceSelected(withOverride(region, key, value))
}

watch([
  () => props.field.id,
  () => props.field.value,
  () => props.field.disabled,
  () => props.picture.pixelBytes,
  () => props.picture.generation,
  () => size.value[0],
  () => size.value[1],
  () => props.fieldsOnly,
  () => gridSize.value,
], () => {
  cancel()
  invalid.value = undefined
}, { flush: 'sync', deep: true })
watch(() => props.selected, () => {
  invalid.value = undefined
})
onBeforeUnmount(cancel)

const labels = computed(() => props.zh
  ? ['X', 'Y', '宽度', '高度']
  : ['X', 'Y', 'Width', 'Height'])
const { t } = useI18n()
const formatRegionLabel = (regionIndex: number) => t('nodePreviewRegion', { number: regionIndex + 1 })
const formatRegionBounds = (region: Region) => `${region.x}, ${region.y} · ${region.width} x ${region.height}`

const reasonLabels: Record<string, [string, string]> = {
  accepted: ['已采纳', 'Accepted'],
  disabled: ['已禁用', 'Disabled'],
  insufficient: ['有效像素不足', 'Insufficient valid pixels'],
  dispersion: ['离散度超限', 'Dispersion limit'],
  model_rejection: ['模型拟合剔除', 'Rejected by model fit'],
  linked_model_rejection: ['联动模型拟合剔除', 'Rejected by linked model fit'],
  fit_limit: ['继续剔除将无法拟合，保留上一轮结果', 'Further rejection would prevent fitting. Retained previous fit.'],
}
function reasonLabel(reason: string): string {
  const labels = reasonLabels[reason] ?? [reason, reason]
  return props.zh ? labels[0] : labels[1]
}

function reportSummaryAt(index: number): string {
  const report = getRegionReport(index)
  if (!report) return ''
  const valid = report.valid.map(count => `${count}/${report.total}`).join(' / ')
  return `${reasonLabel(report.reason)} · ${props.zh ? '有效' : 'Valid'} ${valid}`
}

function channelLabel(length: number, index: number): string {
  if (length === 1) return props.zh ? '单通道' : 'Mono'
  if (length === 3) {
    const labels = props.zh ? ['红', '绿', '蓝'] : ['Red', 'Green', 'Blue']
    return labels[index] ?? `C${index + 1}`
  }
  return `C${index + 1}`
}

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '-'
  const rounded = Number(value.toPrecision(5))
  return String(Object.is(rounded, -0) ? 0 : rounded)
}

function formatResidual(value: number | null | undefined): string {
  if (value === null || value === undefined) return props.zh ? '未拟合' : 'Not fitted'
  return formatNumber(value)
}

const modeEntries = computed(() => {
  return (props.field.regions?.indicators ?? []).flatMap(id => {
    const field = props.fields.find(item => item.id === id)
    const channelMode = channelModeFromFields(props.fields, id)
    return field && channelMode ? [{ id, label: field.label, channelMode }] : []
  })
})
function channelModeLabel(value: ChannelMode): string {
  if (value === 'linked') return props.zh ? '通道联动' : 'Linked'
  return props.zh ? '各通道独立' : 'Independent'
}

const invalidMessage = computed(() => invalid.value === 'apply'
  ? (props.zh
    ? '应用该尺寸会使区域超出图像范围。'
    : 'Applying this size would move at least one region outside the image.')
  : (props.zh
    ? '请输入图像范围内的整数坐标、有效尺寸和允许范围内的覆盖参数。'
    : 'Enter integer coordinates and valid dimensions within the image, with override values in range.'))
</script>

<template>
  <fieldset class="regions-editor" :class="fieldsOnly ? 'regions-fields' : 'regions-overlay'"
    :disabled="field.disabled" :aria-label="field.label" @pointerdown.stop
    @keydown.esc="escape">


    <svg v-if="!fieldsOnly && !hidden" ref="overlay" class="regions-canvas"
      :class="{ inactive: field.disabled, automatic }"
      :tabindex="field.disabled ? undefined : 0" :aria-label="field.label"
      :viewBox="`0 0 ${size[0]} ${size[1]}`" preserveAspectRatio="none"
      @pointerdown="start" @pointermove="move" @pointerup="finish"
      @pointercancel="cancelPointer" @lostpointercapture="cancelPointer"
      @keydown.delete.exact.prevent="!drag && deleteRegion(selectedIndex)">
      <g v-for="{ region, index } in drawableRegions" :key="index" :data-region-index="index"
        :data-status="statusAt(index, region)"
        :data-reason="getRegionReport(index)?.reason"
        :class="{ selected: index === activeIndex, disabled: region.enabled === false }"
        @dblclick.stop="focusAt(index)">
        <title>{{ formatRegionLabel(index) }} · {{ formatRegionBounds(region) }} {{ getRegionReport(index) ? reportSummaryAt(index) : '' }}</title>
        <rect :data-region="index" :data-region-index="index" data-handle="move" class="region-box"
          :x="region.x" :y="region.y" :width="region.width" :height="region.height" />
        <rect v-if="index === activeIndex" class="region-selection"
          :x="region.x" :y="region.y" :width="region.width" :height="region.height" />
        <template v-if="index === activeIndex">
          <ellipse v-for="side in handles" :key="side" :data-region="index" :data-region-index="index"
            :data-handle="side" class="region-handle" :cx="handleCenter(rectOf(region), side)[0]"
            :cy="handleCenter(rectOf(region), side)[1]" :rx="boxRadius[0]" :ry="boxRadius[1]"
            :style="{ cursor: `${side}-resize` }" />
        </template>

      </g>
      <rect v-if="drawBox" class="region-draft" :x="drawBox[0]" :y="drawBox[1]"
        :width="drawBox[2]" :height="drawBox[3]" />
    </svg>

    <div v-if="fieldsOnly" class="regions-panel">
      <ParameterGroup v-model:expanded="settingsOpen" :title="field.label + ' · ' + regions.length">
        <template v-if="filter">
          <ParameterControl :field="filter" :zh :disabled="field.disabled" :write />
          <div class="regions-toolbar">
            <Button v-if="!filter.value" size="sm" variant="secondary"
              :disabled="field.disabled || filter.disabled || !detect || excluded === regions.length" @click="detect?.()">
              {{ zh ? '检测异常框' : 'Detect outliers' }}
            </Button>
            <Button v-if="suggestions.size" size="sm" variant="primary" :disabled="field.disabled" @click="applyFilter(false)">
              {{ zh ? '确认排除' : 'Exclude' }} ({{ suggestions.size }})
            </Button>
            <Button size="sm" variant="secondary" :disabled="field.disabled || !excluded" @click="applyFilter(true)">
              {{ zh ? '恢复全部' : 'Restore all' }}
            </Button>
          </div>
          <small v-if="reviewing || excluded" role="status">
            {{ zh ? '启用' : 'Enabled' }} {{ regions.length - excluded }} · {{ zh ? '已排除' : 'Excluded' }} {{ excluded }}
            <template v-if="reviewing"> · {{ zh ? '建议排除' : 'Suggested' }} {{ suggestions.size }}</template>
          </small>
        </template>
        <div class="regions-toolbar">
          <Button size="sm" variant="secondary" @click="emit('hide')">{{ hidden ? (zh ? '显示框' : 'Show') : (zh ? '隐藏框' : 'Hide') }}</Button>
          <Button size="sm" variant="secondary" :disabled="!regions.length" @click="clearRegions">{{ zh ? '清空' : 'Clear' }}</Button>
          <div class="default-size" role="group" :aria-label="zh ? '手动新建尺寸' : 'Manual new size'">
        <label>
          <span>{{ zh ? '宽' : 'W' }}</span>
          <input type="number" min="1" step="1" :value="manualSize[0]" :disabled="field.disabled"
            :aria-label="zh ? '手动新建宽度' : 'Manual new width'"
            @change="changeDefaultSize($event, 0)" @keydown="numberKey($event, manualSize[0])">
        </label>
        <label>
          <span>{{ zh ? '高' : 'H' }}</span>
          <input type="number" min="1" step="1" :value="manualSize[1]" :disabled="field.disabled"
            :aria-label="zh ? '手动新建高度' : 'Manual new height'"
            @change="changeDefaultSize($event, 1)" @keydown="numberKey($event, manualSize[1])">
        </label>
      </div>

          <Button size="sm" variant="secondary" :aria-pressed="ratioLocked" @click="toggleRatioLocked">
            {{ zh ? '新建尺寸锁定比例' : 'Lock new size ratio' }}
          </Button>
          <Button v-if="gridSize !== undefined" size="sm" variant="secondary" :disabled="!gridRegions.length" @click="generateGrid">
            {{ zh ? '生成网格' : 'Generate grid' }}
          </Button>
          <Button size="sm" variant="secondary" @click="addCenterRegion">{{ zh ? '添加区域' : 'Add region' }}</Button>
        </div>
      </ParameterGroup>
      <div v-if="selectedRegion && !hidden" class="region-details" :data-region-index="selectedIndex">
        <div class="detail-heading">
          <strong>{{ formatRegionLabel(selectedIndex) }}</strong>
          <div class="detail-actions">
            <label class="enable-control">
              <Switch :model-value="selectedRegion.enabled !== false" :disabled="field.disabled" @update:model-value="setEnabled" />
              {{ zh ? '启用' : 'Enabled' }}
            </label>
            <Button size="sm" variant="secondary" :disabled="field.disabled" @click="deleteRegion(selectedIndex)">
              {{ zh ? '删除' : 'Delete' }}
            </Button>
          </div>
        </div>

        <details class="tools">
          <summary>{{ selectedRegion.width }} × {{ selectedRegion.height }} · {{ zh ? '属性' : 'Properties' }}</summary>
          <div class="region-options">
        <div class="region-toolbar-actions">
          <Button size="sm" variant="secondary" class="ratio-toggle" :aria-pressed="ratioLocked"
            :disabled="field.disabled" @click="toggleRatioLocked">
            {{ ratioLocked
              ? (zh ? '比例已锁定' : 'Ratio locked')
              : (zh ? '锁定比例' : 'Lock ratio') }}
          </Button>
          <Button size="sm" variant="secondary" class="apply-all"
            :disabled="field.disabled || !regions.length" @click="applyAllSize">
            {{ zh ? '应用全部' : 'Apply all' }}
          </Button>
        </div>

        <div class="geometry-grid">
          <label v-for="(name, column) in labels" :key="name">
            <span>{{ name }}</span>
            <input type="number" :min="column < 2 ? 0 : 1" step="1" :value="selectedRect[column]"
              :disabled="field.disabled" :aria-label="`${formatRegionLabel(selectedIndex)} ${name}`"
              @change="changeGeometry($event, column)" @keydown="numberKey($event, selectedRect[column])">
          </label>
        </div>

        <details v-if="selectedReport">
          <summary>{{ zh ? '采样统计' : 'Statistics' }}</summary>
        <div class="region-report" :data-status="regionReportState(selectedReport)">
          <div class="report-heading">
            <span>{{ zh ? '原框统计' : 'Source region statistics' }}</span>
            <strong>{{ reasonLabel(selectedReport.reason) }}</strong>
          </div>
          <div v-for="(count, channel) in selectedReport.valid" :key="channel"
            class="report-channel" :data-accepted="selectedReport.accepted[channel] === true">
            <span class="channel-name">{{ channelLabel(selectedReport.valid.length, channel) }}</span>
            <span>{{ zh ? '有效' : 'Valid' }} {{ count }}/{{ selectedReport.total }}</span>
            <span>{{ zh ? '水平' : 'Level' }} {{ formatNumber(selectedReport.levels?.[channel]) }}</span>
            <span>{{ zh ? '离散度' : 'Dispersion' }} {{ formatNumber(selectedReport.dispersion?.[channel]) }}</span>
            <span>{{ zh ? '残差 σ' : 'Residual σ' }} {{ formatResidual(selectedReport.residual_sigma?.[channel]) }}</span>
            <strong class="channel-state" :data-accepted="selectedReport.accepted[channel] === true">
              {{ selectedReport.accepted[channel]
                ? (zh ? '采纳' : 'Accepted')
                : (zh ? '未采纳' : 'Rejected') }}
            </strong>
          </div>
        </div>

        </details>
        <details v-if="overrides.length || modeEntries.length">
          <summary>{{ zh ? '独立排异设置' : 'Overrides' }}</summary>
        <div v-if="modeEntries.length" class="channel-modes">
          <small v-for="modeEntry in modeEntries" :key="modeEntry.id">
            {{ modeEntry.label }}: {{ channelModeLabel(modeEntry.channelMode) }}
          </small>
        </div>

        <div class="override-group">
          <div class="override-heading">
            <small class="override-title">{{ zh ? '区域覆盖' : 'Region override' }}</small>
            <Button size="sm" variant="secondary" class="restore-inheritance"
              :disabled="field.disabled || !hasOverride" @click="restoreInheritance">
              {{ zh ? '恢复继承' : 'Restore inheritance' }}
            </Button>
          </div>
          <div v-for="overrideField in overrides" :key="overrideField.key">
            <ParameterControl :field="overrideField.field" :zh :disabled="field.disabled"
              :write="(_, value) => updateOverride(overrideField.key, value)" />
            <Button size="sm" variant="textonly" :disabled="selectedOverrides[overrideField.key] === undefined"
              @click="updateOverride(overrideField.key, undefined)">{{ t('nodePreviewInherit') }}</Button>
          </div>
        </div>
        </details>
        <small v-if="invalid" class="invalid" role="status">{{ invalidMessage }}</small>
          </div>
        </details>
      </div>
    </div>
  </fieldset>
</template>

<style scoped>
.regions-editor {
  min-inline-size: 0;
  min-block-size: 0;
  margin: 0;
  border: 0;
  color: var(--foreground, inherit);
  font-size: inherit;
}
.regions-fields {
  display: grid;
  gap: .375rem;
  padding: 0;
}
.regions-fields > legend {
  padding: 0;
}
.regions-overlay {
  position: absolute;
  inset: 0;
  display: block;
  padding: 0;
}
.regions-canvas {
  display: block;
  width: 100%;
  height: 100%;
  touch-action: none;
  cursor: crosshair;
}
.regions-canvas.inactive {
  pointer-events: none;
  opacity: .65;
}
.regions-canvas :is(rect, ellipse) {
  stroke: #111;
  vector-effect: non-scaling-stroke;
}
.regions-canvas ellipse {
  fill: #fff;
}

.regions-canvas .region-box {
  fill: rgb(255 255 255 / 12%);
  stroke: #fff;
  cursor: move;
}
.regions-canvas.automatic .region-box {
  fill: rgb(255 255 255 / 6%);
  stroke-dasharray: 3 2;
  cursor: crosshair;
}
.regions-canvas [data-status="accepted"] > .region-box {
  fill: rgb(74 222 128 / 12%);
  stroke: var(--success, #4ade80);
}
.regions-canvas [data-status="suggested"] > .region-box {
  fill: rgb(251 146 60 / 22%);
  stroke: #fb923c;
  stroke-dasharray: 4 2;
}
.regions-canvas [data-status="rejected"] > .region-box {
  fill: rgb(255 112 102 / 12%);
  stroke: var(--destructive, #ff7066);
  stroke-dasharray: 4 3;
}
.regions-canvas [data-status="pending"] > .region-box {
  stroke: #fff;
  stroke-dasharray: 4 3;
}
.regions-canvas [data-status="partial"] > .region-box {
  fill: rgb(250 204 21 / 12%);
  stroke: var(--warning, #facc15);
  stroke-dasharray: 4 3;
}
.regions-canvas .selected > .region-box {
  fill: rgb(77 166 255 / 18%);
  stroke-width: 2.5px;
}
.regions-canvas .selected > .region-selection {
  fill: none;
  stroke: var(--ring, #9bd4ff);
  stroke-width: 1.5px;
  stroke-dasharray: 5 3;
  pointer-events: none;
}
.regions-canvas :is(.disabled, [data-status="disabled"]) > .region-box {
  fill: rgb(248 113 113 / 14%);
  stroke: var(--destructive, #ff7066);
  stroke-dasharray: 4 3;
  opacity: .65;
}
.regions-canvas .selected.disabled > .region-box,
.regions-canvas .selected[data-status="disabled"] > .region-box {
  opacity: 1;
}
.region-handle {
  cursor: pointer;
}
.regions-canvas .region-draft {
  fill: rgb(255 255 255 / 16%);
  stroke: #fff;
  stroke-dasharray: 4 3;
  pointer-events: none;
}
.regions-panel {
  display: grid;
  min-width: 0;
  gap: .375rem;
}
.regions-toolbar,
.detail-heading,
.detail-actions,
.region-toolbar-actions,
.override-heading,
.report-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .25rem;
  min-width: 0;
}
.default-size {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .25rem .5rem;
  min-width: 0;
  color: var(--muted-foreground);
}
.default-size label {
  display: inline-flex;
  align-items: center;
  gap: .25rem;
}
.default-size input {
  width: 4.5rem;
  min-width: 0;
  font: inherit;
}
.regions-toolbar button,
.detail-actions button,
.region-toolbar-actions button,
.restore-inheritance {
  padding: .125rem .375rem;
  min-height: 1.5rem;
  font: inherit;
}
.ratio-toggle[aria-pressed="true"] {
  border-color: var(--primary, #7dd3fc);
  background: var(--secondary, rgb(255 255 255 / 8%));
}
.detail-heading > strong {
  margin-inline-end: auto;
}
.enable-control {
  display: inline-flex;
  align-items: center;
  gap: .25rem;
}
.geometry-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: .25rem;
  min-width: 0;
}
.region-details label {
  display: grid;
  min-width: 0;
  gap: .125rem;
  color: var(--muted-foreground);
}
.region-details input:not([type="checkbox"]),
.region-details select {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  font: inherit;
}
.region-details label small {
  color: var(--muted-foreground);
  overflow-wrap: anywhere;
}
.region-report {
  display: grid;
  min-width: 0;
  gap: .25rem;
  padding: .375rem;
  border: 1px solid var(--border, #555);
  border-radius: .25rem;
  font-size: .75rem;
}
.region-report[data-status="accepted"] {
  border-color: color-mix(in srgb, var(--success, #4ade80) 55%, transparent);
}
.region-report[data-status="partial"] {
  border-color: color-mix(in srgb, var(--warning, #facc15) 55%, transparent);
}
.region-report[data-status="rejected"] {
  border-color: color-mix(in srgb, var(--destructive, #ff7066) 55%, transparent);
}
.region-report[data-status="disabled"] {
  border-color: #94a3b8;
}
.report-heading {
  justify-content: space-between;
}
.region-report[data-status="accepted"] .report-heading strong {
  color: var(--success, #4ade80);
}
.region-report[data-status="partial"] .report-heading strong {
  color: var(--warning, #facc15);
}
.region-report[data-status="rejected"] .report-heading strong {
  color: var(--destructive, #ff7066);
}
.region-report[data-status="disabled"] .report-heading strong {
  color: var(--muted-foreground);
}
.report-channel {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: .125rem .375rem;
  min-width: 0;
  padding-inline-start: .25rem;
  border-inline-start: 2px solid transparent;
}
.report-channel[data-accepted="true"] {
  border-inline-start-color: var(--success, #4ade80);
}
.report-channel[data-accepted="false"] {
  border-inline-start-color: var(--destructive, #ff7066);
}
.channel-name {
  font-weight: 600;
}
.channel-state {
  margin-inline-start: auto;
}
.channel-state[data-accepted="true"] {
  color: var(--success, #4ade80);
}
.channel-state[data-accepted="false"] {
  color: var(--destructive, #ff7066);
}
.channel-modes {
  display: flex;
  flex-wrap: wrap;
  gap: .125rem .5rem;
  color: var(--muted-foreground);
}
.override-group {
  display: grid;
  min-width: 0;
  gap: .25rem;
}
.override-title {
  color: var(--muted-foreground);
  min-width: 0;
  margin-inline-end: auto;
  overflow-wrap: anywhere;
}
.invalid {
  color: var(--destructive, #f87171);
  overflow-wrap: anywhere;
}
.region-details, .region-options {
  display: grid;
  min-width: 0;
  gap: .5rem;
}
.regions-toolbar { justify-content: flex-start; gap: 6px; }
.tools[open] { flex: 1 0 100%; }
summary { cursor: pointer; padding-block: .35rem; }
.region-details .enable-control { display: flex; align-items: center; }
.default-size input, .geometry-grid input { background: var(--secondary, #333); padding: .25rem; border-radius: .25rem; }
</style>
