<script setup lang="ts">
import type { ViewProps } from '@/contracts/nodeEditor'
import { TooltipProvider } from '@/shared/ui'
import ImageInspector from '@/shared/components/image/ImageInspector.vue'
import PreviewToolbar from './PreviewToolbar.vue'
import ParameterPanel from './ParameterPanel.vue'

defineProps<{
  view: ViewProps
  canReset: boolean
  resetLabel?: string
  status: string
}>()
</script>

<template>
  <ImageInspector v-bind="view" :fallback-status="status">
    <template #previewToolbar>
      <PreviewToolbar :zh="view.zh" :state="view.state" :actions="view.actions" :disabled="view.disabled || view.subgraph" inspector />
    </template>
    <template #parameters>
      <TooltipProvider>
        <ParameterPanel :view :can-reset :reset-label>
          <slot name="geometry" />
        </ParameterPanel>
      </TooltipProvider>
    </template>
    <template v-if="$slots.editor" #editor="editor">
      <slot name="editor" v-bind="editor" />
    </template>
  </ImageInspector>
</template>
