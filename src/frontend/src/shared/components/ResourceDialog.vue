<script setup lang="ts">
import { DialogContent, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from '@/shared/ui'

defineProps<{ title: string; open: boolean }>()
const emit = defineEmits<{ close: [] }>()
</script>

<template>
  <DialogRoot :open @update:open="value => { if (!value) emit('close') }">
    <DialogPortal>
      <DialogOverlay class="resource-backdrop" />
      <DialogContent class="astrophoto-ui resource-dialog" :aria-describedby="undefined" @interact-outside.prevent>
        <DialogTitle class="title">{{ title }}</DialogTitle>
        <slot />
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
  width: min(33rem, calc(100vw - 2rem));
  max-height: 85dvh;
  padding: 1rem;
  overflow: auto;
  background: var(--background, #202124);
  color: var(--foreground, #eee);
  border: 1px solid var(--border, #444);
  border-radius: .75rem;
}
.title { margin-block: 0 .75rem; font-weight: 600; }
</style>
