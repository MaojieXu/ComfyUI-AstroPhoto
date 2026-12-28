<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatStorageCapacity } from '@/shared/storageCapacity'
import UsageMeter from './UsageMeter.vue'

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
  <UsageMeter :label="capacityLabel" :value="usedBytes" :limit="totalBytes" :summary="usageLabel"
    :accessible-summary="[usedLabel, balanceLabel, usageLabel].join(' · ')" :is-exhausted="isCapacityExhausted">
    <div class="capacity-labels"><span>{{ usedLabel }}</span><span>{{ balanceLabel }}</span></div>
  </UsageMeter>
</template>

<style scoped>
.capacity-labels { display: flex; justify-content: space-between; gap: .25rem .5rem; flex-wrap: wrap; color: var(--muted-foreground); font-size: var(--text-xs, .75rem); }
</style>
