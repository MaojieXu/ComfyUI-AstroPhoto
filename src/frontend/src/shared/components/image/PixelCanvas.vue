<script setup lang="ts">
import { nextTick, onBeforeUnmount, useTemplateRef, watchPostEffect } from 'vue'
import type { PixelFrame } from '@/contracts/pixelFrame'

import { paintPixelFrame } from './pixelPaint'

const props = defineProps<{ frame: PixelFrame; alt?: string }>()
const emit = defineEmits<{ error: []; canvasUpdated: [] }>()
const canvas = useTemplateRef('canvas')

watchPostEffect(() => {
  const target = canvas.value
  const frame = props.frame
  if (!target) return
  try {
    paintPixelFrame(target, frame)
  } catch {
    emit('error')
    return
  }
  // Keep the parent's status reads out of the pixel upload effect.
  void nextTick(() => {
    if (target === canvas.value && frame === props.frame) emit('canvasUpdated')
  })
})
onBeforeUnmount(() => {
  if (canvas.value) canvas.value.width = 0
})
</script>

<template>
  <canvas ref="canvas" role="img" :aria-label="alt" draggable="false" />
</template>
