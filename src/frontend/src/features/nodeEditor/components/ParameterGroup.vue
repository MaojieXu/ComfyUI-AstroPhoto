<script setup lang="ts">
import { useId } from 'vue'
import { Button } from '@/shared/ui'

defineProps<{ title: string; resetLabel?: string }>()
defineEmits<{ reset: [] }>()
const open = defineModel<boolean>('expanded', { default: false })
const id = useId()
</script>

<template>
  <section class="parameter-group">
    <div class="group-heading">
      <Button size="sm" variant="secondary" :aria-expanded="!!open" :aria-controls="open ? id : undefined"
        @click="open = !open">
        <i class="icon-[lucide--chevron-right]" :class="{ open }" aria-hidden="true" />
        {{ title }}
      </Button>
      <Button v-if="resetLabel" size="icon-sm" variant="muted-textonly" :title="resetLabel" :aria-label="resetLabel"
        @click="$emit('reset')"><i class="icon-[lucide--rotate-ccw]" /></Button>
    </div>
    <div v-if="open" :id class="items"><slot /></div>
  </section>
</template>

<style scoped>
.group-heading { display: flex; align-items: center; min-height: 32px; }
.group-heading button:first-child { flex: 1; justify-content: start; gap: 6px; background: transparent; }
.open { transform: rotate(90deg); }
.items { display: grid; gap: 6px; min-width: 0; }
.parameter-group { min-width: 0; border-top: 1px solid var(--border); }
</style>
