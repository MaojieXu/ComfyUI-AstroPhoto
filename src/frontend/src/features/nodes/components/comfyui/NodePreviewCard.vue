<!-- Adapted from Comfy-Org/ComfyUI_frontend c62d747 NodePreviewCard.vue and LGraphNodePreview.vue (GPL-3.0). -->
<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { nodePreview } from '@/host/nodePreview'
import zhDefinitions from '../../../../../../../locales/zh/nodeDefs.json'

const props = defineProps<{ id: string; title: string; details?: boolean }>()
const { locale, t } = useI18n()
type Labels = Record<string, { name?: string }>
const definitions: Record<string, { description?: string; inputs?: Labels }> = zhDefinitions
const schema = nodePreview(props.id)
const labels = computed(() => locale.value === 'zh' ? definitions[props.id] : undefined)
// Match the host help card's schema names, including the keys used by MCP.
const { inputs, outputs, widgets } = schema
const ports = inputs.filter(i => i.port)
function fieldName(name: string) {
  return props.details ? name : labels.value?.inputs?.[name]?.name ?? name
}
const description = computed(() => labels.value?.description || schema.description)
const mini = useTemplateRef('mini')
let observer: ResizeObserver | undefined
onMounted(() => {
  const node = mini.value
  if (!node || !props.details) return
  // A transform halves the painted height but leaves the original layout box.
  const measure = () => { node.style.marginBottom = 12 - node.getBoundingClientRect().height + 'px' }
  measure()
  observer = new ResizeObserver(measure)
  observer.observe(node)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div ref="mini" :class="{ miniature: details }" class="preview-card lg-node relative flex flex-col rounded-2xl border border-solid border-node-border bg-node text-xs text-node-foreground">
    <div class="lg-node-header flex items-center gap-2">
      <i class="icon-[lucide--chevron-down] size-4" />
      <span class="truncate">{{ title }}</span>
    </div>
    <div v-if="ports.length || outputs.length" class="ports">
      <div>
        <div v-for="input in ports" :key="input.name" class="port">
          <i />{{ fieldName(input.name) }}
        </div>
      </div>
      <div>
        <div v-for="(output, i) in outputs" :key="i" class="port output">
          {{ output.name }}<i />
        </div>
      </div>
    </div>
    <div v-for="widget in widgets" :key="widget.name" class="field">
      <span>{{ fieldName(widget.name) }}</span>
      <span class="truncate">{{ widget.value }}</span>
    </div>
  </div>
  <div v-if="details" class="details" data-testid="node-preview-card">
    <h3>{{ title }}</h3>
    <p v-if="description">{{ description }}</p>
    <div v-if="inputs.length || outputs.length" class="divider" />
    <template v-for="(items, key) in { nodeInputs: inputs, nodeOutputs: outputs }" :key="key">
      <section v-if="items.length">
        <h4>{{ t(key) }}</h4>
        <div v-for="(item, i) in items" :key="i" class="spec">
          <span>{{ item.name }}</span><span>{{ item.type }}</span>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.preview-card.miniature {
  opacity: 1; margin: 12px; max-width: calc(200% - 44px);
}
.details {
  display: flex; flex-direction: column; gap: 8px; padding: 4px 12px 12px;
  font-size: 10px; line-height: 16px; font-weight: 400;
}
h3, h4, p { margin: 0; }
h3 { font-size: 12px; font-weight: 600; }
p, h4, .spec span:last-child { color: var(--muted-foreground, #aaa); }
p { line-height: 1.5; max-height: 30vh; overflow: hidden; }
.divider { border-top: 1px solid var(--border, #444); }
h4 { font-size: inherit; font-weight: 600; text-transform: uppercase; letter-spacing: .025em; }
.spec { display: flex; justify-content: space-between; gap: 8px; margin-top: 4px; }
.preview-card {
  transform-origin: top left; transform: scale(.5); opacity: .8;
  display: flex; flex-direction: column; box-sizing: border-box; width: 350px; padding-bottom: 12px;
  background: var(--node, #26272a); color: var(--node-foreground, #b0b0b0);
  border: 1px solid var(--node-border, #414245); border-radius: 16px;
  font-size: 12px; line-height: 16px;
}
.lg-node-header {
  display: flex; align-items: center; gap: 8px; height: 28px; padding: 0 8px;
  border-radius: 12px 12px 0 0;
}
.ports, .field { display: flex; justify-content: space-between; gap: 8px; }
.port { display: flex; align-items: center; gap: 8px; height: 20px; margin-left: -4px; }
.output { justify-content: flex-end; margin: 0 -4px 0 0; }
.port i { width: 8px; height: 8px; border-radius: 50%; background: var(--ink-100, #aaa); }
.field {
  margin: 4px 12px 0; padding: 8px 8px 8px 12px; border-radius: 6px;
  background: var(--input, #353639); white-space: nowrap;
}
.field span:last-child { color: var(--foreground, white); overflow: hidden; text-overflow: ellipsis; }
</style>
