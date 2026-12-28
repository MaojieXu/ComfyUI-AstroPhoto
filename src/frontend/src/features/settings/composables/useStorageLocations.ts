import { computed, inject, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, knownRejection } from '@/api/errors'
import { createStorageService } from '@/api/storage/storageService'
import type { StorageCatalogResponse, StorageDirectoryResponse, StorageLocationPurpose, StorageLocationResponse, StoragePolicyResponse } from '@/api/storage/storageTypes'
import { confirmKey } from '@/host/types'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'

import { BYTES_PER_GIGABYTE, convertGigabytesToBytes } from '@/shared/storageCapacity'

export interface StorageLocationDraft {
  isVolumeEdit: boolean
  isCacheLimited: boolean
  originalLocation?: StorageLocationResponse
  directoryGrant?: Extract<StorageDirectoryResponse, { selectionStatus: 'selected' }>
  locationName: string
  reservedGigabytes: number
  cacheLimitGigabytes: number
  shouldPreferLocation: boolean
}

/** Keep native desktop grants and unsaved settings isolated to the selected library. */
export function useStorageLocations(storageOwner: ReturnType<typeof useRuntimeStatus>) {
  const { t, locale } = useI18n()
  const confirmStorageChange = inject(confirmKey)
  const storageTarget = computed(() => storageOwner.availableStorageTarget('storage_management'))
  let editingLibraryId: string | undefined
  const storagePurpose = ref<StorageLocationPurpose>('assets')
  const storageCatalog = shallowRef<StorageCatalogResponse>()
  const storageDraft = ref<StorageLocationDraft>()
  const originalStorageDraft = shallowRef<string>()
  const storageFailure = shallowRef<unknown>()
  const isStorageBusy = ref(false)
  let storageController = new AbortController()
  const storagePolicy = computed(() => storageCatalog.value?.policies.find(storagePolicyEntry => storagePolicyEntry.purpose === storagePurpose.value))
  const orderedLocations = computed(() => {
    const locationsById = new Map(storageCatalog.value?.locations.map(location => [location.id, location]))
    return storagePolicy.value?.location_ids.map(locationId => locationsById.get(locationId)!) ?? []
  })
  const sharedLocations = computed(() => {
    const storageVolumeId = storageDraft.value?.originalLocation?.volume_id ?? storageDraft.value?.directoryGrant?.volumeId
    return storageCatalog.value?.locations.filter(storageLocation => storageLocation.volume_id === storageVolumeId) ?? []
  })
  const selectedLocation = computed(() => {
    const selectedPath = storageDraft.value?.directoryGrant?.path.toLowerCase()
    return selectedPath ? sharedLocations.value.find(location => location.path.toLowerCase() === selectedPath) : undefined
  })
  const isDuplicateLocation = computed(() => !!selectedLocation.value && !!storagePolicy.value?.location_ids.includes(selectedLocation.value.id))
  const storageErrorKey = computed(() => {
    if (!storageFailure.value) return ''
    if (storageFailure.value instanceof ApiError) {
      switch (storageFailure.value.code) {
        case 'STORAGE_LOCATION_OCCUPIED': return 'storageOccupied'
        case 'STORAGE_LOCATION_UNAVAILABLE': return 'storageUnavailable'
        case 'REVISION_CONFLICT': return 'storageConflict'
        case 'INSUFFICIENT_DISK_SPACE': return 'diskFull'
      }
    }
    return 'storageRequestFailed'
  })

  async function runStorageRequest(storageAction: (storageService: ReturnType<typeof createStorageService>) => Promise<StorageCatalogResponse | void>) {
    const requestTarget = storageTarget.value
    if (!requestTarget || isStorageBusy.value) return
    const { signal } = storageController
    const storageService = createStorageService(storageOwner.client, requestTarget, signal)
    isStorageBusy.value = true
    storageFailure.value = undefined
    try {
      const updatedCatalog = await storageAction(storageService)
      if (!signal.aborted && requestTarget === storageTarget.value && updatedCatalog) storageCatalog.value = updatedCatalog
    } catch (storageRequestError) {
      if (!signal.aborted) storageFailure.value = storageRequestError
    } finally {
      if (!signal.aborted) isStorageBusy.value = false
    }
  }

  async function canLeaveStorage() {
    return !isStorageBusy.value && (!storageDraft.value || JSON.stringify(storageDraft.value) === originalStorageDraft.value
      || !!await confirmStorageChange?.(t('storageTitle'), t('storageDiscard')))
  }

  function cancelLocationEdit() {
    storageDraft.value = undefined
    storageFailure.value = undefined
  }

  async function reloadStorageCatalog() {
    if (!await canLeaveStorage()) return
    cancelLocationEdit()
    await runStorageRequest(storageService => storageService.readStorageCatalog())
  }

  watch(storageTarget, (activeStorageTarget, previousStorageTarget) => {
    if (activeStorageTarget === previousStorageTarget) return
    storageController.abort()
    storageController = new AbortController()
    isStorageBusy.value = false
    if (!activeStorageTarget) return
    if (storageDraft.value) {
      if (activeStorageTarget.instanceId !== editingLibraryId) {
        storageCatalog.value = undefined
        storageFailure.value = new ApiError({ kind: 'http', code: 'REVISION_CONFLICT', status: 409 })
      }
      return
    }
    storageCatalog.value = undefined
    void reloadStorageCatalog()
  }, { immediate: true })
  onUnmounted(() => storageController.abort())
  function openLocationEditor(storageLocation?: StorageLocationResponse, isVolumeEdit = false) {
    editingLibraryId = storageTarget.value?.instanceId
    storageFailure.value = undefined
    storageDraft.value = {
      originalLocation: storageLocation, locationName: storageLocation?.name ?? '',
      isVolumeEdit, isCacheLimited: !!storageLocation?.cache_limit_bytes,
      reservedGigabytes: (storageLocation?.reserved_bytes ?? 0) / BYTES_PER_GIGABYTE,
      cacheLimitGigabytes: (storageLocation?.cache_limit_bytes ?? 0) / BYTES_PER_GIGABYTE,
      shouldPreferLocation: false,
    }
    originalStorageDraft.value = JSON.stringify(storageDraft.value)
  }

  function selectLocationDirectory(reconnectLocation?: StorageLocationResponse) {
    if (storageDraft.value && storageTarget.value?.instanceId !== editingLibraryId) return
    const activeDraft = storageDraft.value
    const activeController = storageController
    return runStorageRequest(async storageService => {
      const directoryGrant = await storageService.selectStorageDirectory(reconnectLocation ? 'reconnect' : 'location', locale.value)
      if (directoryGrant.selectionStatus === 'cancelled' || activeController.signal.aborted) return
      if (directoryGrant.selectionStatus !== 'selected') throw new Error('Folder unavailable')
      if (reconnectLocation) return storageService.reconnectStorageLocation(reconnectLocation.id, {
        expected_version: reconnectLocation.version, path: directoryGrant.path, token: directoryGrant.token,
      })
      if (!activeDraft || activeDraft !== storageDraft.value) return
      const previousName = activeDraft.directoryGrant?.path.split(/[\\/]/).pop()
      activeDraft.directoryGrant = directoryGrant
      const existingLocation = selectedLocation.value
      if (existingLocation || !activeDraft.locationName || activeDraft.locationName === previousName)
        activeDraft.locationName = existingLocation?.name ?? directoryGrant.path.split(/[\\/]/).pop() ?? ''
    })
  }

  const draftReservedBytes = computed(() => storageDraft.value?.isVolumeEdit
    ? convertGigabytesToBytes(storageDraft.value.reservedGigabytes) : sharedLocations.value[0]?.reserved_bytes ?? 0)
  const draftCacheLimitBytes = computed(() => storageDraft.value?.isCacheLimited
    ? convertGigabytesToBytes(storageDraft.value.cacheLimitGigabytes) : 0)
  const isStorageDraftValid = computed(() => {
    const activeDraft = storageDraft.value
    if (!activeDraft || storageTarget.value?.instanceId !== editingLibraryId || !(activeDraft.originalLocation || activeDraft.directoryGrant) || !activeDraft.locationName.trim()) return false
    if (isDuplicateLocation.value) return false
    if (activeDraft.isVolumeEdit) return Number.isSafeInteger(draftReservedBytes.value) && draftReservedBytes.value >= 0
    return storagePurpose.value !== 'cache' || !activeDraft.isCacheLimited
      || (Number.isSafeInteger(draftCacheLimitBytes.value) && draftCacheLimitBytes.value > 0)
  })

  async function saveStorageDraft() {
    const activeDraft = storageDraft.value
    const activePolicy = storagePolicy.value
    const activeController = storageController
    if (!activeDraft || !activePolicy || !isStorageDraftValid.value) return
    const sharedLocation = sharedLocations.value[0]
    const reservedBytes = draftReservedBytes.value
    await runStorageRequest(async storageService => {
      const { originalLocation, directoryGrant } = activeDraft
      const volumeFields = { reserved_bytes: reservedBytes, expected_volume_version: sharedLocation?.volume_version }
      const locationFields = {
        name: activeDraft.locationName.trim(),
        ...(storagePurpose.value === 'cache' ? { cache_limit_bytes: draftCacheLimitBytes.value } : {}),
      }
      try {
        const savedCatalog = originalLocation
          ? await storageService.updateStorageLocation(originalLocation.id, { ...(activeDraft.isVolumeEdit ? volumeFields : locationFields), expected_version: originalLocation.version })
          : await storageService.createStorageLocation({ ...locationFields, ...volumeFields, path: directoryGrant!.path, token: directoryGrant!.token,
            purpose: activePolicy.purpose, expected_policy_version: activePolicy.version, prefer: activeDraft.shouldPreferLocation })
        if (!activeController.signal.aborted) cancelLocationEdit()
        return savedCatalog
      } catch (storageSaveError) {
        if (knownRejection(storageSaveError) || activeController.signal.aborted) throw storageSaveError
        const actualCatalog = await storageService.readStorageCatalog()
        const actualPolicy = actualCatalog.policies.find(storagePolicyEntry => storagePolicyEntry.purpose === activePolicy.purpose)!
        const savedLocation = actualCatalog.locations.find(storageLocation => storageLocation.path === (originalLocation?.path ?? directoryGrant?.path))
        if (activeDraft.isVolumeEdit) {
          if (!savedLocation || savedLocation.volume_id !== originalLocation?.volume_id || savedLocation.reserved_bytes !== reservedBytes) throw storageSaveError
        } else if (!savedLocation || savedLocation.name !== locationFields.name || !actualPolicy.location_ids.includes(savedLocation.id)
          || (!originalLocation && activeDraft.shouldPreferLocation && actualPolicy.mode === 'pinned' && actualPolicy.preferred_location_id !== savedLocation.id)
          || (!originalLocation && activeDraft.shouldPreferLocation && actualPolicy.mode === 'priority' && actualPolicy.location_ids[0] !== savedLocation.id)
          || (locationFields.cache_limit_bytes !== undefined
            && savedLocation.cache_limit_bytes !== locationFields.cache_limit_bytes)) throw storageSaveError
        if (!activeController.signal.aborted) cancelLocationEdit()
        return actualCatalog
      }
    })
  }

  function saveStoragePolicy(changedPolicy: Partial<StoragePolicyResponse>) {
    const activePolicy = storagePolicy.value
    if (!activePolicy) return
    const proposedPolicy = { ...activePolicy, ...changedPolicy }
    if (proposedPolicy.mode !== 'pinned') proposedPolicy.preferred_location_id = null
    else proposedPolicy.preferred_location_id ??= proposedPolicy.location_ids[0]
    return runStorageRequest(storageService => storageService.saveStoragePolicy(proposedPolicy))
  }

  function moveStorageLocation(locationId: number, targetPriorityIndex: number) {
    const orderedLocationIds = storagePolicy.value?.location_ids
    if (!orderedLocationIds || targetPriorityIndex < 0 || targetPriorityIndex >= orderedLocationIds.length) return
    const currentPriorityIndex = orderedLocationIds.indexOf(locationId)
    if (currentPriorityIndex < 0 || currentPriorityIndex === targetPriorityIndex) return
    const reorderedLocationIds = [...orderedLocationIds]
    reorderedLocationIds.splice(currentPriorityIndex, 1)
    reorderedLocationIds.splice(targetPriorityIndex, 0, locationId)
    return saveStoragePolicy({ location_ids: reorderedLocationIds })
  }

  return { storagePurpose, storageCatalog, storagePolicy, storageTarget, storageDraft, draftReservedBytes, storageFailure, storageErrorKey,
    orderedLocations, sharedLocations, selectedLocation, isDuplicateLocation, isStorageBusy, isStorageDraftValid, canLeaveStorage, cancelLocationEdit,
    reloadStorageCatalog, openLocationEditor, selectLocationDirectory, saveStorageDraft, saveStoragePolicy, moveStorageLocation }
}
