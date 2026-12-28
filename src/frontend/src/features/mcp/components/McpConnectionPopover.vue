<script setup lang="ts">
import { ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { HostEvents } from '@/host/types'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { Button, PopoverContent, PopoverRoot, PopoverTrigger } from '@/shared/ui'
import McpConnectionPanel from './McpConnectionPanel.vue'

defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; events?: HostEvents; isInline?: boolean }>()
const { t } = useI18n()
const open = ref(false)
const triggerLabel = useTemplateRef('triggerLabel')
const availableWidth = ref<string>()
// The portal sits outside the sidebar. Measure from its left edge to the end-aligned trigger.
watch(open, (visible, _, cleanup) => {
  if (!visible) return
  const trigger = triggerLabel.value?.closest('button')
  const sidebar = trigger?.closest('.ap-sidebar')
  if (!trigger || !sidebar) return
  const update = () => {
    const width = trigger.getBoundingClientRect().right - sidebar.getBoundingClientRect().left - 8
    availableWidth.value = width > 0 ? `${width}px` : undefined
  }
  update()
  const observer = new ResizeObserver(update)
  observer.observe(sidebar)
  observer.observe(trigger)
  cleanup(() => observer.disconnect())
})
</script>

<template>
  <McpConnectionPanel v-if="isInline" :owner :events />
  <PopoverRoot v-else v-model:open="open" :modal="false">
    <PopoverTrigger as-child>
      <Button type="button" size="md" variant="secondary"><span ref="triggerLabel">{{ t('connect') }}</span></Button>
    </PopoverTrigger>
    <PopoverContent
      side="bottom" align="end" :collision-padding="8" class="astrophoto-mcp-popover astrophoto-scroll-surface"
      :style="{ maxWidth: availableWidth }" :aria-label="t('connect')"
    >
      <McpConnectionPanel v-if="open" :owner :events />
    </PopoverContent>
  </PopoverRoot>
</template>

<style>
/* The Design System portal renders outside the sidebar. */
.astrophoto-mcp-popover {
  box-sizing: border-box;
  width: min(320px, calc(100vw - 16px));
  max-height: var(--reka-popover-content-available-height, 85dvh);
  overflow: auto;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.5rem;
  padding: 0.75rem 12px;
  font-size: var(--text-sm, .875rem);
  line-height: 1.25rem;
  overflow-wrap: anywhere;
}
</style>
