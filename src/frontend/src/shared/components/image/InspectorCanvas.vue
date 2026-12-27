<script setup lang="ts">
import { onBeforeUnmount, useTemplateRef, watch } from 'vue'
import type { Picture, Rect } from '@/contracts/nodeEditor'
import type { PixelFrame } from '@/contracts/pixelFrame'
import { paintPixelFrame } from './pixelPaint'
import { type InspectorTiles, hasOverlap, selectVisibleTiles } from './viewport'

const props = defineProps<{
  frame: Picture
  scale: number
  area?: Rect
  focus?: [number, number]
  tiles: InspectorTiles
  retry: number
  alt: string
}>()
const emit = defineEmits<{ error: []; canvasUpdated: []; tileStatusChanged: [owner: symbol, hasMissingTiles: boolean] }>()
const canvas = useTemplateRef('canvas')
const owner = Symbol('inspector-pane')
const scratch = document.createElement('canvas')

watch([canvas, () => props.frame, () => props.scale, () => props.area?.join(','), () => props.focus?.join(','), () => props.retry], () => {
  const target = canvas.value
  const { frame, scale, tiles, focus } = props
  if (!target) return
  const area: Rect = props.area ?? [0, 0, ...frame.original]
  const [left, top, width, height] = area
  if (!width || !height) {
    tiles.remove(owner)
    target.width = 0
    emit('tileStatusChanged', owner, false)
    return
  }
  const density = window.devicePixelRatio || 1
  const desired = selectVisibleTiles(frame, scale, area, density, focus)
  emit('tileStatusChanged', owner, false)
  try {
    if (!frame.loadView || !scale) {
      tiles.remove(owner)
      target.style.cssText = 'inset:0;width:100%;height:100%'
      paintPixelFrame(target, frame)
      emit('canvasUpdated')
      return
    }

    // The DOM plane retains original coordinates. Only rasterize the visible part.
    const sampling = Math.min(1, scale * density)
    const columns = Math.ceil(width * sampling)
    const rows = Math.ceil(height * sampling)
    if (target.width !== columns) target.width = columns
    if (target.height !== rows) target.height = rows
    Object.assign(target.style, {
      left: left * scale + 'px', top: top * scale + 'px', width: width * scale + 'px', height: height * scale + 'px',
    })
    const paintContext = target.getContext('2d', { alpha: false })
    if (!paintContext) throw new Error('CANVAS_CONTEXT_UNAVAILABLE')
    const projectColumn = (x: number) => Math.round((x - left) * columns / width)
    const projectRow = (y: number) => Math.round((y - top) * rows / height)
    const projectBounds = ([x, y, w, h]: Rect): Rect => [
      projectColumn(x), projectRow(y), projectColumn(x + w) - projectColumn(x), projectRow(y + h) - projectRow(y),
    ]
    const paint = (pixels: PixelFrame, rect: Rect) => {
      paintPixelFrame(scratch, pixels)
      paintContext.drawImage(scratch, ...rect)
    }
    paint(frame, projectBounds([0, 0, ...frame.original]))
    const sharperRegions: Rect[] = []
    const requestedLevel = desired[0]?.level
    tiles.update(owner, frame, area, desired, tile => {
      const rect = projectBounds(tile.placement)
      if (!rect[2] || !rect[3]) return
      paintContext.save()
      try {
        if (tile.level === requestedLevel) {
          for (const region of sharperRegions) {
            if (!hasOverlap(rect, region)) continue
            paintContext.beginPath()
            paintContext.rect(0, 0, columns, rows)
            paintContext.rect(...region)
            paintContext.clip('evenodd')
          }
        } else if (requestedLevel !== undefined && tile.level < requestedLevel) {
          sharperRegions.push(rect)
        }
        paint(tile.pixels, rect)
      } catch {
        emit('error')
      } finally {
        paintContext.restore()
      }
    }, () => emit('tileStatusChanged', owner, true))
    emit('canvasUpdated')
  } catch {
    emit('error')
  }
}, { flush: 'post' })

onBeforeUnmount(() => {
  props.tiles.remove(owner)
  emit('tileStatusChanged', owner, false)
  if (canvas.value) canvas.value.width = 0
  scratch.width = 0
})
</script>

<template>
  <div class="surface">
    <canvas ref="canvas" role="img" :aria-label="alt" draggable="false" />
  </div>
</template>

<style scoped>
.surface { position: absolute; inset: 0; pointer-events: none; }
canvas { position: absolute; max-width: none; }
</style>
