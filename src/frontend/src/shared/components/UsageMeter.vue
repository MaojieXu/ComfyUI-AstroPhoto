<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  label: string
  value: number
  limit: number
  summary: string
  accessibleSummary?: string
  isExhausted?: boolean
}>()
const usageRatio = computed(() => Math.max(0, Math.min(1, props.value / props.limit)))
</script>

<template>
  <div v-if="limit > 0" class="capacity-summary">
    <div class="capacity-heading"><span>{{ label }}</span><span>{{ summary }}</span></div>
    <div class="capacity-track" role="meter" :aria-label="label" :aria-valuemin="0" :aria-valuemax="limit"
      :aria-valuenow="Math.min(value, limit)" :aria-valuetext="accessibleSummary ?? summary"
      :class="{ exhausted: isExhausted || value >= limit }">
      <div class="capacity-fill" :style="{ scale: usageRatio + ' 1' }" />
    </div>
    <slot />
  </div>
</template>

<style scoped>
.capacity-summary { display: grid; gap: .5rem; min-width: 0; font-variant-numeric: tabular-nums; }
.capacity-heading { display: flex; justify-content: space-between; gap: .25rem .5rem; flex-wrap: wrap; }
.capacity-heading > :last-child { color: var(--muted-foreground); font-size: var(--text-xs, .75rem); }
.capacity-track { height: 6px; background: var(--border); overflow: hidden; border-radius: 999px; }
.capacity-fill { height: 100%; transform-origin: left; background: var(--primary); }
.exhausted .capacity-fill { background: var(--warning, var(--destructive)); }
@media (forced-colors: active) {
  .capacity-track { outline: 1px solid CanvasText; }
  .capacity-fill { forced-color-adjust: none; background: Highlight; }
}
</style>
