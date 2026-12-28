<script setup lang="ts">
import { computed } from 'vue'
import FieldHelp from './FieldHelp.vue'

const props = defineProps<{
  id: string
  label: string
  size?: 'wide' | 'compact' | 'number' | 'standard' | 'slider' | 'text' | 'date' | 'notes'
  dense?: boolean
  required?: boolean
  tooltip?: string
  hint?: string
  error?: string
}>()

defineEmits<{ reset: [] }>()
const description = computed(() => props.error || props.hint ? props.id + '-description' : undefined)
</script>

<template>
  <div class="item" :class="[size, { dense }]">
    <span class="caption">
      <label :for="id" @dblclick="$emit('reset')">{{ label }}<span v-if="required" aria-hidden="true"> *</span></label>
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
.wide, .notes { grid-column: 1 / -1; max-width: none; grid-template-columns: minmax(0, 1fr); }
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
.item.dense {
  max-width: none;
  grid-template-columns: minmax(0, 38%) minmax(0, 1fr);
  min-height: 32px;
  font-size: .8125rem;
}
.dense .control > :deep(*) { min-width: 0; max-width: 100%; }
.dense .control :deep(input) { min-width: 0; font-size: inherit; height: 30px; }
.dense .control :deep([data-slot="number-field"] button) { width: 26px; height: 28px; }
.dense .control :deep([role="combobox"]), .dense .control :deep([data-slot="number-field"]) {
  height: 30px;
  min-height: 0;
  padding-block: 0;
  font-size: inherit;
}
@container (width < 260px) {
  .item.dense:not(.compact) { grid-template-columns: minmax(0, 1fr); gap: 2px; }
}
</style>
