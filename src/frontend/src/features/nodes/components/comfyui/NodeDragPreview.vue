<!-- Adapted from Comfy-Org/ComfyUI_frontend c62d747 NodeDragPreview.vue and LGraphNodePreview.vue (GPL-3.0). -->
<script setup lang="ts">
import { onBeforeUnmount, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { nodePreview } from '@/host/nodePreview'
import zhDefinitions from '../../../../../../../locales/zh/nodeDefs.json'

const props = defineProps<{ id: string; title: string; x: number; y: number }>()
const { locale } = useI18n()
const definitions: Record<string, { inputs?: Record<string, { name?: string }> }> = zhDefinitions
const labels = locale.value === 'zh' ? definitions[props.id]?.inputs : undefined
const { inputs, outputs, widgets } = nodePreview(props.id)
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
      <div class="preview-card lg-node relative flex flex-col rounded-2xl border border-solid border-node-border bg-node text-xs text-node-foreground">
        <div class="lg-node-header flex items-center gap-2 bg-node-header">
          <i class="icon-[lucide--chevron-down] size-4" />
          <span class="truncate">{{ title }}</span>
        </div>
        <div v-if="inputs.length || outputs.length" class="ports">
          <div>
            <div v-for="input in inputs" :key="input" class="port">
              <i />{{ labels?.[input]?.name ?? input }}
            </div>
          </div>
          <div>
            <div v-for="(output, i) in outputs" :key="i" class="port output">
              {{ output }}<i />
            </div>
          </div>
        </div>
        <div v-for="widget in widgets" :key="widget.name" class="field">
          <span>{{ labels?.[widget.name]?.name ?? widget.name }}</span>
          <span class="truncate">{{ widget.value }}</span>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.astrophoto-node-drag-preview {
  position: fixed; top: 0; left: 0; pointer-events: none; will-change: transform;
  z-index: var(--z-index-overlay, 1000);
}
.preview-card {
  transform-origin: top left; transform: scale(.5); opacity: .8;
  box-sizing: border-box; width: 350px; padding-bottom: 12px;
  background: var(--node, #26272a); color: var(--node-foreground, #b0b0b0);
  border: 1px solid var(--node-border, #414245); border-radius: 16px;
  font-size: 12px; line-height: 16px;
}
.lg-node-header {
  display: flex; align-items: center; gap: 8px; height: 32px; padding: 0 12px;
  border-radius: 15px 15px 0 0; background: var(--node-header, #202124);
}
.ports, .field { display: flex; justify-content: space-between; gap: 8px; }
.port { display: flex; align-items: center; gap: 6px; height: 24px; margin-left: -5px; }
.output { justify-content: flex-end; margin: 0 -5px 0 0; }
.port i { width: 10px; height: 10px; border-radius: 50%; background: var(--muted-foreground, #aaa); }
.field {
  margin: 4px 12px 0; padding: 6px 10px; border-radius: 6px;
  background: var(--input, #353639); white-space: nowrap;
}
.field span:last-child { color: var(--foreground, white); overflow: hidden; text-overflow: ellipsis; }
</style>
