import { computed, onScopeDispose, ref, shallowRef, watch, type UnwrapRef } from 'vue'
import type { Owner, Sync, MediaType } from '../model/types'
import type { ImportInput, MediaCapabilitiesResponse } from '@/api/media/mediaTypes'
import { createMediaService } from '@/api/media/mediaService'
import { ApiError } from '@/api/errors'
import { useAssetImportPlan } from './useAssetImportPlan'
import { useAssetImportReceipt } from './useAssetImportReceipt'

export type AssetImportFlow = UnwrapRef<ReturnType<typeof useAssetImport>>

export function useAssetImport(
  owner: Owner,
  sync: Sync,
  close: () => void,
  accepted: (operationId: number) => void,
  appendTarget?: ImportInput['append_to'],
  sourceOverride?: ImportInput['source'],
  initialMediaType?: MediaType,
) {
  const capabilities = shallowRef<MediaCapabilitiesResponse>()
  const busy = ref(false)
  const importError = shallowRef<unknown>()
  let isClosingImport = false
  let importRequestController: AbortController | undefined
  let capabilityController: AbortController | undefined

  const capability = appendTarget ? 'asset_append' : sourceOverride ? 'asset_library_copy' : 'asset_import'
  const original = owner.availableStorageTarget(capability)
  const instanceId = original?.instanceId ?? owner.availableStorageTarget('tasks')?.instanceId
  const draftExpired = ref(!original)
  const importTarget = computed(() => {
    const current = owner.availableStorageTarget(capability)
    return !draftExpired.value && current && current.instanceId === original?.instanceId
      && current.runtimeId === original.runtimeId ? current : undefined
  })
  const { taskTarget, pendingCommit, otherImportPending, creatingSequence, submitImportPlan, lookupImportReceipt, forgetPendingImport } =
    useAssetImportReceipt(owner, instanceId, sourceOverride?.kind === 'images', finishAcceptedImport)
  const draftApi = computed(() => importTarget.value && createMediaService(owner.client, importTarget.value))
  const enabled = computed(() => !pendingCommit.value && !!importTarget.value && !!taskTarget.value)
  const { draft, releaseDraft } = useAssetImportPlan(
    draftApi, enabled, busy, runImportRequest, appendTarget, sourceOverride, initialMediaType,
  )
  const { phase, plan } = draft
  const canCommit = computed(() => draft.canCommit.value && !otherImportPending.value)
  const canLookupImportReceipt = computed(() => pendingCommit.value && !!taskTarget.value && !busy.value)
  const canDismissImportLookup = computed(() => canLookupImportReceipt.value && importError.value instanceof ApiError && importError.value.status === 404)

  function abortRequests() {
    capabilityController?.abort()
    importRequestController?.abort()
    importRequestController = undefined
    busy.value = false
  }

  async function runImportRequest(executeImportOperation: (signal: AbortSignal) => Promise<void>) {
    busy.value = true
    importError.value = undefined
    importRequestController = new AbortController()
    const { signal } = importRequestController
    try {
      await executeImportOperation(signal)
    } catch (cause) {
      if (!signal.aborted) importError.value = cause
    } finally {
      if (importRequestController?.signal === signal) {
        importRequestController = undefined
        busy.value = false
      }
    }
  }

  watch([owner.state, importTarget, taskTarget], ([ownerState, current, tasks], [, previousImportTarget, lastTasks]) => {
    if (ownerState.phase === 'loading') return
    if (!draftExpired.value && ownerState.phase === 'ready' && (ownerState.snapshot.runtime_id !== original?.runtimeId
      || (ownerState.snapshot.storage.instance_id && ownerState.snapshot.storage.instance_id !== original?.instanceId))) {
      draftExpired.value = true
      abortRequests()
    }
    if (!tasks || (!pendingCommit.value && !current) || (lastTasks && tasks !== lastTasks)
      || (previousImportTarget && current !== previousImportTarget)) abortRequests()
  }, { flush: 'sync' })
  onScopeDispose(() => {
    abortRequests()
    if (!isClosingImport && !pendingCommit.value && phase.value !== 'accepted' && draftApi.value) {
      // The server expires unclaimed drafts if the connection is already gone.
      void releaseDraft(draftApi.value).catch(() => {})
    }
  }, true)

  async function loadCapabilities() {
    if (sourceOverride || pendingCommit.value) return
    const api = draftApi.value
    if (!api) return
    capabilityController?.abort()
    capabilityController = new AbortController()
    const { signal } = capabilityController
    try {
      const mediaCapabilities = await api.getMediaCapabilities(signal)
      if (signal.aborted) return
      capabilities.value = mediaCapabilities
      importError.value = undefined
    } catch (cause) {
      if (!signal.aborted) importError.value = cause
    }
  }

  function getMediaTypeCapabilities(mediaType: MediaType) {
    return capabilities.value?.items.filter(capabilityItem => capabilityItem.media_type === mediaType) ?? []
  }

  function isMediaTypeSupported(mediaType: MediaType) {
    return getMediaTypeCapabilities(mediaType).some(capabilityItem => capabilityItem.import !== 'unsupported')
  }

  function returnToPlan() {
    if (phase.value === 'details' && !busy.value && !pendingCommit.value) phase.value = 'review'
  }

  function finishAcceptedImport(operationId: number) {
    phase.value = 'accepted'
    forgetPendingImport()
    if (plan.value && draft.mediaType.value === 'image') sync.invalidateScope('library', 'image')
    else sync.invalidateScope('library')
    accepted(operationId)
    close()
  }

  async function commitImportPlan() {
    const targetLibrary = importTarget.value
    const reviewedPlan = plan.value
    if (!canCommit.value || !reviewedPlan || !targetLibrary) return
    if (!sourceOverride && !appendTarget) {
      await runImportRequest(signal => submitImportPlan(targetLibrary, reviewedPlan.preview_id, signal,
        draft.buildImportSelection(reviewedPlan.preview_id), draft.importDestinations.value))
      return
    }
    await runImportRequest(signal => submitImportPlan(targetLibrary, reviewedPlan.preview_id, signal, undefined, draft.importDestinations.value))
    if (importError.value instanceof ApiError && importError.value.details?.reason === 'import_settings_changed') {
      const conflict = importError.value
      returnToPlan()
      await draft.refreshEditedPlan()
      if (!importError.value) importError.value = conflict
    }
  }

  const changedPlan = ref(false)
  async function confirmImport() {
    if (!draft.canReview.value || phase.value !== 'details' || otherImportPending.value || !plan.value) return
    if (!sourceOverride) return commitImportPlan()
    changedPlan.value = false
    if (draft.needsRecheck.value) {
      const before = plan.value
      const reviewedDestinations = draft.importDestinations.value
      const selectedPlanItems = draft.activeItems.value.map(planItem => ({
        planItem, requested: (draft.mediaType.value === 'sequence' ? draft.name.value : draft.itemNames.value[planItem.source_index])?.trim(),
      }))
      await draft.refreshEditedPlan()
      const next = plan.value
      if (importError.value || !next || next === before || !draft.canReview.value || draft.needsRecheck.value) return
      // A user edit authorizes its exact value, never a server-selected alternative.
      if (!next.allowed || next.next_cursor || next.media_type !== before.media_type
        || JSON.stringify(reviewedDestinations) !== JSON.stringify(next.targets)
        || next.planned_asset_count !== before.planned_asset_count
        || next.append_to?.asset_id !== before.append_to?.asset_id || next.append_to?.expected_version !== before.append_to?.expected_version
        || next.items.length !== selectedPlanItems.length || next.warnings.some(w => !before.warnings.includes(w))
        || selectedPlanItems.some(({ planItem, requested }, i) => {
          const refreshedItem = next.items[i]
          return !refreshedItem || refreshedItem.source_index !== planItem.source_index || refreshedItem.name !== planItem.name
            || refreshedItem.unit_index !== planItem.unit_index || refreshedItem.warnings.some(w => !planItem.warnings.includes(w))
            || refreshedItem.asset_name !== (requested || planItem.asset_name) || refreshedItem.stored_filename !== planItem.stored_filename
            || refreshedItem.action !== planItem.action || refreshedItem.estimated_output_bytes !== planItem.estimated_output_bytes
        })) {
        changedPlan.value = true
        returnToPlan()
        return
      }
    }
    await commitImportPlan()
  }

  async function refreshImportReceipt() {
    if (canLookupImportReceipt.value) await runImportRequest(lookupImportReceipt)
  }

  function dismissImportLookup() {
    if (!canDismissImportLookup.value) return
    // A lookup miss does not prove rejection. Never release uploads or replay the write.
    isClosingImport = true
    forgetPendingImport()
    close()
  }

  async function cancel() {
    if (phase.value === 'accepted' || isClosingImport) return
    isClosingImport = true
    abortRequests()
    busy.value = true
    if (!pendingCommit.value && draftApi.value) {
      try {
        await releaseDraft(draftApi.value)
      } catch (cause) {
        importError.value = cause
        isClosingImport = false
        busy.value = false
        return
      }
    }
    close()
  }

  return {
    ...draft, busy, importError, capabilities, loadCapabilities, getMediaTypeCapabilities, isMediaTypeSupported,
    returnToPlan, pendingCommit, otherImportPending, canCommit, refreshImportReceipt, canLookupImportReceipt, draftExpired,
    creatingSequence, commitImportPlan, confirmImport, changedPlan, cancel, canDismissImportLookup, dismissImportLookup,
  }
}
