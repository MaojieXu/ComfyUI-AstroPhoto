<script setup lang="ts">
import { Button } from '@/shared/ui'

defineProps<{ cancelLabel: string; cancelDisabled?: boolean; wizard?: boolean }>()
defineEmits<{ cancel: [] }>()
</script>

<template>
  <footer class="ap-form-actions" :class="{ wizard }">
    <Button type="button" size="md" :variant="wizard ? 'muted-textonly' : 'secondary'"
      :disabled="cancelDisabled" @click="$emit('cancel')">{{ cancelLabel }}</Button>
    <slot />
  </footer>
</template>

<style scoped>
.ap-form-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: .5rem;
  position: sticky;
  bottom: 0;
  z-index: 1;
  padding-block: .75rem;
  border-top: 1px solid var(--border);
  background: var(--background);
}
.wizard { position: static; flex: none; }
.wizard > button:first-child { margin-inline-end: auto; }
.ap-form-actions :deep(button) { max-width: 100%; white-space: normal; overflow-wrap: anywhere; height: auto; min-height: 2rem; }
</style>
