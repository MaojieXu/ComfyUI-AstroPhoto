<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { parseResourceRelease, parseResourceStatus, readResourceSnapshot } from '@/api/resources'
import ResourceDetailsDialog from './ResourceDetailsDialog.vue'
import ResourceUsageSummary from './ResourceUsageSummary.vue'
import InputSlider from '@/shared/components/InputSlider.vue'
import MemoryLimitField from './MemoryLimitField.vue'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { formatSize } from '@/shared/formatSize'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Switch } from '@/shared/ui'
import type { EnvironmentPreferenceInput } from '../environment'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; disabled: boolean; preferences: EnvironmentPreferenceInput; revision: number }>()
const emit = defineEmits<{ changeResource: [changes: Partial<EnvironmentPreferenceInput>]; openCache: [] }>()
const isDetailsOpen = ref(false)
const { t } = useI18n()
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
    const resourceUsage = await readResourceSnapshot(runtimeTarget, resourceController.signal, () => props.owner.client.json('/resources/status', {
      target: runtimeTarget, cache: 'no-store', parse: parseResourceStatus,
    }))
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
      ...(releaseReceipt.evictedCacheBytes || releaseReceipt.closedSessionCount || !releaseReceipt.skippedReasons.length
        ? [t('resourcesReleased', { size: formatSize(releaseReceipt.evictedCacheBytes), count: releaseReceipt.closedSessionCount })] : []),
      ...releaseReceipt.skippedReasons.map(skipReason => t('resourcesSkip_' + skipReason)),
    ].join(' ')
  } catch {
    if (requestGeneration === usageGeneration) releaseFeedback.value = t('resourcesReleaseUnknown')
  } finally {
    isReclamationPending.value = false
  }
}


const firstWaitingTask = computed(() => resourceUsageSnapshot.value?.waitingTasks[0])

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
    <SettingGroup :title="t('resourceUsage')">
      <template #actions>
        <Button type="button" size="sm" variant="muted-textonly" @click="isDetailsOpen = true">{{ t('resourceDetails') }}</Button>
      </template>
      <ResourceUsageSummary :resource-usage-snapshot />
      <template v-if="resourceUsageSnapshot">
        <small v-if="resourceUsageSnapshot.waitingTaskCount" role="status">
          {{ t('resourcesWaiting', { count: resourceUsageSnapshot.waitingTaskCount }) }}
          <template v-if="firstWaitingTask"> · {{ t('resourcesWait_' + firstWaitingTask.waitReason) }}
            <template v-if="firstWaitingTask.memoryDeficitBytes"> · {{ t('resourcesShortfall', { size: formatSize(firstWaitingTask.memoryDeficitBytes) }) }}</template>
          </template>
        </small>
          <small v-if="!resourceUsageSnapshot.isMemoryEnforced || !resourceUsageSnapshot.isCpuEnforced" role="alert">{{ t('resourcesPending') }}</small>
        </template>
      <div class="resource-actions">
        <Button type="button" size="sm" variant="secondary" :disabled="disabled || isReclamationPending" @click="releaseIdleResources">
          {{ t(isReclamationPending ? 'resourcesReleasing' : 'resourcesRelease') }}
        </Button>
      </div>
        <ResourceDetailsDialog v-if="isDetailsOpen" :key="resourceRuntimeId" :owner :release-feedback :is-reclamation-pending
          @release="releaseIdleResources" @close="isDetailsOpen = false" @open-cache="isDetailsOpen = false; emit('openCache')">
          <ResourceUsageSummary :resource-usage-snapshot />
        </ResourceDetailsDialog>
      <small v-if="releaseFeedback" role="status">{{ releaseFeedback }}</small>
    </SettingGroup>
    <SettingGroup :title="t('resourcesTitle')">
      <MemoryLimitField preference-key="memory_limit_bytes" :disabled :model-value="preferences.memory_limit_bytes"
        @update:model-value="emit('changeResource', { memory_limit_bytes: $event })" />
      <FormItem id="resource-cpu_limit_percent" :label="t('resources_cpu_limit_percent')" :tooltip="t('resourcesHelp_cpu_limit_percent')">
        <InputSlider dense :min="1" :max="100" :step="1" :disabled :label="t('resources_cpu_limit_percent')" :model-value="preferences.cpu_limit_percent"
          @update:model-value="emit('changeResource', { cpu_limit_percent: $event })" />
      </FormItem>
      <FormItem id="resource-auto" v-slot="{ control: automaticControl }" size="compact" :label="t('resourcesAuto')" :tooltip="t('resourcesAutoHelp')">
        <Switch v-bind="automaticControl" :disabled :model-value="preferences.automatic_reclamation"
          @update:model-value="emit('changeResource', { automatic_reclamation: $event })" />
      </FormItem>
    </SettingGroup>
  </div>
</template>

<style scoped>
.resource-section { min-width: 0; }
.resource-section .ap-setting-group + .ap-setting-group { margin-top: 1rem; padding-top: 1rem; }
.resource-section .item { max-width: none; }
.resource-actions { display: flex; justify-content: flex-end; }
small { color: var(--muted-foreground); }
[role="alert"] { color: var(--destructive); }
</style>
