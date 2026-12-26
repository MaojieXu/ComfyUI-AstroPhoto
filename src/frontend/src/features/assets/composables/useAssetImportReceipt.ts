import { computed, onScopeDispose, ref, shallowReactive, toRaw } from 'vue'
import type { Owner, StorageTarget } from '../model/types'
import { createMediaService } from '@/api/media/mediaService'
import type { ImportInput } from '@/api/media/mediaTypes'
import { knownRejection } from '@/api/errors'

// Only the lookup key survives dialog disposal. Files and preview IDs belong to the draft.
type PendingImport = { key: string; isCreatingSequence: boolean; isClaimed: boolean }
const pendingImports = new WeakMap<Owner, Map<string, PendingImport>>()

export function useAssetImportReceipt(
  owner: Owner,
  instanceId: string | undefined,
  isCombiningImages: boolean,
  accepted: (operationId: number) => void,
) {
  const runtimeOwner = toRaw(owner)
  const pendingReceiptsByInstance = pendingImports.get(runtimeOwner) ?? shallowReactive(new Map<string, PendingImport>())
  pendingImports.set(runtimeOwner, pendingReceiptsByInstance)
  // A hidden KeepAlive dialog still owns its submission. Only reopen a detached receipt.
  const existingReceipt = instanceId ? pendingReceiptsByInstance.get(instanceId) : undefined
  const restoredReceipt = existingReceipt?.isClaimed ? undefined : existingReceipt
  if (restoredReceipt) restoredReceipt.isClaimed = true
  const commitKey = ref(restoredReceipt?.key)
  const creatingSequence = restoredReceipt?.isCreatingSequence ?? isCombiningImages
  onScopeDispose(() => {
    const receipt = instanceId ? pendingReceiptsByInstance.get(instanceId) : undefined
    if (receipt && receipt.key === commitKey.value) receipt.isClaimed = false
  }, true)
  // Upload handles and previews are runtime-local. Receipts belong to the durable library.
  const taskTarget = computed(() => {
    const current = owner.availableStorageTarget('tasks')
    return current?.instanceId === instanceId ? current : undefined
  })
  const pendingCommit = computed(() => !!commitKey.value)
  const otherImportPending = computed(() => !pendingCommit.value && !!instanceId && pendingReceiptsByInstance.has(instanceId))

  function forgetCommit() {
    if (instanceId && pendingReceiptsByInstance.get(instanceId)?.key === commitKey.value) pendingReceiptsByInstance.delete(instanceId)
    commitKey.value = undefined
  }

  async function submit(importTarget: StorageTarget, previewId: string, signal: AbortSignal, selection?: ImportInput) {
    const api = createMediaService(owner.client, importTarget)
    const key = crypto.randomUUID()
    commitKey.value = key
    pendingReceiptsByInstance.set(importTarget.instanceId, { key, isCreatingSequence: creatingSequence, isClaimed: true })
    try {
      const operation = selection ? await api.commit(previewId, key, signal, selection) : await api.commit(previewId, key, signal)
      if (operation.kind !== 'import') throw new TypeError('Unexpected import receipt')
      if (!signal.aborted) accepted(operation.operation_id)
    } catch (cause) {
      if (signal.aborted) return
      if (knownRejection(cause)) {
        forgetCommit()
        throw cause
      }
      await lookup(signal)
    }
  }

  async function lookup(signal: AbortSignal) {
    const key = commitKey.value
    if (!key || !taskTarget.value || signal.aborted) return
    const api = createMediaService(owner.client, taskTarget.value)
    const operation = await api.lookup('import', key, undefined, signal)
    if (operation.kind !== 'import') throw new TypeError('Unexpected import receipt')
    if (!signal.aborted) accepted(operation.operation_id)
  }

  return { pendingCommit, otherImportPending, taskTarget, creatingSequence, submit, lookup, forgetCommit }
}
