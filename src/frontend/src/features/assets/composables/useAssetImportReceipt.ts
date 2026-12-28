import { computed, onScopeDispose, ref, shallowReactive, toRaw } from 'vue'
import type { Owner, StorageTarget } from '../model/types'
import { createMediaService } from '@/api/media/mediaService'
import type { ImportInput, ImportLocationTarget } from '@/api/media/mediaTypes'
import { knownRejection } from '@/api/errors'

// Only the lookup key survives dialog disposal. Files and preview IDs belong to the draft.
type PendingImport = { idempotencyKey: string; isCreatingSequence: boolean; isClaimed: boolean }
const pendingImports = new WeakMap<Owner, Map<string, PendingImport>>()

export function useAssetImportReceipt(
  owner: Owner,
  instanceId: string | undefined,
  isCombiningImages: boolean,
  onImportAccepted: (operationId: number) => void,
) {
  const runtimeOwner = toRaw(owner)
  const pendingReceiptsByInstance = pendingImports.get(runtimeOwner) ?? shallowReactive(new Map<string, PendingImport>())
  pendingImports.set(runtimeOwner, pendingReceiptsByInstance)
  // A hidden KeepAlive dialog still owns its submission. Only reopen a detached receipt.
  const existingReceipt = instanceId ? pendingReceiptsByInstance.get(instanceId) : undefined
  const restoredReceipt = existingReceipt?.isClaimed ? undefined : existingReceipt
  if (restoredReceipt) restoredReceipt.isClaimed = true
  const importIdempotencyKey = ref(restoredReceipt?.idempotencyKey)
  const creatingSequence = restoredReceipt?.isCreatingSequence ?? isCombiningImages
  onScopeDispose(() => {
    const receipt = instanceId ? pendingReceiptsByInstance.get(instanceId) : undefined
    if (receipt && receipt.idempotencyKey === importIdempotencyKey.value) receipt.isClaimed = false
  }, true)
  // Upload handles and previews are runtime-local. Receipts belong to the durable library.
  const taskTarget = computed(() => {
    const current = owner.availableStorageTarget('tasks')
    return current?.instanceId === instanceId ? current : undefined
  })
  const pendingCommit = computed(() => !!importIdempotencyKey.value)
  const otherImportPending = computed(() => !pendingCommit.value && !!instanceId && pendingReceiptsByInstance.has(instanceId))

  function forgetPendingImport() {
    if (instanceId && pendingReceiptsByInstance.get(instanceId)?.idempotencyKey === importIdempotencyKey.value) pendingReceiptsByInstance.delete(instanceId)
    importIdempotencyKey.value = undefined
  }

  async function submitImportPlan(
    importTarget: StorageTarget, importPreviewId: string, requestSignal: AbortSignal,
    importSelection?: ImportInput, importDestinations?: ImportLocationTarget[],
  ) {
    const mediaService = createMediaService(owner.client, importTarget)
    const idempotencyKey = crypto.randomUUID()
    importIdempotencyKey.value = idempotencyKey
    pendingReceiptsByInstance.set(importTarget.instanceId, { idempotencyKey, isCreatingSequence: creatingSequence, isClaimed: true })
    try {
      const importReceipt = importDestinations?.length
        ? await mediaService.commit(importPreviewId, idempotencyKey, requestSignal, importSelection, importDestinations)
        : importSelection ? await mediaService.commit(importPreviewId, idempotencyKey, requestSignal, importSelection)
          : await mediaService.commit(importPreviewId, idempotencyKey, requestSignal)
      if (importReceipt.kind !== 'import') throw new TypeError('Unexpected import receipt')
      if (!requestSignal.aborted) onImportAccepted(importReceipt.operation_id)
    } catch (cause) {
      if (requestSignal.aborted) return
      if (knownRejection(cause)) {
        forgetPendingImport()
        throw cause
      }
      await lookupImportReceipt(requestSignal)
    }
  }

  async function lookupImportReceipt(requestSignal: AbortSignal) {
    const idempotencyKey = importIdempotencyKey.value
    if (!idempotencyKey || !taskTarget.value || requestSignal.aborted) return
    const mediaService = createMediaService(owner.client, taskTarget.value)
    const importReceipt = await mediaService.lookup('import', idempotencyKey, undefined, requestSignal)
    if (importReceipt.kind !== 'import') throw new TypeError('Unexpected import receipt')
    if (!requestSignal.aborted) onImportAccepted(importReceipt.operation_id)
  }

  return { pendingCommit, otherImportPending, taskTarget, creatingSequence, submitImportPlan, lookupImportReceipt, forgetPendingImport }
}
