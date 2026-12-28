<script setup lang="ts">
import { computed, inject, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { confirmKey } from '@/host/types'
import { createStorageService } from '@/api/storage/storageService'
import type { CacheUsageResponse, StorageLocationResponse } from '@/api/storage/storageTypes'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { Button } from '@/shared/ui'
import CapacityBar from '@/shared/components/CapacityBar.vue'
import { formatStorageCapacity } from '@/shared/storageCapacity'
import { calculateCacheUsageBytes } from '../storageCapacity'

const props = defineProps<{
  owner: ReturnType<typeof useRuntimeStatus>
  storageLocation: StorageLocationResponse
  systemLimit: number
  cacheNodes?: CacheUsageResponse['nodes']
}>()
const emit = defineEmits<{ cacheUsageChanged: [locationId: number, remainingNodes: CacheUsageResponse['nodes']] }>()
const { t } = useI18n()
const confirmCleanup = inject(confirmKey)
const isExpanded = ref(false)
const isCacheBusy = ref(false)
const cacheFeedback = ref('')
const cacheController = new AbortController()
const locationCacheBytes = computed(() => calculateCacheUsageBytes(props.cacheNodes ?? []))
const cacheLimitBytes = computed(() => props.storageLocation.cache_limit_bytes || props.systemLimit)
const workflowGroups = computed(() => {
  const nodesByCanvas = new Map<string, CacheUsageResponse['nodes']>()
  for (const cacheNode of props.cacheNodes ?? []) {
    const canvasNodes = nodesByCanvas.get(cacheNode.canvas)
    if (canvasNodes) canvasNodes.push(cacheNode)
    else nodesByCanvas.set(cacheNode.canvas, [cacheNode])
  }
  return nodesByCanvas
})

async function confirmCacheCleanup() {
  const storageTarget = props.owner.availableStorageTarget('storage_management')
  if (!storageTarget || isCacheBusy.value) return
  const storageService = createStorageService(props.owner.client, storageTarget, cacheController.signal)
  const isCurrentLocation = () => !cacheController.signal.aborted && storageTarget === props.owner.availableStorageTarget('storage_management')
  isCacheBusy.value = true
  cacheFeedback.value = ''
  try {
    const reviewedUsage = await storageService.inspectCacheCleanup(props.storageLocation.id)
    if (!isCurrentLocation()) return
    if (!reviewedUsage.confirmation) {
      cacheFeedback.value = t('storageNoIdle')
      return
    }
    if (!await confirmCleanup?.(t('storageClearCache'), t('storageClearConfirm', {
      name: props.storageLocation.name, size: formatStorageCapacity(reviewedUsage.releasable_bytes),
      kept: reviewedUsage.nodes.filter(cacheNode => cacheNode.reason).length,
    })) || !isCurrentLocation()) return
    const clearedUsage = await storageService.clearCacheGenerations(props.storageLocation.id, reviewedUsage.generations, reviewedUsage.confirmation)
    if (!isCurrentLocation()) return
    cacheFeedback.value = t('storageReleased', { size: formatStorageCapacity(clearedUsage.released_bytes) })
    emit('cacheUsageChanged', props.storageLocation.id, clearedUsage.nodes)
  } catch {
    if (isCurrentLocation()) cacheFeedback.value = t('storageRequestFailed')
  } finally {
    isCacheBusy.value = false
  }
}
onUnmounted(() => cacheController.abort())
</script>

<template>
  <template v-if="cacheNodes">
    <CapacityBar v-if="cacheLimitBytes" :capacity-label="t('storageCacheBytes')" :used-bytes="locationCacheBytes"
      :total-bytes="cacheLimitBytes" is-cache-limit />
    <small v-else>{{ t('storageUsed', { size: formatStorageCapacity(locationCacheBytes) }) }}</small>
    <div v-if="cacheNodes.length" class="ap-tools">
      <Button size="sm" variant="muted-textonly" :disabled="isCacheBusy" :aria-expanded="isExpanded"
        @click="isExpanded = !isExpanded">{{ t(isExpanded ? 'storageHideUsage' : 'storageInspectCache') }}</Button>
      <Button size="sm" variant="secondary" :disabled="isCacheBusy || storageLocation.status !== 'online'" @click="confirmCacheCleanup">{{ t('storageClearCache') }}</Button>
    </div>
  </template>
  <small v-if="cacheFeedback" role="status">{{ cacheFeedback }}</small>
  <template v-if="isExpanded">
    <section v-for="[canvasName, canvasNodes] in workflowGroups" :key="canvasName">
      <div class="ap-line"><output>{{ canvasName }}</output>{{ formatStorageCapacity(calculateCacheUsageBytes(canvasNodes)) }}</div>
      <div v-for="cacheNode in canvasNodes" :key="cacheNode.node_id">
        <small>{{ cacheNode.name }} #{{ cacheNode.node_id }} · {{ formatStorageCapacity(cacheNode.used_bytes) }}</small>
        <small v-if="cacheNode.temporary_bytes">{{ t('storageTempFiles') }} {{ formatStorageCapacity(cacheNode.temporary_bytes) }}</small>
        <small v-if="cacheNode.reason">{{ t('storageKept_' + cacheNode.reason) }}</small>
      </div>
    </section>
  </template>
</template>

<style scoped>
small { display: block; overflow-wrap: anywhere; }
</style>
