<script setup lang="ts">
import { Button, DialogContent, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from '@/shared/ui'

defineProps<{ compact?: boolean; shouldFocusCancel?: boolean; title: string; open: boolean; closeLabel?: string; isCloseDisabled?: boolean }>()
const emit = defineEmits<{ close: [] }>()
function focusDialogCancel(event: Event) {
  if (!(event.target instanceof HTMLElement)) return
  const cancelButton = event.target.querySelector<HTMLButtonElement>('[data-dialog-cancel]')
  if (!cancelButton || cancelButton.disabled) return
  event.preventDefault()
  cancelButton.focus({ preventScroll: true })
}
</script>

<template>
  <DialogRoot :open @update:open="isDialogOpen => { if (!isDialogOpen && !isCloseDisabled) emit('close') }">
    <DialogPortal>
      <DialogOverlay class="resource-backdrop" />
      <DialogContent class="astrophoto-ui astrophoto-scroll-surface resource-dialog" :class="{ compact }" @open-auto-focus="shouldFocusCancel && focusDialogCancel($event)" :aria-describedby="undefined" @interact-outside.prevent>
        <header class="dialog-heading">
          <DialogTitle class="ap-heading">{{ title }}</DialogTitle>
          <Button v-if="closeLabel" type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--x]"
            :aria-label="closeLabel" :disabled="isCloseDisabled" @click="emit('close')" />
        </header>
        <slot />
        <footer v-if="$slots.actions" class="dialog-actions"><slot name="actions" /></footer>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<style scoped>
.resource-backdrop, .resource-dialog { position: fixed; z-index: var(--z-index-modal, 900); }
.resource-backdrop { inset: 0; background: rgb(0 0 0 / .45); }
.resource-dialog {
  inset: 50% auto auto 50%;
  transform: translate(-50%, -50%);
  box-sizing: border-box;
  height: auto;
  width: min(33rem, calc(100vw - 2rem));
  max-height: 85dvh;
  padding: 1rem;
  font-size: var(--text-sm, .875rem);
  line-height: 1.25rem;
  overflow: auto;
  background: var(--background, #202124);
  color: var(--foreground, #eee);
  border: 1px solid var(--border, #444);
  border-radius: .75rem;
}
.dialog-heading, .dialog-actions { display: flex; align-items: center; gap: .5rem; }
.dialog-heading { justify-content: space-between; margin-bottom: .75rem; }
.resource-dialog.compact { width: min(26rem, calc(100vw - 2rem)); padding: 1.25rem; }
.dialog-heading .ap-heading { font-size: 1rem; line-height: 1.5rem; margin: 0; font-weight: 600; }
.dialog-actions { justify-content: flex-end; flex-wrap: wrap; margin-top: 1rem; }
</style>
