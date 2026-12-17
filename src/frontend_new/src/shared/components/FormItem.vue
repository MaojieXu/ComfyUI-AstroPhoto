<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  id: string
  label: string
  size?: 'compact' | 'number' | 'standard' | 'slider'
  required?: boolean
  hint?: string
  error?: string
}>()

const description = computed(() => props.error || props.hint ? props.id + '-description' : undefined)
</script>

<template>
  <div class="item" :class="size">
    <label :for="id">{{ label }}<span v-if="required" aria-hidden="true"> *</span></label>
    <div class="control">
      <slot :control="{
        id,
        'aria-required': required || undefined,
        'aria-invalid': error ? true : undefined,
        'aria-describedby': description,
      }" />
    </div>
    <p v-if="description" :id="description" :role="error ? 'alert' : undefined">
      {{ error || hint }}
    </p>
  </div>
</template>

<style scoped>
.item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 11rem;
  align-items: center;
  min-height: 2rem;
  gap: 0.5rem;
}
.compact {
  grid-template-columns: minmax(0, 1fr) auto;
}
.slider {
  grid-template-columns: minmax(0, 1fr) 13.5rem;
}
@container (width < 20rem) {
  .item.slider {
    grid-template-columns: minmax(0, 1fr);
  }
}
.number {
  grid-template-columns: minmax(0, 1fr) 8rem;
}
label, p {
  color: var(--muted-foreground);
}
.control {
  display: flex;
  justify-content: flex-end;
  min-width: 0;
}
.item:not(.compact) .control > :deep(*) {
  box-sizing: border-box;
  min-width: 0;
  width: 100%;
}
p {
  grid-column: 1 / -1;
  margin: 0;
  font-size: var(--text-xs, 0.75rem);
  line-height: 1rem;
}
[role="alert"], label span {
  color: var(--destructive);
}
@container (width < 18rem) {
  .item:not(.compact) {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
