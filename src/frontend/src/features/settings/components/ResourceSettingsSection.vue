<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { parseResourceRelease, parseResourceStatus } from '@/api/resources'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { formatSize } from '@/shared/formatSize'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Input, Switch } from '@/shared/ui'
import { resourceKeys, type EnvironmentPreferenceInput } from '../environment'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; disabled: boolean; preferences: EnvironmentPreferenceInput; revision: number }>()
const emit = defineEmits<{ changeResource: [changes: Partial<EnvironmentPreferenceInput>] }>()
const { t } = useI18n()
const GIBIBYTE_BYTES = 2 ** 30
const resourceRegion = useTemplateRef('resourceRegion')
const resourceUsageSnapshot = shallowRef<ReturnType<typeof parseResourceStatus>>()
const releaseFeedback = ref('')
const isReclamationPending = ref(false)
const isSectionVisible = ref(false)
const resourceController = new AbortController()
const resourceRuntimeId = computed(() => props.owner.state.value.snapshot?.runtime_id)
let resourceTimer: ReturnType<typeof setInterval> | undefined
let visibilityObserver: IntersectionObserver | undefined
let usageGeneration = 0
let isUsagePending = false

async function readResourceUsage() {
  if (!isSectionVisible.value || document.hidden || isReclamationPending.value || isUsagePending) return
  const requestGeneration = ++usageGeneration
  isUsagePending = true
  try {
    const runtimeTarget = props.owner.runtimeTarget()
    const resourceUsage = await props.owner.client.json('/resources/status', {
      target: runtimeTarget, signal: resourceController.signal, cache: 'no-store', parse: parseResourceStatus,
    })
    if (requestGeneration === usageGeneration && runtimeTarget === props.owner.runtimeTarget()) resourceUsageSnapshot.value = resourceUsage
  } catch {
    if (requestGeneration === usageGeneration) resourceUsageSnapshot.value = undefined
  } finally {
    isUsagePending = false
  }
}

async function releaseIdleResources() {
  if (isReclamationPending.value) return
  const requestGeneration = ++usageGeneration
  isReclamationPending.value = true
  releaseFeedback.value = ''
  try {
    const runtimeTarget = props.owner.runtimeTarget()
    const releaseReceipt = await props.owner.client.json('/resources/release-idle', {
      method: 'POST', body: {}, target: runtimeTarget, signal: resourceController.signal, parse: parseResourceRelease,
    })
    if (requestGeneration !== usageGeneration || runtimeTarget !== props.owner.runtimeTarget()) return
    resourceUsageSnapshot.value = releaseReceipt.usage
    releaseFeedback.value = [
      t('resourcesReleased', { size: formatSize(releaseReceipt.evictedCacheBytes), count: releaseReceipt.closedSessionCount }),
      ...releaseReceipt.skippedReasons.map(skipReason => t('resourcesSkip_' + skipReason)),
    ].join(' ')
  } catch {
    if (requestGeneration === usageGeneration) releaseFeedback.value = t('resourcesReleaseUnknown')
  } finally {
    isReclamationPending.value = false
  }
}

function setResourceLimit(resourceKey: typeof resourceKeys[number], inputText: string) {
  const convertedLimit = resourceKey === 'cpu_limit_percent' ? Number(inputText) : Math.round(Number(inputText) * GIBIBYTE_BYTES)
  emit('changeResource', { [resourceKey]: convertedLimit })
}

watch([resourceRuntimeId, () => props.revision], () => {
  usageGeneration++
  resourceUsageSnapshot.value = undefined
  void readResourceUsage()
})
onMounted(() => {
  visibilityObserver = new IntersectionObserver(([intersectionEntry]) => {
    isSectionVisible.value = intersectionEntry.isIntersecting
    clearInterval(resourceTimer)
    if (isSectionVisible.value) {
      void readResourceUsage()
      resourceTimer = setInterval(readResourceUsage, 1500)
    }
  })
  visibilityObserver.observe(resourceRegion.value!)
})
onUnmounted(() => {
  usageGeneration++
  resourceController.abort()
  visibilityObserver?.disconnect()
  clearInterval(resourceTimer)
})
</script>

<template>
  <div ref="resourceRegion" class="resource-section">
    <SettingGroup :title="t('resourcesTitle')">
      <FormItem v-for="resourceKey in resourceKeys" :id="'resource-' + resourceKey" :key="resourceKey"
        v-slot="{ control: resourceControl }" :label="t('resources_' + resourceKey)" :tooltip="t('resourcesHelp_' + resourceKey)">
        <Input v-bind="resourceControl" type="number" :disabled required
          :min="resourceKey === 'minimum_system_free_bytes' ? 0 : resourceKey === 'cpu_limit_percent' ? 1 : 1 / GIBIBYTE_BYTES"
          :max="resourceKey === 'cpu_limit_percent' ? 100 : Number.MAX_SAFE_INTEGER / GIBIBYTE_BYTES"
          :step="resourceKey === 'cpu_limit_percent' ? 1 : 'any'"
          :model-value="String(preferences[resourceKey] / (resourceKey === 'cpu_limit_percent' ? 1 : GIBIBYTE_BYTES))"
          @update:model-value="setResourceLimit(resourceKey, String($event))" />
      </FormItem>
      <FormItem id="resource-auto" v-slot="{ control: automaticControl }" size="compact" :label="t('resourcesAuto')" :tooltip="t('resourcesAutoHelp')">
        <Switch v-bind="automaticControl" :disabled :model-value="preferences.automatic_reclamation"
          @update:model-value="emit('changeResource', { automatic_reclamation: $event })" />
      </FormItem>
      <div class="resource-feedback">
        <template v-if="resourceUsageSnapshot">
          <div>{{ t('resourcesMemory') }} · {{ resourceUsageSnapshot.managedMemoryBytes === null ? t('envUnavailable') :
            formatSize(resourceUsageSnapshot.managedMemoryBytes + resourceUsageSnapshot.reservedGrowthBytes) }}
            / {{ resourceUsageSnapshot.activeMemoryLimitBytes === null ? t('envUnavailable') : formatSize(resourceUsageSnapshot.activeMemoryLimitBytes) }}</div>
          <div>CPU · {{ resourceUsageSnapshot.cpuPercent === null ? t('envUnavailable') : resourceUsageSnapshot.cpuPercent.toFixed(1) + '%' }}
            / {{ resourceUsageSnapshot.activeCpuLimitPercent === null ? t('envUnavailable') : resourceUsageSnapshot.activeCpuLimitPercent + '%' }}</div>
          <div v-if="resourceUsageSnapshot.waitingTaskCount">{{ t('resourcesWaiting', { count: resourceUsageSnapshot.waitingTaskCount }) }}</div>
          <small v-if="!resourceUsageSnapshot.isMemoryEnforced || !resourceUsageSnapshot.isCpuEnforced" role="alert">{{ t('resourcesPending') }}</small>
        </template>
        <small v-else>{{ t('envUnavailable') }}</small>
        <Button type="button" size="sm" variant="secondary" :disabled="disabled || isReclamationPending" @click="releaseIdleResources">
          {{ t(isReclamationPending ? 'resourcesReleasing' : 'resourcesRelease') }}
        </Button>
        <small role="status">{{ releaseFeedback }}</small>
      </div>
    </SettingGroup>
  </div>
</template>

<style scoped>
.resource-section { min-width: 0; border-block: 1px solid var(--border); padding-block: .75rem; }
.resource-section .item { max-width: none; }
.resource-feedback { display: grid; gap: .4rem; justify-items: start; color: var(--muted-foreground); font-size: .8125rem; }
[role="alert"] { color: var(--destructive); }
</style>
