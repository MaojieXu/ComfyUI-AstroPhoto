<script setup lang="ts">
import { ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/ui'

defineProps<{ label: string; text: string }>()
const { t } = useI18n()
const helpOpen = ref(false)
const trigger = useTemplateRef('trigger')

function preventDragTooltip(event: PointerEvent) {
  if (event.buttons) event.stopImmediatePropagation()
}

// Hover leaves focus on the previous input. Dismiss before the import wizard handles Escape.
watch(helpOpen, (open, _, onCleanup) => {
  if (!open || !trigger.value) return
  const scope = trigger.value.closest<HTMLElement>('.astrophoto-ui, [role="menu"], [role="dialog"]') ?? trigger.value.closest<HTMLElement>('section') ?? trigger.value
  function dismiss(event: KeyboardEvent) {
    if (event.key !== 'Escape') return
    event.preventDefault()
    event.stopPropagation()
    helpOpen.value = false
  }
  scope.addEventListener('keydown', dismiss, true)
  onCleanup(() => scope.removeEventListener('keydown', dismiss, true))
})
</script>

<template>
  <Tooltip v-model:open="helpOpen" open-on-click>
    <TooltipTrigger as-child>
      <button ref="trigger" type="button" class="help" :aria-label="t('fieldHelp', { label })"
        @pointermove.capture="preventDragTooltip">
        <i class="icon-[lucide--info] size-3.5" aria-hidden="true" />
      </button>
    </TooltipTrigger>
    <TooltipContent class="astrophoto-field-tip">{{ text }}</TooltipContent>
  </Tooltip>
</template>

<style scoped>
.help {
  display: inline-grid;
  vertical-align: middle;
  place-items: center;
  flex: none;
  width: 1rem;
  height: 1rem;
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--muted-foreground);
  cursor: help;
}
.help i { font-size: .875rem; }
.help:hover, .help:focus-visible { color: var(--foreground); }
/* The official portal sits outside the inspector's stacking context. */
:global(.astrophoto-field-tip) {
  z-index: var(--z-index-overlay, 1700);
  max-width: min(24rem, 100vw - 1rem);
  overflow-wrap: anywhere;
  white-space: pre-line;
  pointer-events: none;
}
</style>
