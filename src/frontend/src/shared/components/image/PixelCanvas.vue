<script setup lang="ts">
import { onBeforeUnmount, useTemplateRef, watchPostEffect } from 'vue'
import type { PixelFrame } from '@/contracts/pixelFrame'

const props = defineProps<{ frame: PixelFrame; alt?: string }>()
const emit = defineEmits<{ error: [] }>()
const canvas = useTemplateRef('canvas')
const littleEndian = new Uint8Array(new Uint32Array([1]).buffer)[0] === 1

function paintRgb(ctx: CanvasRenderingContext2D, strip: ImageData, rgb: Uint8Array, height: number) {
  const pixels = new Uint32Array(strip.data.buffer, strip.data.byteOffset, strip.data.length / 4)
  let src = 0
  for (let y = 0; y < height; y += strip.height) {
    const rows = Math.min(strip.height, height - y)
    const count = rows * strip.width
    for (let dst = 0; dst < count; dst++, src += 3) {
      pixels[dst] = 0xff000000 | rgb[src]! | (rgb[src + 1]! << 8) | (rgb[src + 2]! << 16)
    }
    ctx.putImageData(strip, 0, y, 0, 0, strip.width, rows)
  }
}

function draw(target: HTMLCanvasElement, { width, height, channels, data }: PixelFrame) {
  try {
    if (target.width !== width) target.width = width
    if (target.height !== height) target.height = height
    const high = data instanceof Uint16Array
    const precision = { colorType: high ? 'float16' : 'unorm8' }
    const ctx = target.getContext('2d', { alpha: false, ...precision })
    if (!ctx) throw new Error('CANVAS_CONTEXT_UNAVAILABLE')

    if (high && (ctx.getContextAttributes() as { colorType?: string }).colorType !== 'float16')
      throw new Error('FLOAT16_CANVAS_UNAVAILABLE')

    // Reuse one strip instead of allocating another full RGBA image for large FITS frames.
    const strip = ctx.createImageData(width, Math.min(height, 256), {
      pixelFormat: high ? 'rgba-float16' : 'rgba-unorm8',
    })
    const rgba = strip.data
    if (!high && channels === 3 && littleEndian) return paintRgb(ctx, strip, data, height)
    if (high && rgba.BYTES_PER_ELEMENT !== 2) throw new Error('FLOAT16_IMAGE_DATA_UNAVAILABLE')
    const scale = high ? 1 / 65535 : 1
    let src = 0
    for (let y = 0; y < height; y += strip.height) {
      const rows = Math.min(strip.height, height - y)
      const end = rows * width * 4
      for (let dst = 0; dst < end; dst += 4) {
        const red = data[src++]! * scale
        rgba[dst] = red
        rgba[dst + 1] = channels === 1 ? red : data[src++]! * scale
        rgba[dst + 2] = channels === 1 ? red : data[src++]! * scale
        rgba[dst + 3] = high ? 1 : 255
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
