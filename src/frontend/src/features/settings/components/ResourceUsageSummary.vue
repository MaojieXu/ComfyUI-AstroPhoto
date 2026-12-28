<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { parseResourceStatus } from '@/api/resources'
import UsageMeter from '@/shared/components/UsageMeter.vue'

defineProps<{ resourceUsageSnapshot?: ReturnType<typeof parseResourceStatus> }>()
const { t, locale } = useI18n()
const GIBIBYTE_BYTES = 2 ** 30
function formatMemoryUsage(bytes: number) {
  const gibibytes = bytes / GIBIBYTE_BYTES
  return (gibibytes > 0 && gibibytes < .01 ? '<0.01' : gibibytes.toLocaleString(locale.value, { maximumFractionDigits: 2 })) + ' GiB'
}
</script>

<template>
  <div v-if="resourceUsageSnapshot" class="grid gap-2">
    <UsageMeter v-if="resourceUsageSnapshot.managedMemoryBytes !== null && resourceUsageSnapshot.activeMemoryLimitBytes"
      :label="t('resourcesMeasured')" :value="resourceUsageSnapshot.managedMemoryBytes" :limit="resourceUsageSnapshot.activeMemoryLimitBytes"
      :summary="formatMemoryUsage(resourceUsageSnapshot.managedMemoryBytes) + ' / ' + formatMemoryUsage(resourceUsageSnapshot.activeMemoryLimitBytes)" />
    <div v-else>{{ t('resourcesMeasured') }} · {{ resourceUsageSnapshot.managedMemoryBytes === null ? t('envUnavailable') : formatMemoryUsage(resourceUsageSnapshot.managedMemoryBytes) }}</div>
    <UsageMeter v-if="resourceUsageSnapshot.cpuPercent !== null && resourceUsageSnapshot.activeCpuLimitPercent"
      label="CPU" :value="resourceUsageSnapshot.cpuPercent" :limit="resourceUsageSnapshot.activeCpuLimitPercent"
      :summary="resourceUsageSnapshot.cpuPercent.toFixed(1) + '% / ' + resourceUsageSnapshot.activeCpuLimitPercent + '%'" />
    <small v-else>CPU · {{ resourceUsageSnapshot.cpuPercent === null ? t('envUnavailable') : resourceUsageSnapshot.cpuPercent.toFixed(1) + '%' }}</small>
    <small v-if="resourceUsageSnapshot.reservedGrowthBytes">{{ t('resourcesReserved') }} · {{ formatMemoryUsage(resourceUsageSnapshot.reservedGrowthBytes) }}</small>
  </div>
  <small v-else>{{ t('envUnavailable') }}</small>
</template>
