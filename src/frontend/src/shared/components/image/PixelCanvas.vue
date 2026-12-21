<script setup lang="ts">
import { onBeforeUnmount, useTemplateRef, watchPostEffect } from 'vue'
import type { PixelFrame } from '@/contracts/pixelFrame'

const props = defineProps<{ frame: PixelFrame; alt?: string }>()
const emit = defineEmits<{ error: [] }>()
const canvas = useTemplateRef('canvas')

function draw(target: HTMLCanvasElement, { width, height, channels, data }: PixelFrame) {
  try {
    if (target.width !== width) target.width = width
    if (target.height !== height) target.height = height
    const ctx = target.getContext('2d', { alpha: false })
    if (!ctx) throw new Error('CANVAS_CONTEXT_UNAVAILABLE')

    // Reuse one strip instead of allocating another full RGBA image for large FITS frames.
    const strip = ctx.createImageData(width, Math.min(height, 256))
    const rgba = strip.data
    let src = 0
    for (let y = 0; y < height; y += strip.height) {
      const rows = Math.min(strip.height, height - y)
      const end = rows * width * 4
      for (let dst = 0; dst < end; dst += 4) {
        const red = data[src++]!
        rgba[dst] = red
        rgba[dst + 1] = channels === 1 ? red : data[src++]!
        rgba[dst + 2] = channels === 1 ? red : data[src++]!
        rgba[dst + 3] = 255
      }
      ctx.putImageData(strip, 0, y, 0, 0, width, rows)
    }
  } catch {
    emit('error')
  }
}

watchPostEffect(() => {
  const target = canvas.value
  if (target) draw(target, props.frame)
})
onBeforeUnmount(() => {
  if (canvas.value) canvas.value.width = 0
})
</script>

<template>
  <canvas ref="canvas" role="img" :aria-label="alt" draggable="false" />
</template>
