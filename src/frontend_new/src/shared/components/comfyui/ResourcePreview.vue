<!-- Adapted 2026-12-19 from Comfy-Org/ComfyUI_frontend c62d747, src/composables/node/useNodePreviewAndDrag.ts (GPL-3.0).
     Anchor to the current panel, without the node store or canvas drag handling. -->
<script setup lang="ts">
import { useTemplateRef, watch } from 'vue'

const props = defineProps<{ anchor: HTMLElement; panel?: HTMLElement }>()
const emit = defineEmits<{ close: [] }>()
const card = useTemplateRef('card')
const margin = 16
const preferredWidth = 200
const minimumWidth = 160

watch([card, () => props.anchor, () => props.panel], ([element, anchor, panel], _, cleanup) => {
  if (!element) return
  const boundary = panel ?? anchor
  function close() { emit('close') }
  function escape(event: KeyboardEvent) { if (event.key === 'Escape') close() }
  function place() {
    if (!element || !anchor.isConnected || !anchor.getClientRects().length) return close()
    const row = anchor.getBoundingClientRect()
    const bounds = boundary.getBoundingClientRect()
    const rightSpace = window.innerWidth - bounds.right - 2 * margin
    const leftSpace = bounds.left - 2 * margin
    const onRight = rightSpace >= leftSpace
    const width = Math.min(preferredWidth, Math.floor(Math.max(rightSpace, leftSpace)))
    if (width < minimumWidth) {
      element.style.visibility = 'hidden'
      return
    }
    // Wrapping and the 16:9 cover both change the measured height.
    element.style.width = width + 'px'
    const height = element.getBoundingClientRect().height
    const x = onRight ? bounds.right + margin : bounds.left - margin - width
    const y = row.top + row.height / 2 - height * 0.3
    element.style.left = x + 'px'
    element.style.top = Math.max(margin, Math.min(y, window.innerHeight - height - margin)) + 'px'
    element.style.visibility = 'visible'
  }
  element.style.visibility = 'hidden'
  const frame = requestAnimationFrame(place)
  const observer = new ResizeObserver(place)
  observer.observe(element)
  observer.observe(boundary)
  observer.observe(anchor)
  window.addEventListener('resize', place)
  window.addEventListener('scroll', close, true)
  window.addEventListener('keydown', escape, true)
  cleanup(() => {
    cancelAnimationFrame(frame)
    observer.disconnect()
    window.removeEventListener('resize', place)
    window.removeEventListener('scroll', close, true)
    window.removeEventListener('keydown', escape, true)
  })
}, { flush: 'post' })
</script>

<template>
  <Teleport to="body">
    <aside ref="card" role="tooltip" class="ap-resource-preview"><slot /></aside>
  </Teleport>
</template>

<style scoped>
.ap-resource-preview {
  position: fixed;
  left: 0;
  top: 0;
  visibility: hidden;
  z-index: 1000;
  pointer-events: none;
  box-sizing: border-box;
  max-height: calc(100vh - 32px);
  overflow: hidden;
  overflow-wrap: anywhere;
  background: var(--popover, var(--background));
  color: var(--foreground);
  border: 1px solid var(--border);
  border-radius: .5rem;
  box-shadow: 0 4px 16px #0003;
}
</style>
