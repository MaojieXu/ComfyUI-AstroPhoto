<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'
import ParameterGroup from './ParameterGroup.vue'
import type { Field, Picture, Rect, ViewerActions } from '@/contracts/nodeEditor'
import {
  dragRect, drawRect, edge, fits, handleCenter, handles, isPoint, isRect, pixel,
  type Handle, type Point,
} from '../geometry/coordinates'

const props = defineProps<{
  field: Field
  picture: Picture
  zoom: number
  zh: boolean
  write: ViewerActions['write']
  fieldsOnly?: boolean
}>()

type Drag = { pointer: number; start: Point } & (
  | { kind: 'rect'; box: Rect | null; handle?: Handle }
  | { kind: 'points'; index: number; point?: Point }
)
type Draft = { kind: 'rect'; box: Rect } | { kind: 'points'; index: number; point: Point }

const svg = useTemplateRef<SVGSVGElement>('overlay')
const size = computed(() => props.picture.original)
const rect = computed(() => props.field.kind === 'rect')
const supported = computed(() => rect.value || props.field.kind === 'points')
const box = computed(() => isRect(props.field.value) ? props.field.value : null)
const points = computed<Point[]>(() => {
  const value = props.field.value
  return Array.isArray(value) && value.every(isPoint) ? value : []
})
const fullBox = computed<Rect>(() => [0, 0, ...size.value])
const invalid = ref(false)
const draft = shallowRef<Draft>()
let drag: Drag | undefined

const visibleBox = computed(() => {
  if (draft.value?.kind === 'rect') return draft.value.box
  return box.value && fits(box.value, size.value) ? box.value : null
})
const visiblePoints = computed(() => {
  if (draft.value?.kind !== 'points') return points.value
  const values = [...points.value]
  values[draft.value.index] = draft.value.point
  return values
})

// Convert screen pixels into separate x/y radii, including any parent zoom.
const radius = shallowRef<Point>([1, 1])
function measure() {
  const matrix = svg.value?.getScreenCTM()
  if (!matrix) return
  const sx = Math.hypot(matrix.a, matrix.b)
  const sy = Math.hypot(matrix.c, matrix.d)
  if (sx > 0 && sy > 0) radius.value = [5 / sx, 5 / sy]
}
watch(svg, (element, _, onCleanup) => {
  if (!element) return
  const observer = new ResizeObserver(measure)
  observer.observe(element)
  measure()
  onCleanup(() => observer.disconnect())
}, { flush: 'post' })
watch(() => props.zoom, measure, { flush: 'post' })

function position(event: PointerEvent): Point | undefined {
  const matrix = svg.value?.getScreenCTM()
  if (!matrix) return
  const { x, y } = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse())
  if (Number.isFinite(x) && Number.isFinite(y)) return [x, y]
}

function start(event: PointerEvent) {
  const overlay = svg.value
  if (!overlay || event.button !== 0 || drag || props.field.disabled) return
  const start = position(event)
  if (!start) return
  const target = (event.target as SVGElement).dataset.handle
  if (rect.value) {
    const handle = target === 'move' ? target : handles.find(side => side === target)
    drag = { kind: 'rect', pointer: event.pointerId, start, box: visibleBox.value, handle }
  } else {
    const index = target === undefined ? points.value.length : Number(target)
    drag = { kind: 'points', pointer: event.pointerId, start, index, point: points.value[index] }
  }
  event.preventDefault()
  event.stopPropagation()
  overlay.focus({ preventScroll: true })
  overlay.setPointerCapture(event.pointerId)
  move(event)
}

function move(event: PointerEvent) {
  if (drag?.pointer !== event.pointerId) return
  event.stopPropagation()
  const positionNow = position(event)
  if (!positionNow) return
  const dx = positionNow[0] - drag.start[0]
  const dy = positionNow[1] - drag.start[1]
  if (drag.kind === 'rect') {
    const next = drag.handle && drag.box
      ? dragRect(drag.box, drag.handle, [dx, dy], size.value)
      : drawRect(edge(drag.start, size.value), edge(positionNow, size.value))
    draft.value = { kind: 'rect', box: next }
  } else {
    const point = drag.point
      ? pixel([drag.point[0] + 0.5 + dx, drag.point[1] + 0.5 + dy], size.value)
      : pixel(positionNow, size.value)
    draft.value = { kind: 'points', index: drag.index, point }
  }
}

function cancel() {
  const pointer = drag?.pointer
  drag = undefined
  draft.value = undefined
  const overlay = svg.value
  if (pointer !== undefined && overlay?.hasPointerCapture(pointer)) overlay.releasePointerCapture(pointer)
}

function cancelPointer(event: PointerEvent) {
  if (drag?.pointer === event.pointerId) cancel()
}

function escape(event: KeyboardEvent) {
  if (!drag) return
  event.preventDefault()
  event.stopPropagation()
  cancel()
}

function finish(event: PointerEvent) {
  if (drag?.pointer !== event.pointerId) return
  move(event)
  const next = draft.value
  cancel()
  if (next?.kind === 'rect' && fits(next.box, size.value)) commitBox(next.box)
  if (next?.kind === 'points') commitPoint(next.index, next.point)
}

watch([
  () => props.field.id, () => props.field.kind, () => props.field.value, () => props.field.disabled,
  () => props.picture.pixelBytes, () => props.picture.generation, () => size.value[0], () => size.value[1],
  () => props.fieldsOnly,
], () => {
  cancel()
  invalid.value = false
}, { flush: 'sync', deep: true })
onBeforeUnmount(cancel)

function commitBox(next: Rect) {
  if (next.some((value, index) => value !== box.value?.[index])) props.write(props.field.id, next)
}

function commitPoint(index: number, next: Point) {
  const previous = points.value[index]
  if (previous?.[0] === next[0] && previous[1] === next[1]) return
  const values = [...points.value]
  values[index] = next
  props.write(props.field.id, values)
}

function changeNumber(event: Event, column: number, row?: number) {
  const input = event.currentTarget as HTMLInputElement
  if (row === undefined) {
    const previous = box.value ?? fullBox.value
    const next: Rect = [...previous]
    next[column] = input.valueAsNumber
    invalid.value = !fits(next, size.value)
    if (invalid.value) input.value = String(previous[column])
    else if (next[column] !== previous[column]) commitBox(next)
  } else {
    const previous = points.value[row]
    const next: Point = [...previous]
    next[column] = input.valueAsNumber
    invalid.value = !fits(next, size.value)
    if (invalid.value) input.value = String(previous[column])
    else commitPoint(row, next)
  }
}

function numberKey(event: KeyboardEvent, value: number) {
  const input = event.currentTarget as HTMLInputElement
  if (event.key === 'Escape') {
    input.value = String(value)
    invalid.value = false
    input.blur()
  }
  if (event.key === 'Enter') input.blur()
}

function addPoint() {
  invalid.value = false
  const [width, height] = size.value
  commitPoint(points.value.length, pixel([width / 2, height / 2], size.value))
}

function removePoint(row: number) {
  invalid.value = false
  props.write(props.field.id, points.value.filter((_, index) => index !== row))
}

function clear() {
  invalid.value = false
  props.write(props.field.id, rect.value ? null : [])
}

const labels = computed(() => props.zh ? ['X', 'Y', '宽度', '高度'] : ['X', 'Y', 'Width', 'Height'])
const { t } = useI18n()
const formatPointLabel = (pointIndex: number) => t('nodePreviewPoint', { number: pointIndex + 1 })
const boxValues = computed(() => box.value ?? fullBox.value)
const boxRadius = computed<Point>(() => {
  const [, , width, height] = visibleBox.value ?? fullBox.value
  return [Math.min(radius.value[0], width / 5), Math.min(radius.value[1], height / 5)]
})
</script>

<template>
  <ParameterGroup v-if="supported && fieldsOnly" :title="field.label" expanded>
  <fieldset class="geometry-fields" :aria-label="field.label" :disabled="field.disabled"
    @pointerdown.stop @keydown.stop>

    <div v-if="rect" class="geometry-row">
      <label v-for="(name, index) in labels" :key="name">
        {{ name }}
        <input type="number" :min="index < 2 ? 0 : 1" step="1" :value="boxValues[index]"
          :aria-label="`${field.label} ${name}`"
          @change="changeNumber($event, index)" @keydown="numberKey($event, boxValues[index])">
      </label>
    </div>
    <template v-else>
      <div v-for="(point, row) in points" :key="row" class="geometry-row" role="group"
        :aria-label="formatPointLabel(row)">
        <span>{{ formatPointLabel(row) }}</span>
        <label v-for="(name, index) in labels.slice(0, 2)" :key="name">
          {{ name }}
          <input type="number" min="0" step="1" :value="point[index]"
            :aria-label="`${field.label} ${formatPointLabel(row)} ${name}`"
            @change="changeNumber($event, index, row)" @keydown="numberKey($event, point[index])">
        </label>
        <Button size="sm" variant="secondary" type="button" :aria-label="t('nodePreviewRemovePoint', { number: row + 1 })"
          @click="removePoint(row)">{{ zh ? '删除' : 'Remove' }}</Button>
      </div>
    </template>
    <div class="geometry-row">
      <Button size="sm" variant="secondary" v-if="!rect" type="button" @click="addPoint">{{ zh ? '添加点' : 'Add point' }}</Button>
      <Button size="sm" variant="secondary" type="button" :disabled="rect ? field.value == null : !points.length" @click="clear">
        {{ rect ? (zh ? '重置' : 'Reset') : (zh ? '清空' : 'Clear') }}
      </Button>
    </div>
    <small v-if="invalid" role="status">
      {{ zh ? '请输入图像范围内的整数坐标和有效尺寸。' : 'Enter integer coordinates and valid dimensions within the image.' }}
    </small>
  </fieldset>
  </ParameterGroup>
  <svg v-else-if="supported" ref="overlay" class="geometry-overlay" :class="{ inactive: field.disabled }"
    :tabindex="field.disabled ? undefined : 0" :aria-label="field.label"
    :viewBox="`0 0 ${size[0]} ${size[1]}`" preserveAspectRatio="none"
    @pointerdown="start" @pointermove="move" @pointerup="finish"
    @pointercancel="cancelPointer" @lostpointercapture="cancelPointer" @keydown.esc="escape">
    <template v-if="rect">
      <g v-if="visibleBox">
        <rect data-handle="move" class="geometry-box" :x="visibleBox[0]" :y="visibleBox[1]"
          :width="visibleBox[2]" :height="visibleBox[3]" />
        <ellipse v-for="side in handles" :key="side" :data-handle="side"
          :cx="handleCenter(visibleBox, side)[0]" :cy="handleCenter(visibleBox, side)[1]"
          :rx="boxRadius[0]" :ry="boxRadius[1]" :style="{ cursor: `${side}-resize` }" />
      </g>
    </template>
    <template v-else>
      <g v-for="([x, y], index) in visiblePoints" :key="index"
        :transform="`translate(${x + 0.5} ${y + 0.5})`">
        <ellipse class="point-marker" :data-handle="index" :rx="radius[0]" :ry="radius[1]" />
        <text :x="radius[0] * 1.5" :y="-radius[1]" :font-size="radius[1] * 2.4">{{ index + 1 }}</text>
      </g>
    </template>
  </svg>
</template>

<style scoped>
.geometry-fields { display: grid; gap: 0.375rem; min-width: 0; }
.geometry-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.375rem; }
.geometry-row label { display: flex; align-items: center; gap: 0.25rem; }
.geometry-row input { width: 5em; background: var(--secondary); padding: .25rem; border-radius: .25rem; }
.geometry-overlay { display: block; width: 100%; height: 100%; touch-action: none; cursor: crosshair; }
.geometry-overlay.inactive { pointer-events: none; }
.geometry-overlay :is(rect, ellipse, text) { stroke: #111; vector-effect: non-scaling-stroke; }
.geometry-overlay :is(ellipse, text) { fill: #fff; }
.geometry-overlay text { stroke-width: 2px; paint-order: stroke; pointer-events: none; }
.geometry-overlay .geometry-box { fill: rgb(255 255 255 / 12%); stroke: #fff; cursor: move; }
.point-marker { cursor: move; }
</style>
