<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, useId, watch, type CSSProperties } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Picture, Rect, ViewProps } from '@/contracts/nodeEditor'
import { Button, ToggleGroup, ToggleGroupItem } from '@/shared/ui'
import InspectorCanvas from './InspectorCanvas.vue'
import PreviewStatus from './PreviewStatus.vue'
import { InspectorTiles } from './viewport'
import {
  anchoredPan, clampPan, fitZoom, panBounds, sharedPanBounds, stepZoom, zoomLabel, zoomScale,
  type ZoomDirection, type ZoomLevel, type ZoomPoint,
} from './zoom'

defineOptions({ inheritAttrs: false })
const props = defineProps<ViewProps & { fallbackStatus?: string }>()
const { t } = useI18n()
defineSlots<{
  parameters(): unknown
  previewToolbar(): unknown
  editor(props: { zoom: number; focusRegion(box: Rect): void }): unknown
}>()

type Mode = 'side' | 'wipe' | 'single'
type Side = 'before' | 'after'
const modes: Mode[] = ['side', 'wipe', 'single']
const labels = {
  comparison: ['对比方式', 'Comparison mode'],
  side: ['并排', 'Side by side'], wipe: ['滑动对比', 'Wipe'], single: ['单图', 'Single'],
  before: ['处理前', 'Before'], after: ['处理后', 'After'], close: ['关闭', 'Close'],
  fit: ['适应窗口', 'Fit'],
  zoomIn: ['放大', 'Zoom in'], zoomOut: ['缩小', 'Zoom out'],
  resize: ['调整窗口大小', 'Resize window'], split: ['调整预览与参数区大小', 'Resize preview and parameters'],
  empty: ['暂无预览图像', 'No preview image'], loading: ['正在加载预览…', 'Loading preview…'],
  unaligned: ['图像未对齐，可并排比较。', 'Images are unaligned. Side-by-side comparison is available.'],
  parameters: ['参数', 'Parameters'],
}
const getLabel = (key: keyof typeof labels) => labels[key][props.zh ? 0 : 1]
function selectComparisonMode(selection: unknown) {
  const comparisonMode = modes.find(candidate => candidate === selection)
  if (comparisonMode && (comparisonMode !== 'wipe' || aligned.value)) mode.value = comparisonMode
}
const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value))
const FOCUS_FILL = 0.9
const titleId = useId()
const stageId = useId()
const dialog = ref<HTMLDialogElement>()
const layout = ref<HTMLElement>()
const stage = ref<HTMLElement>()
const narrow = ref(false)
const stageSize = ref({ width: 0, height: 0 })
const windowSize = ref<{ width: number; height: number }>()
const initialWidth = window.innerWidth * .94 - 16
const share = ref(clamp(100 * (1 - (320 + 10) / initialWidth), 50, 80))
const narrowShare = ref(58)
const split = computed({
  get: () => narrow.value ? narrowShare.value : share.value,
  set: value => {
    if (narrow.value) narrowShare.value = value
    else share.value = value
  },
})
const mode = ref<Mode>('side')
const single = ref<Side>('after')
const divider = ref(50)
const fitMode = ref(true)
const zoom = ref<ZoomLevel>(1)
const pan = ref<ZoomPoint>({ x: 0, y: 0 })
const space = ref(false)
const selected = computed(() => props.state.sources[props.state.selected])
const input = computed(() => selected.value?.direction === 'input')
const after = computed(() => props.state.image)
const before = computed(() => input.value ? undefined : props.state.before)
const failed = ref(false)
const canvasAttempt = ref(0)
const inspectorTiles = new InspectorTiles()
const missingPanes = reactive(new Set<symbol>())
const tileRetry = ref(0)
const zoomFocus = ref<ZoomPoint>()

function setMissing(owner: symbol, missing: boolean) {
  if (missing) missingPanes.add(owner)
  else missingPanes.delete(owner)
}

function confirmVisiblePreview(side: Side) {
  if (failed.value || !after.value || (side === 'before' && activeMode.value !== 'single')) return
  props.actions.confirmPreviewPaint?.(after.value)
}

function clearTiles() {
  inspectorTiles.clear()
  missingPanes.clear()
}

onBeforeUnmount(clearTiles)
watch(() => props.state.inspector, open => { if (!open) clearTiles() })
const paired = computed(() => !!(before.value && after.value))
const aligned = computed(() => {
  const first = before.value
  const second = after.value
  return !!(first && second && (second.placement ||
    (!first.independent && !second.independent &&
      first.original[0] === second.original[0] && first.original[1] === second.original[1])))
})
const activeMode = computed<Mode>(() => !paired.value ? 'single' : mode.value === 'wipe' && !aligned.value ? 'side' : mode.value)
const panes = computed(() => {
  const sides: Side[] = activeMode.value !== 'single' ? ['before', 'after'] : [paired.value ? single.value : 'after']
  return sides.map(side => ({
    side,
    image: side === 'before' ? before.value : after.value,
    background: side === 'after' && activeMode.value !== 'single' && after.value?.placement
      ? before.value
      : undefined,
  }))
})

function paneSize() {
  return {
    width: stageSize.value.width / (activeMode.value === 'side' ? 2 : 1),
    height: stageSize.value.height,
  }
}

function basisFor(image?: Picture) {
  const basis = (activeMode.value !== 'single' && aligned.value ? before.value : image) ?? image
  if (!basis?.loadView) return basis
  return { original: basis.original, width: basis.original[0], height: basis.original[1] }
}

const fitLevel = computed<ZoomLevel>(() => {
  const pane = paneSize()
  if (!pane.width || !pane.height) return zoom.value
  let raw = Infinity
  for (const entry of panes.value) {
    const basis = basisFor(entry.image)
    if (!basis) continue
    raw = Math.min(raw, pane.width / basis.width, pane.height / basis.height)
  }
  return Number.isFinite(raw) ? fitZoom(raw) : zoom.value
})

const effectiveZoom = computed<ZoomLevel>(() => fitMode.value ? fitLevel.value : zoom.value)
const effectiveScale = computed(() => zoomScale(effectiveZoom.value))
const zoomText = computed(() => zoomLabel(effectiveZoom.value))
const canZoomIn = computed(() => !!after.value && stepZoom(effectiveZoom.value, 1) !== effectiveZoom.value)
const canZoomOut = computed(() => !!after.value && stepZoom(effectiveZoom.value, -1) !== effectiveZoom.value)
const isOriginalSize = computed(() => !fitMode.value && effectiveZoom.value === 1)
const ratioTitle = computed(() => props.zh
  ? `当前比例 ${zoomText.value}，点击切换至 1:1`
  : `Current ratio ${zoomText.value}, click to switch to 1:1`)

function imageBounds(image: Picture) {
  const { basis, factor } = planeLayout(image)
  return panBounds({ width: basis.width * factor, height: basis.height * factor }, paneSize())
}

const bounds = computed(() => sharedPanBounds(
  panes.value.flatMap(({ image }) => image ? [imageBounds(image)] : []),
))

function fit() {
  zoomFocus.value = undefined
  resetWheel()
  fitMode.value = true
  pan.value = { x: 0, y: 0 }
}

function retry() {
  failed.value = false
  canvasAttempt.value += 1
}

function applyZoom(level: ZoomLevel, offset: ZoomPoint = { x: 0, y: 0 }, origin = pan.value) {
  zoomFocus.value = offset
  resetWheel()
  const previous = effectiveScale.value
  const next = zoomScale(level)
  zoom.value = level
  fitMode.value = false
  pan.value = clampPan(anchoredPan(origin, previous, next, offset), bounds.value)
}

function step(direction: ZoomDirection) {
  const next = stepZoom(effectiveZoom.value, direction)
  if (next !== effectiveZoom.value) applyZoom(next)
}

let wheelDelta = 0
let wheelTimer: ReturnType<typeof setTimeout> | undefined
function resetWheel() {
  wheelDelta = 0
  if (wheelTimer) clearTimeout(wheelTimer)
  wheelTimer = undefined
}
onBeforeUnmount(resetWheel)

function wheel(event: WheelEvent) {
  if (!after.value || !event.deltaY) return
  const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 400 : 1
  const delta = event.deltaY * unit
  if (wheelDelta && Math.sign(wheelDelta) !== Math.sign(delta)) wheelDelta = 0
  wheelDelta += delta
  if (wheelTimer) clearTimeout(wheelTimer)
  wheelTimer = setTimeout(resetWheel, 160)
  if (Math.abs(wheelDelta) < 40) return
  const direction = wheelDelta < 0 ? 1 : -1
  wheelDelta = 0
  const previous = effectiveZoom.value
  const next = stepZoom(previous, direction)
  if (next === previous) return
  const pane = event.target instanceof Element && event.target.closest<HTMLElement>('.pane')
  if (pane) {
    const rect = pane.getBoundingClientRect()
    const image = panes.value.find(entry => entry.side === pane.dataset.side)?.image
    applyZoom(next, {
      x: event.clientX - rect.left - rect.width / 2,
      y: event.clientY - rect.top - rect.height / 2,
    }, image ? clampPan(pan.value, imageBounds(image)) : pan.value)
  } else {
    applyZoom(next)
  }
}

function originalSize() {
  applyZoom(1)
}

function sideLabel(side: Side) {
  if (side === 'after') return selected.value?.label ?? getLabel(side)
  const source = props.state.sources[props.state.comparison]
  if (source) return source.label
  return props.state.mode === 'none' ? (props.zh ? '标准拉伸' : 'Normal stretch') : (props.zh ? '无拉伸' : 'Linear')
}

function imageAlt(side: Side) {
  return input.value ? selected.value?.label ?? getLabel(side) : sideLabel(side)
}

function planeLayout(image: Picture) {
  const basis = basisFor(image) ?? image
  const { width: availableWidth, height: availableHeight } = paneSize()
  return { basis, availableWidth, availableHeight, factor: effectiveScale.value }
}

function planeBox(image: Picture) {
  const { basis, availableWidth, availableHeight, factor } = planeLayout(image)
  const width = basis.width * factor
  const height = basis.height * factor
  const position = clampPan(pan.value, imageBounds(image))
  const left = Math.round((availableWidth - width) / 2 + position.x)
  const top = Math.round((availableHeight - height) / 2 + position.y)
  return { width, height, left, top, availableWidth, availableHeight, factor }
}

function planeStyle(image: Picture): CSSProperties {
  const { width, height, left, top } = planeBox(image)
  return { width: width + 'px', height: height + 'px', left: left + 'px', top: top + 'px' }
}

const grid = ref(false)
const sample = ref('')
let sampleController: AbortController | undefined
let timer: ReturnType<typeof setTimeout> | undefined
function clearSample() {
  clearTimeout(timer)
  sampleController?.abort()
  sample.value = ''
}
onBeforeUnmount(clearSample)
watch([effectiveScale, pan, after, before, activeMode, () => props.state.inspector], clearSample)
function inspect(event: PointerEvent, image: Picture) {
  clearSample()
  if (event.buttons || effectiveScale.value < 1 || !image.readPixel) return
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const [dx, dy] = image.placement && activeMode.value !== 'single' ? image.placement : [0, 0]
  const x = Math.floor((event.clientX - box.left) / effectiveScale.value) - dx
  const y = Math.floor((event.clientY - box.top) / effectiveScale.value) - dy
  if (x < 0 || y < 0 || x >= image.original[0] || y >= image.original[1]) return
  const read = image.readPixel
  const cached = inspectorTiles.readPixel(image, x, y)
  if (cached) {
    sample.value = '(' + x + ', ' + y + ')  ' + cached
    return
  }
  const controller = sampleController = new AbortController()
  timer = setTimeout(async () => {
    try {
      const values = await read(x, y, controller.signal)
      if (!controller.signal.aborted) sample.value = '(' + x + ', ' + y + ')  ' + values
    } catch {
      if (!controller.signal.aborted) sample.value = props.zh ? '像素读取失败' : 'Pixel unavailable'
    }
  }, 120)
}

function resolveTileFocus(image: Picture): [number, number] | undefined {
  if (!zoomFocus.value) return
  const { left, top, availableWidth, availableHeight, factor } = planeBox(image)
  const [dx, dy] = image.placement && activeMode.value !== 'single' ? image.placement : [0, 0]
  return [
    (availableWidth / 2 + zoomFocus.value.x - left) / factor - dx,
    (availableHeight / 2 + zoomFocus.value.y - top) / factor - dy,
  ]
}

function visibleArea(image: Picture): Rect | undefined {
  if (!image.loadView || !stageSize.value.width || !stageSize.value.height) return
  const { left, top, availableWidth, availableHeight, factor } = planeBox(image)
  const [w, h] = image.original
  const [dx, dy] = image.placement && activeMode.value !== 'single' ? image.placement : [0, 0]
  if (factor < 1 && w * factor <= availableWidth && h * factor <= availableHeight) return
  const x = Math.max(0, Math.floor(-left / factor) - dx)
  const y = Math.max(0, Math.floor(-top / factor) - dy)
  const right = Math.min(w, Math.ceil((availableWidth - left) / factor) - dx)
  const bottom = Math.min(h, Math.ceil((availableHeight - top) / factor) - dy)
  if (right > x && bottom > y) return [x, y, right - x, bottom - y]
  return [0, 0, 0, 0]
}

function focusRegion(box: Rect) {
  const image = after.value
  if (!image || !stageSize.value.width || !stageSize.value.height) return
  const { basis, availableWidth, availableHeight } = planeLayout(image)
  const [originalWidth, originalHeight] = basis.original
  const [, , boxWidth, boxHeight] = box
  if (originalWidth < 1 || originalHeight < 1 || boxWidth < 1 || boxHeight < 1) return
  const target = Math.min(
    availableWidth * FOCUS_FILL * originalWidth / (boxWidth * basis.width),
    availableHeight * FOCUS_FILL * originalHeight / (boxHeight * basis.height),
  )
  const level = fitZoom(target)
  const factor = zoomScale(level)
  zoom.value = level
  fitMode.value = false
  pan.value = clampPan({
    x: basis.width * factor * (0.5 - (box[0] + boxWidth / 2) / originalWidth),
    y: basis.height * factor * (0.5 - (box[1] + boxHeight / 2) / originalHeight),
  }, bounds.value)
}

const placement = computed<CSSProperties | undefined>(() => {
  const rectangle = after.value?.placement
  if (!rectangle || !before.value || activeMode.value === 'single') return
  const [x, y, width, height] = rectangle
  const [originalWidth, originalHeight] = before.value.original
  return {
    left: x / originalWidth * 100 + '%', top: y / originalHeight * 100 + '%',
    width: width / originalWidth * 100 + '%', height: height / originalHeight * 100 + '%',
  }
})

type Drag = {
  id: number
  target: HTMLElement
  move: (event: PointerEvent) => void
}
let drag: Drag | undefined

function stopDrag(event?: PointerEvent) {
  if (!drag || (event && event.pointerId !== drag.id)) return
  const { id, target } = drag
  drag = undefined
  if (target.hasPointerCapture(id)) target.releasePointerCapture(id)
}

function startDrag(event: PointerEvent, move: Drag['move']) {
  if (drag || !event.isPrimary || (event.button !== 0 && event.button !== 1)) return
  const target = event.currentTarget as HTMLElement
  event.preventDefault()
  target.setPointerCapture(event.pointerId)
  drag = { id: event.pointerId, target, move }
}

function moveDrag(event: PointerEvent) {
  if (drag?.id === event.pointerId) drag.move(event)
}

function startPan(event: PointerEvent) {
  if (event.target instanceof Element &&
    event.target.closest('.wipe-handle, button, input, select, textarea')) return
  const inEditor = event.target instanceof Element && event.target.closest('.editor')
  const editorPan = event.button === 1 || (event.button === 0 && (space.value || event.ctrlKey))
  if (inEditor && !editorPan) return
  let { clientX, clientY } = event
  zoomFocus.value = undefined
  startDrag(event, next => {
    if (!after.value) return
    pan.value = clampPan(
      { x: pan.value.x + next.clientX - clientX, y: pan.value.y + next.clientY - clientY },
      bounds.value,
    )
    clientX = next.clientX
    clientY = next.clientY
  })
  if (drag?.target === event.currentTarget) event.stopPropagation()
}

function startWipe(event: PointerEvent) {
  const bounds = stage.value?.getBoundingClientRect()
  if (!bounds?.width) return
  const handle = event.currentTarget as HTMLElement
  handle.focus()
  startDrag(event, next => {
    divider.value = clamp((next.clientX - bounds.left) / bounds.width * 100, 0, 100)
  })
}

function resizeSplit(event: PointerEvent) {
  const bounds = layout.value?.getBoundingClientRect()
  if (!bounds) return
  const handle = event.currentTarget as HTMLElement
  handle.focus()
  const isVertical = narrow.value
  const value = split.value
  startDrag(event, next => {
    const delta = isVertical ? next.clientY - event.clientY : next.clientX - event.clientX
    split.value = clamp(value + delta / (isVertical ? bounds.height : bounds.width) * 100, 25, 80)
  })
}

function sliderKey(event: KeyboardEvent, value: number, step: number, min: number, max: number, vertical = false) {
  if (event.key === 'Home') value = min
  else if (event.key === 'End') value = max
  else if (event.key === (vertical ? 'ArrowUp' : 'ArrowLeft')) value -= step
  else if (event.key === (vertical ? 'ArrowDown' : 'ArrowRight')) value += step
  else return
  event.preventDefault()
  return clamp(value, min, max)
}

function resizeWindow(event: PointerEvent) {
  const bounds = dialog.value?.getBoundingClientRect()
  if (!bounds) return
  startDrag(event, next => {
    windowSize.value = {
      width: bounds.width + next.clientX - event.clientX,
      height: bounds.height + next.clientY - event.clientY,
    }
  })
}

function close() {
  props.actions.inspect(false)
}

function keydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    event.preventDefault()
    if (drag) stopDrag()
    else close()
  }
  if (event.code === 'Space' && event.target instanceof Element &&
    !event.target.closest('button, input, select, textarea, [contenteditable], [role="slider"]')) {
    event.preventDefault()
    space.value = true
  }
}

watch(stage, (element, _, cleanup) => {
  if (!element) return
  const observer = new ResizeObserver(([entry]) => {
    setStageSize(entry.contentRect.width, entry.contentRect.height)
  })
  observer.observe(element)
  cleanup(() => observer.disconnect())
}, { flush: 'post' })

function setStageSize(width: number, height: number) {
  if (width === stageSize.value.width && height === stageSize.value.height) return
  stageSize.value = { width, height }
}

watch(dialog, (element, _, cleanup) => {
  if (!element) return
  const previous = document.activeElement
  const media = window.matchMedia('(max-width: 600px)')
  const updateNarrow = () => { narrow.value = media.matches }
  const releasePanKey = (event: KeyboardEvent) => { if (event.code === 'Space') space.value = false }
  const blur = () => { space.value = false; stopDrag() }
  updateNarrow()
  media.addEventListener('change', updateNarrow)
  window.addEventListener('keyup', releasePanKey)
  window.addEventListener('blur', blur)
  element.show()
  if (stage.value) {
    setStageSize(stage.value.clientWidth, stage.value.clientHeight)
  }
  cleanup(() => {
    blur()
    media.removeEventListener('change', updateNarrow)
    window.removeEventListener('keyup', releasePanKey)
    window.removeEventListener('blur', blur)
    element.close()
    if (previous instanceof HTMLElement && previous.isConnected && !element.contains(previous)) previous.focus()
  })
}, { flush: 'post' })

watch(() => props.state.selected, () => {
  fit()
  single.value = 'after'
})
watch([after, before], () => {
  failed.value = false
})
watch(
  [effectiveZoom, stageSize, panes],
  () => {
    if (!after.value || fitMode.value) return
    const next = clampPan(pan.value, bounds.value)
    if (next.x !== pan.value.x || next.y !== pan.value.y) pan.value = next
  },
  { immediate: true },
)
</script>

<template>
  <Teleport to="body">
    <dialog
      v-if="state.inspector" ref="dialog" class="astrophoto-ui image-inspector"
      :aria-labelledby="titleId"
      :style="windowSize && !narrow ? { width: windowSize.width + 'px', height: windowSize.height + 'px' } : undefined"
      @cancel.prevent="close" @keydown.stop="keydown" @keyup.stop="event => { if (event.code === 'Space') space = false }"
      @pointerdown.stop @pointermove.stop="moveDrag" @pointerup="stopDrag"
      @pointercancel="stopDrag" @lostpointercapture="stopDrag" @wheel.stop
    >
      <header class="inspector-header">
        <strong :id="titleId">{{ title }}</strong>
        <PreviewStatus v-if="!failed" :activity="state.previewActivity" :has-previous-image="!!state.image"
          :fallback-text="fallbackStatus || state.status" @retry="actions.refresh()" />
        <Button type="button" variant="secondary" size="icon-sm" autofocus :aria-label="getLabel('close')" @click="close">
          <i class="icon-[lucide--x]" aria-hidden="true" />
        </Button>
      </header>
      <div ref="layout" class="layout" :class="{ narrow }" :style="{ '--preview-share': split + '%' }">
        <section class="view">
          <div class="toolbar">
            <template v-if="paired">
              <ToggleGroup type="single" :allow-empty="false" :aria-label="getLabel('comparison')" :model-value="activeMode" @update:model-value="selectComparisonMode">
                <ToggleGroupItem v-for="modeId in modes" :key="modeId" :value="modeId" :disabled="modeId === 'wipe' && !aligned">
                  {{ getLabel(modeId) }}
                </ToggleGroupItem>
              </ToggleGroup>
              <Button v-if="activeMode === 'single'" type="button" size="sm" variant="secondary"
                @click="single = single === 'before' ? 'after' : 'before'"
              >{{ getLabel(single === 'before' ? 'after' : 'before') }}</Button>
            </template>
            <slot name="previewToolbar" />
          </div>
          <div
            :id="stageId" ref="stage" class="stage" :class="{ side: activeMode === 'side' }"
            @pointerdown.capture="startPan" @dragstart.prevent
            @wheel.prevent="wheel"
            @dblclick="!(input && $slots.editor) && fit()"
          >
            <div v-for="{ side, image, background } in panes" :key="side" class="pane" :data-side="side"
              :class="{ 'wipe-layer': activeMode === 'wipe' && side === 'after' }"
              :style="activeMode === 'wipe' && side === 'after' ? { clipPath: 'inset(0 0 0 ' + divider + '%)' } : undefined"
            >
              <template v-if="image">
                <div class="plane" :class="{ magnified: effectiveScale > 1 }" :style="planeStyle(image)"
                  @pointermove="inspect($event, image)" @pointerleave="clearSample"
                >
                  <div v-if="grid && effectiveScale >= 8" class="pixel-grid" :style="{ backgroundSize: effectiveScale + 'px ' + effectiveScale + 'px' }" />
                  <InspectorCanvas v-if="background" :key="'before-' + canvasAttempt" :frame="background" alt=""
                    :tiles="inspectorTiles" :focus="resolveTileFocus(background)" :retry="tileRetry" @tile-status-changed="setMissing"
                    :area="visibleArea(background)"
                    :scale="stageSize.width ? effectiveScale : 0"
                    @error="failed = true"
                  />
                  <InspectorCanvas
                    :tiles="inspectorTiles" :focus="resolveTileFocus(image)" :retry="tileRetry" @tile-status-changed="setMissing"
                    :area="visibleArea(image)"
                    :scale="stageSize.width ? effectiveScale : 0"
                    :key="'after-' + canvasAttempt" :frame="image" :alt="imageAlt(side)"
                    :style="side === 'after' ? placement : undefined"
                    @canvas-updated="confirmVisiblePreview(side)"
                    @error="failed = true"
                  />
                  <div v-if="side === 'after' && input && $slots.editor && !failed" class="editor">
                    <slot name="editor" :zoom="effectiveScale" :focus-region="focusRegion" />
                  </div>
                </div>
                <span v-if="paired" class="image-label" :class="{ end: activeMode === 'wipe' && side === 'after' }">{{ sideLabel(side) }}</span>
              </template>
              <span v-else class="empty">{{ state.busy ? getLabel('loading') : getLabel('empty') }}</span>
            </div>
            <div v-if="failed" class="canvas-error" role="alert">
              <span>{{ zh ? '预览图像显示失败。' : 'Preview image could not be displayed.' }}</span>
              <Button type="button" size="sm" variant="secondary" @click="retry">{{ zh ? '重试' : 'Retry' }}</Button>
            </div>
            <div v-if="activeMode === 'wipe' && !failed" class="wipe-handle" :style="{ left: divider + '%' }"
              role="slider" tabindex="0" :aria-label="getLabel('wipe')" :aria-valuenow="Math.round(divider)"
              :aria-valuemin="0" :aria-valuemax="100" :aria-controls="stageId"
              @dblclick.stop="divider = 50" @pointerdown="startWipe" @keydown="divider = sliderKey($event, divider, 2, 0, 100) ?? divider"
            />
          </div>
          <div class="view-footer">
            <Button v-if="missingPanes.size" size="sm" variant="secondary" @click="tileRetry++">
              {{ t('nodePreviewRetryTiles') }}
            </Button>
            <small v-if="paired && !aligned">{{ getLabel('unaligned') }}</small>
            <div v-if="sample" class="sample">{{ sample }}</div>
            <Button v-if="effectiveScale >= 8" size="sm" type="button" :variant="grid ? 'primary' : 'secondary'"
              :aria-pressed="grid" @click="grid = !grid"
            >{{ zh ? '像素网格' : 'Pixel grid' }}</Button>
            <div class="zoom">
              <Button type="button" size="sm" variant="secondary" :aria-label="getLabel('zoomOut')"
                :title="getLabel('zoomOut')" :disabled="!canZoomOut" @click="step(-1)"
              >−</Button>
              <Button type="button" size="sm" :variant="isOriginalSize ? 'primary' : 'secondary'"
                :aria-label="ratioTitle" :title="ratioTitle" :aria-pressed="isOriginalSize" :disabled="!after"
                @click="originalSize"
              >{{ zoomText }}</Button>
              <Button type="button" size="sm" variant="secondary" :aria-label="getLabel('zoomIn')"
                :title="getLabel('zoomIn')" :disabled="!canZoomIn" @click="step(1)"
              >+</Button>
              <Button type="button" size="sm" :variant="fitMode ? 'primary' : 'secondary'"
                :aria-pressed="fitMode" :title="getLabel('fit')" @click="fit"
              >{{ getLabel('fit') }}</Button>
            </div>
          </div>
        </section>
        <div class="split" role="separator" tabindex="0" :aria-label="getLabel('split')"
          :aria-orientation="narrow ? 'horizontal' : 'vertical'" :aria-controls="stageId"
          :aria-valuemin="25" :aria-valuemax="80" :aria-valuenow="Math.round(split)"
          @pointerdown="resizeSplit" @keydown="split = sliderKey($event, split, 3, 25, 80, narrow) ?? split"
        />
        <section class="parameters" :aria-label="getLabel('parameters')">
          <slot name="parameters" />
        </section>
      </div>
      <button v-if="!narrow" type="button" class="window-resize" tabindex="-1" :aria-label="getLabel('resize')"
        @pointerdown="resizeWindow" @dblclick="windowSize = undefined"
      />
    </dialog>
  </Teleport>
</template>

<style scoped>
.image-inspector {
  position: fixed;
  inset: 3dvh auto auto 3vw;
  z-index: 1500;
  box-sizing: border-box;
  width: 94vw;
  height: 94dvh;
  min-width: min(480px, 94vw);
  min-height: min(360px, 94dvh);
  max-width: 94vw;
  max-height: 94dvh;
  margin: 0;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--border, #555);
  border-radius: 12px;
  color: var(--foreground, #eee);
  background: var(--background, #202020);
  box-shadow: 0 12px 48px #0008;
}
.image-inspector[open] { display: flex; flex-direction: column; }
.inspector-header, .toolbar, .view-footer, .zoom {
  display: flex;
  align-items: center;
  gap: 6px;
}
.inspector-header {
  position: relative;
  flex: none;
  min-height: 44px;
  box-sizing: border-box;
  gap: 1rem;
  padding: 5px 12px;
  border-bottom: 1px solid var(--border, #555);
}
.inspector-header strong {
  min-width: 0;
  max-width: 55%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.inspector-header > button { margin-inline-start: auto; flex: none; }
.layout {
  display: grid;
  grid-template-columns: minmax(0, var(--preview-share)) 10px minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  flex: 1;
  min-height: 0;
  padding: 8px;
}
.layout.narrow {
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: minmax(0, var(--preview-share)) 10px minmax(0, 1fr);
}
.view {
  position: relative;
  min-width: 0;
  min-height: 0;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  gap: 6px;
}
.toolbar { min-height: 36px; }
.toolbar, .view-footer { flex-wrap: wrap; }
.zoom { margin-inline-start: auto; }
.stage {
  position: relative;
  display: grid;
  grid-template: minmax(0, 1fr) / minmax(0, 1fr);
  overflow: hidden;
  border-radius: 6px;
  background: #101010;
  color: #eee;
  touch-action: none;
  user-select: none;
}
.stage.side { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.pane { position: relative; overflow: hidden; cursor: grab; }
.pane:active { cursor: grabbing; }
.side .pane + .pane { box-shadow: inset 1px 0 var(--border, #555); }
.wipe-layer { position: absolute; inset: 0; background: #101010; }
.plane { position: absolute; }
.editor { position: absolute; inset: 0; }
.pixel-grid {
  position: absolute; inset: 0; pointer-events: none; z-index: 1;
  background-image: linear-gradient(#ffffff55 1px, transparent 1px), linear-gradient(90deg, #ffffff55 1px, transparent 1px);
}
.sample {
  position: absolute; left: 8px; bottom: 44px; z-index: 2; pointer-events: none;
  background: #101010e6; color: white; padding: 4px 8px; font: 12px monospace;
}
.plane.magnified :deep(canvas) { image-rendering: pixelated; }
.image-label {
  position: absolute;
  top: 8px;
  left: 8px;
  padding: 2px 6px;
  border-radius: 4px;
  background: #000b;
  pointer-events: none;
}
.image-label.end { left: auto; right: 8px; }
.empty { display: grid; height: 100%; place-items: center; }
.canvas-error {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: .5rem;
  padding: 1rem;
  text-align: center;
  background: #101010;
}
.canvas-error span { overflow-wrap: anywhere; }
.wipe-handle {
  position: absolute;
  inset-block: 0;
  width: 18px;
  transform: translateX(-50%);
  cursor: ew-resize;
}
.wipe-handle::before {
  display: block;
  width: 2px;
  height: 100%;
  margin: auto;
  background: #fff;
  content: '';
}
.split { cursor: col-resize; touch-action: none; }
.split::before {
  display: block;
  width: 2px;
  height: 100%;
  margin: auto;
  background: var(--border, #555);
  content: '';
}
.narrow .split { display: flex; cursor: row-resize; }
.narrow .split::before { width: 100%; height: 2px; }
.split:focus-visible, .wipe-handle:focus-visible { outline: 2px solid var(--ring, #8bc1ff); outline-offset: -2px; }
.parameters {
  min-width: 0;
  overflow: auto;
  padding: 4px 8px;
  scrollbar-gutter: stable;
  overscroll-behavior: contain;
}
.window-resize {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 16px;
  height: 16px;
  padding: 0;
  border: 0;
  background: linear-gradient(135deg, transparent 50%, var(--border, #555) 50%);
  cursor: nwse-resize;
  touch-action: none;
}
</style>
