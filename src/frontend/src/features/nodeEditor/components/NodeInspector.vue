<script setup lang="ts">
import { computed } from 'vue'
import type { ViewProps } from '@/contracts/nodeEditor'
import { resourceControls } from '@/contracts/nodeEditor'
import ImageInspector from '@/shared/components/image/ImageInspector.vue'
import { Button } from '@/shared/ui'
import PreviewToolbar from './PreviewToolbar.vue'
import ParameterControl from './ParameterControl.vue'

const props = defineProps<{
  view: ViewProps
  canReset: boolean
  resetLabel?: string
  status: string
}>()
const parameters = computed(() => props.view.fields.filter(field => field.kind !== 'rect' && field.kind !== 'points' && !resourceControls.includes(field.kind)))
</script>

<template>
  <ImageInspector v-bind="view">
    <template #toolbar>
      <PreviewToolbar :zh="view.zh" :state="view.state" :actions="view.actions" :disabled="view.disabled || view.subgraph" inspector />
    </template>
    <template #parameters>
      <div class="parameters">
        <small v-if="status" role="status">{{ status }}</small>
        <div v-if="resetLabel">
          <Button type="button" size="sm" variant="secondary" :disabled="!canReset"
            @click="view.actions.reset()">{{ resetLabel }}</Button>
        </div>
        <ParameterControl v-for="field in parameters" :key="field.id" :field :zh="view.zh" :disabled="view.disabled"
          :write="view.actions.write" />
        <slot name="geometry" />
      </div>
    </template>
    <template v-if="$slots.editor" #editor="{ zoom }">
      <slot name="editor" :zoom />
    </template>
  </ImageInspector>
</template>

<style scoped>
.parameters {
  display: grid;
  min-width: 0;
  gap: .375rem;
  container-type: inline-size;
}
small { overflow-wrap: anywhere; }
</style>
