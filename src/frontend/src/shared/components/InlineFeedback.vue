<script setup lang="ts">
import FeedbackDetails from './FeedbackDetails.vue'
import { Message } from '@/shared/ui'

defineProps<{
  message: string
  severity?: 'error' | 'warning'
  reference?: string
}>()
</script>

<template>
  <component
    :is="severity ? Message : 'div'"
    class="feedback"
    v-bind="severity ? { severity } : { role: 'status' }"
  >
    <div class="body">
      <span>{{ message }}</span>
      <FeedbackDetails v-if="reference" :text="reference" />
      <slot />
    </div>
  </component>
</template>

<style scoped>
.feedback {
  box-sizing: border-box;
  min-width: 0;
  overflow-wrap: anywhere;
}

.feedback[role="status"] {
  color: var(--muted-foreground);
}

.body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  gap: 0.5rem;
}

small {
  font-size: 0.75rem;
  line-height: 1rem;
  color: var(--muted-foreground);
  user-select: text;
}
</style>
