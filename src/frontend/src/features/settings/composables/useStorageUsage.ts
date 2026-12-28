import { computed, ref, shallowRef, watch, type Ref } from 'vue'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { createStorageService } from '@/api/storage/storageService'
import { createBackupService, type BackupHistoryResponse } from '@/api/storage/backups'
import type { ArchiveStatusResponse } from '@/api/storage/archives'
import type { CacheUsageResponse, StorageCatalogResponse } from '@/api/storage/storageTypes'
import { calculateCacheUsageBytes } from '../storageCapacity'

/** Share one usage snapshot across directories. Never carry data into another library. */
export function useStorageUsage(storageOwner: ReturnType<typeof useRuntimeStatus>, storageCatalog: Ref<StorageCatalogResponse | undefined>) {
  const archiveStatus = shallowRef<ArchiveStatusResponse>()
  const backupHistory = shallowRef<BackupHistoryResponse>()
  const cacheNodes = shallowRef<CacheUsageResponse['nodes']>()
  const hasUsageFailure = ref(false)
  const storageTarget = computed(() => storageOwner.availableStorageTarget('storage_management'))
  const assetBytes = computed(() => archiveStatus.value && Object.values(archiveStatus.value.location_bytes).reduce((totalBytes, locationBytes) => totalBytes + locationBytes, 0))
  const cacheBytes = computed(() => cacheNodes.value && calculateCacheUsageBytes(cacheNodes.value))
  const nodesByLocation = computed(() => {
    const locationNodes = new Map<number, CacheUsageResponse['nodes']>()
    for (const cacheNode of cacheNodes.value ?? []) {
      const locationCacheNodes = locationNodes.get(cacheNode.storage_location_id)
      if (locationCacheNodes) locationCacheNodes.push(cacheNode)
      else locationNodes.set(cacheNode.storage_location_id, [cacheNode])
    }
    return locationNodes
  })

  const usageRevision = ref(0)
  watch([storageTarget, () => !!storageCatalog.value, usageRevision], ([activeTarget, hasCatalog], previous, onCleanup) => {
    if (activeTarget !== previous[0]) {
      archiveStatus.value = undefined
      backupHistory.value = undefined
      cacheNodes.value = undefined
    }
    if (!activeTarget || !hasCatalog) return
    const usageController = new AbortController()
    onCleanup(() => usageController.abort())
    const storageService = createStorageService(storageOwner.client, activeTarget, usageController.signal)
    const backupService = createBackupService(storageOwner.client, activeTarget, usageController.signal)
    hasUsageFailure.value = false
    async function loadStorageUsageSnapshot<T>(usageRequest: Promise<T>, usageSnapshot: Ref<T | undefined>) {
      const previousSnapshot = usageSnapshot.value
      try {
        const usageResponse = await usageRequest
        if (!usageController.signal.aborted && usageSnapshot.value === previousSnapshot) usageSnapshot.value = usageResponse
      } catch {
        if (usageController.signal.aborted || usageSnapshot.value !== previousSnapshot) return
        usageSnapshot.value = undefined
        hasUsageFailure.value = true
      }
    }
    void loadStorageUsageSnapshot(storageService.readCacheUsage().then(cacheUsage => cacheUsage.nodes), cacheNodes)
    void loadStorageUsageSnapshot(storageService.readArchiveStatus(), archiveStatus)
    void loadStorageUsageSnapshot(backupService.readBackupHistory(), backupHistory)
  })
  function replaceLocationCacheNodes(locationId: number, remainingNodes: CacheUsageResponse['nodes']) {
    if (!cacheNodes.value) return
    cacheNodes.value = cacheNodes.value.filter(cacheNode => cacheNode.storage_location_id !== locationId).concat(remainingNodes)
  }
  function refreshStorageUsage() { usageRevision.value++ }
  return { archiveStatus, backupHistory, assetBytes, cacheBytes, nodesByLocation, hasUsageFailure, refreshStorageUsage, replaceLocationCacheNodes }
}
