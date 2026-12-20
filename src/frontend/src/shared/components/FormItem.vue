<script setup lang="ts">
import { computed } from 'vue'
import FieldHelp from './FieldHelp.vue'

const props = defineProps<{
  id: string
  label: string
  size?: 'compact' | 'number' | 'standard' | 'slider' | 'text' | 'date' | 'notes'
  required?: boolean
  tooltip?: string
  hint?: string
  error?: string
}>()

const description = computed(() => props.error || props.hint ? props.id + '-description' : undefined)
</script>

<template>
  <div class="item" :class="size">
    <span class="caption">
      <label :for="id">{{ label }}<span v-if="required" aria-hidden="true"> *</span></label>
      <FieldHelp v-if="tooltip" :label :text="tooltip" />
    </span>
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
  min-width: 0;
  max-width: 26rem;
  grid-template-columns: minmax(0, 1fr) clamp(10rem, 56%, 12.5rem);
  overflow-wrap: anywhere;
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
  grid-template-columns: minmax(0, 1fr) clamp(8rem, 46%, 10rem);
}
.text { grid-template-columns: minmax(0, 1fr) clamp(11rem, 60%, 15rem); }
.date, .notes { grid-column: 1 / -1; }
.date { max-width: 29rem; grid-template-columns: minmax(0, 1fr) 17.5rem; }
.notes { max-width: none; grid-template-columns: minmax(0, 1fr); }
@container (width < 24rem) {
  .item.date { grid-template-columns: minmax(0, 1fr); }
  .date .control { max-width: 17.5rem; }
}
.caption { display: flex; align-items: center; gap: .25rem; min-width: 0; }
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
  max-width: 100%;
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
