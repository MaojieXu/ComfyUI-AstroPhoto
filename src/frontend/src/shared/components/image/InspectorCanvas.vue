<script setup lang="ts">
import { shallowRef, watch } from 'vue'
import type { Picture, Rect, Size } from '@/contracts/nodeEditor'
import type { PixelFrame } from '@/contracts/pixelFrame'
import PixelCanvas from './PixelCanvas.vue'
import { tileWindow, TileWindows } from './viewport'

const props = defineProps<{ frame: Picture; scale: number; area?: Rect; alt: string }>()
const emit = defineEmits<{ error: [] }>()
const pixels = shallowRef<PixelFrame>(props.frame)

const crop = shallowRef<Rect>()
let tiles = new TileWindows()
const windowFor = () => props.area && props.scale ? tileWindow(props.frame, props.scale, props.area, window.devicePixelRatio) : undefined
watch([() => props.frame, () => props.scale, () => windowFor()?.rect.join(',')], async ([frame, scale], old, cleanup) => {
  const target = windowFor()
  if (old[0] !== frame) tiles = new TileWindows()
  if (old[0] !== frame || !target) {
    crop.value = undefined
    pixels.value = frame
  }
  if (!frame.loadView || !scale) return
  const ratio = Math.min(1, scale * window.devicePixelRatio)
  const size: Size = [Math.ceil(frame.original[0] * ratio), Math.ceil(frame.original[1] * ratio)]
  if (!target && (scale >= 1 || (size[0] <= frame.width && size[1] <= frame.height))) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  try {
    const view = target
      ? await tiles.get(frame.loadView, controller.signal, target.level, target.rect)
      : await frame.loadView(size, controller.signal)
    if (!controller.signal.aborted) {
      pixels.value = view
      crop.value = target?.placement
    }
  } catch {
    if (!controller.signal.aborted) emit('error')
  }
}, { immediate: true })
</script>

<template>
  <div class="surface">
    <PixelCanvas :frame="pixels" :alt :style="crop && {
      left: crop[0] * scale + 'px', top: crop[1] * scale + 'px',
      width: crop[2] * scale + 'px', height: crop[3] * scale + 'px',
    }" @error="emit('error')" />
  </div>
</template>

<style scoped>
.surface { position: absolute; inset: 0; pointer-events: none; }
canvas { position: absolute; inset: 0; width: 100%; height: 100%; max-width: none; }
</style>
