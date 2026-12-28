<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatStorageCapacity } from '@/shared/storageCapacity'

const props = defineProps<{
  capacityLabel: string
  usedBytes: number
  totalBytes: number
  reservedBytes?: number
  isCacheLimit?: boolean
}>()
const { t, locale } = useI18n()
const usageRatio = computed(() => Math.min(1, props.usedBytes / props.totalBytes))
const remainingBytes = computed(() => Math.max(0, props.totalBytes - props.usedBytes))
const isCapacityExhausted = computed(() => remainingBytes.value <= (props.reservedBytes ?? 0))
const usageLabel = computed(() => t('storagePercentUsed', {
  percent: usageRatio.value.toLocaleString(locale.value, { style: 'percent' }),
}))
const usedLabel = computed(() => t('storageUsed', { size: formatStorageCapacity(props.usedBytes) }))
const balanceLabel = computed(() => props.isCacheLimit
  ? t('storageLimitSize', { size: formatStorageCapacity(props.totalBytes) })
  : t('storageRemainingSize', { size: formatStorageCapacity(remainingBytes.value) }))
</script>

<template>
  <div v-if="totalBytes > 0" class="capacity-summary">
    <div class="capacity-heading">
      <span>{{ capacityLabel }}</span>
      <span>{{ usageLabel }}</span>
    </div>
    <div class="capacity-track" role="meter" :aria-label="capacityLabel" :aria-valuemin="0" :aria-valuemax="totalBytes"
      :aria-valuenow="Math.min(usedBytes, totalBytes)" :aria-valuetext="[usedLabel, balanceLabel, usageLabel].join(' · ')"
      :class="{ exhausted: isCapacityExhausted }">
      <div class="capacity-fill" :style="{ scale: usageRatio + ' 1' }" />
    </div>
    <div class="capacity-labels"><span>{{ usedLabel }}</span><span>{{ balanceLabel }}</span></div>
  </div>
</template>

<style scoped>
.capacity-summary { display: grid; gap: .5rem; min-width: 0; font-variant-numeric: tabular-nums; }
.capacity-heading, .capacity-labels { display: flex; justify-content: space-between; gap: .25rem .5rem; flex-wrap: wrap; }
.capacity-labels, .capacity-heading > :last-child { color: var(--muted-foreground); font-size: var(--text-xs, .75rem); }
.capacity-track { height: 6px; background: var(--border); overflow: hidden; border-radius: 999px; }
.capacity-fill { height: 100%; transform-origin: left; background: var(--primary); }
.exhausted .capacity-fill { background: var(--warning, var(--destructive)); }
@media (forced-colors: active) {
  .capacity-track { outline: 1px solid CanvasText; }
  .capacity-fill { forced-color-adjust: none; background: Highlight; }
}
</style>
