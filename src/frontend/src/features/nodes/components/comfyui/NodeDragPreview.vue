<!-- Adapted from Comfy-Org/ComfyUI_frontend c62d747 NodeDragPreview.vue and LGraphNodePreview.vue (GPL-3.0). -->
<script setup lang="ts">
import { onBeforeUnmount, shallowRef } from 'vue'
import NodePreviewCard from './NodePreviewCard.vue'

const props = defineProps<{ id: string; title: string; x: number; y: number }>()
const position = shallowRef({ x: props.x, y: props.y })
let x = props.x
let y = props.y
let frame: number | undefined

function move(event: DragEvent) {
  if (!event.clientX && !event.clientY) return
  x = event.clientX
  y = event.clientY
  if (frame !== undefined) return
  frame = requestAnimationFrame(() => {
    frame = undefined
    if (position.value.x !== x || position.value.y !== y) position.value = { x, y }
  })
}

document.addEventListener('dragover', move, true)
document.addEventListener('drag', move, true)
onBeforeUnmount(() => {
  document.removeEventListener('dragover', move, true)
  document.removeEventListener('drag', move, true)
  if (frame !== undefined) cancelAnimationFrame(frame)
})
</script>

<template>
  <Teleport to="body">
    <div
      class="astrophoto-node-drag-preview pointer-events-none fixed top-0 left-0 z-overlay will-change-transform"
      aria-hidden="true"
      :style="{ transform: `translate(${position.x + 12}px, ${position.y + 12}px)` }"
    >
      <NodePreviewCard :id :title />
    </div>
  </Teleport>
</template>

<style scoped>
.astrophoto-node-drag-preview {
  position: fixed; top: 0; left: 0; pointer-events: none; will-change: transform;
  z-index: var(--z-index-overlay, 1000);
}
</style>
