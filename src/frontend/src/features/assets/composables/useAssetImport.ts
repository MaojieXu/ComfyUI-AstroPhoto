import { computed, onScopeDispose, ref, shallowRef, watch, type UnwrapRef } from 'vue'
import type { Owner, Sync, MediaType } from '../model/types'
import type { ImportInput, MediaCapabilities } from '@/api/media/mediaTypes'
import { mediaService } from '@/api/media/mediaService'
import { ApiError } from '@/api/errors'
import { useAssetImportPlan } from './useAssetImportPlan'
import { useAssetImportReceipt } from './useAssetImportReceipt'

export type { ImportSourceKind } from './useAssetImportPlan'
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
  const capabilities = shallowRef<MediaCapabilities>()
  const busy = ref(false)
  const error = shallowRef<unknown>()
  let closing = false
  let controller: AbortController | undefined
  let capabilityRequest: AbortController | undefined

  const capability = appendTarget ? 'asset_append' : sourceOverride ? 'asset_library_copy' : 'asset_import'
  const original = owner.availableStorageTarget(capability)
  const instanceId = original?.instanceId ?? owner.availableStorageTarget('tasks')?.instanceId
  const draftExpired = ref(!original)
  const target = computed(() => {
    const current = owner.availableStorageTarget(capability)
    return !draftExpired.value && current && current.instanceId === original?.instanceId
      && current.runtimeId === original.runtimeId ? current : undefined
  })
  const { taskTarget, pendingCommit, otherImportPending, creatingSequence, submit, lookup, forgetCommit } =
    useAssetImportReceipt(owner, instanceId, sourceOverride?.kind === 'images', finish)
  const draftApi = computed(() => target.value && mediaService(owner.client, target.value))
  const enabled = computed(() => !pendingCommit.value && !!target.value && !!taskTarget.value)
  const { draft, releaseDraft } = useAssetImportPlan(
    draftApi, enabled, busy, runRequest, appendTarget, sourceOverride, initialMediaType,
  )
  const { phase, plan } = draft
  const canCommit = computed(() => draft.canCommit.value && !otherImportPending.value)
  const canVerify = computed(() => pendingCommit.value && !!taskTarget.value && !busy.value)
  const canDismiss = computed(() => canVerify.value && error.value instanceof ApiError && error.value.status === 404)

  function abortRequests() {
    capabilityRequest?.abort()
    controller?.abort()
    controller = undefined
    busy.value = false
  }

  async function runRequest(action: (signal: AbortSignal) => Promise<void>) {
    busy.value = true
    error.value = undefined
    controller = new AbortController()
    const { signal } = controller
    try {
      await action(signal)
    } catch (cause) {
      if (!signal.aborted) error.value = cause
    } finally {
      if (controller?.signal === signal) {
        controller = undefined
        busy.value = false
      }
    }
  }

  watch([owner.state, target, taskTarget], ([state, current, tasks], [, lastTarget, lastTasks]) => {
    if (state.phase === 'loading') return
    if (!draftExpired.value && state.phase === 'ready' && (state.snapshot.runtime_id !== original?.runtimeId
      || (state.snapshot.storage.instance_id && state.snapshot.storage.instance_id !== original?.instanceId))) {
      draftExpired.value = true
      abortRequests()
    }
    if (!tasks || (!pendingCommit.value && !current) || (lastTasks && tasks !== lastTasks)
      || (lastTarget && current !== lastTarget)) abortRequests()
  }, { flush: 'sync' })
  onScopeDispose(() => {
    abortRequests()
    if (!closing && !pendingCommit.value && phase.value !== 'accepted' && draftApi.value) {
      // The server expires unclaimed drafts if the connection is already gone.
      void releaseDraft(draftApi.value).catch(() => {})
    }
  }, true)

  async function loadCapabilities() {
    if (sourceOverride || pendingCommit.value) return
    const api = draftApi.value
    if (!api) return
    capabilityRequest?.abort()
    capabilityRequest = new AbortController()
    const { signal } = capabilityRequest
    try {
      const result = await api.capabilities(signal)
      if (signal.aborted) return
      capabilities.value = result
      error.value = undefined
    } catch (cause) {
      if (!signal.aborted) error.value = cause
    }
  }

  function capabilityFor(type: MediaType) {
    return capabilities.value?.items.filter(item => item.media_type === type) ?? []
  }

  function supportedFor(type: MediaType) {
    return capabilityFor(type).some(item => item.import !== 'unsupported')
  }

  function returnToPlan() {
    if (phase.value === 'details' && !busy.value && !pendingCommit.value) phase.value = 'review'
  }

  function finish(operationId: number) {
    phase.value = 'accepted'
    forgetCommit()
    if (plan.value && draft.mediaType.value === 'image') sync.invalidateScope('library', 'image')
    else sync.invalidateScope('library')
    accepted(operationId)
    close()
  }

  async function commit() {
    const current = target.value
    const preview = plan.value
    if (!canCommit.value || !preview || !current) return
    await runRequest(signal => submit(current, preview.preview_id, signal))
    if (error.value instanceof ApiError && error.value.details?.reason === 'import_settings_changed') {
      const conflict = error.value
      returnToPlan()
      await draft.rerecheck()
      if (!error.value) error.value = conflict
    }
  }

  const changedPlan = ref(false)
  async function confirmImport() {
    if (!draft.canReview.value || phase.value !== 'details' || otherImportPending.value || !plan.value) return
    changedPlan.value = false
    if (draft.needsRecheck.value) {
      const before = plan.value
      const selected = draft.activeItems.value.map(item => ({
        item, requested: (draft.mediaType.value === 'sequence' ? draft.name.value : draft.itemNames.value[item.source_index])?.trim(),
      }))
      await draft.rerecheck()
      const next = plan.value
      if (error.value || !next || next === before || !draft.canReview.value || draft.needsRecheck.value) return
      // A user edit authorizes its exact value, never a server-selected alternative.
      if (!next.allowed || next.next_cursor || next.media_type !== before.media_type
        || next.planned_asset_count !== before.planned_asset_count
        || next.append_to?.asset_id !== before.append_to?.asset_id || next.append_to?.expected_version !== before.append_to?.expected_version
        || next.items.length !== selected.length || next.warnings.some(w => !before.warnings.includes(w))
        || selected.some(({ item, requested }, i) => {
          const result = next.items[i]
          return !result || result.source_index !== item.source_index || result.name !== item.name
            || result.unit_index !== item.unit_index || result.warnings.some(w => !item.warnings.includes(w))
            || result.asset_name !== (requested || item.asset_name) || result.stored_filename !== item.stored_filename
            || result.action !== item.action || result.estimated_output_bytes !== item.estimated_output_bytes
        })) {
        changedPlan.value = true
        returnToPlan()
        return
      }
    }
    await commit()
  }

  async function verifyCommit() {
    if (canVerify.value) await runRequest(lookup)
  }

  function dismissCheck() {
    if (!canDismiss.value) return
    // A lookup miss does not prove rejection. Never release uploads or replay the write.
    closing = true
    forgetCommit()
    close()
  }

  async function cancel() {
    if (phase.value === 'accepted' || closing) return
    closing = true
    abortRequests()
    busy.value = true
    if (!pendingCommit.value && draftApi.value) {
      try {
        await releaseDraft(draftApi.value)
      } catch (cause) {
        error.value = cause
        closing = false
        busy.value = false
        return
      }
    }
    close()
  }

  return {
    ...draft, busy, error, capabilities, loadCapabilities, capabilityFor, supportedFor,
    returnToPlan, pendingCommit, otherImportPending, canCommit, verifyCommit, canVerify, draftExpired,
    creatingSequence, commit, confirmImport, changedPlan, cancel, canDismiss, dismissCheck,
  }
}
