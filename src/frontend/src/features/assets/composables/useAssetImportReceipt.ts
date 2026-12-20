import { computed, onScopeDispose, ref, shallowReactive, toRaw } from 'vue'
import type { Owner, StorageTarget } from '../model/types'
import { mediaService } from '@/api/media/mediaService'
import { knownRejection } from '@/api/errors'

// Only the lookup key survives dialog disposal. Files and preview IDs belong to the draft.
type PendingImport = { key: string; creatingSequence: boolean; claimed: boolean }
const pendingImports = new WeakMap<Owner, Map<string, PendingImport>>()

export function useAssetImportReceipt(
  owner: Owner,
  instanceId: string | undefined,
  combining: boolean,
  accepted: (operationId: number) => void,
) {
  const runtime = toRaw(owner)
  const pending = pendingImports.get(runtime) ?? shallowReactive(new Map<string, PendingImport>())
  pendingImports.set(runtime, pending)
  // A hidden KeepAlive dialog still owns its submission. Only reopen a detached receipt.
  const existing = instanceId ? pending.get(instanceId) : undefined
  const restored = existing?.claimed ? undefined : existing
  if (restored) restored.claimed = true
  const commitKey = ref(restored?.key)
  const creatingSequence = restored?.creatingSequence ?? combining
  onScopeDispose(() => {
    const receipt = instanceId ? pending.get(instanceId) : undefined
    if (receipt && receipt.key === commitKey.value) receipt.claimed = false
  }, true)
  // Upload handles and previews are runtime-local. Receipts belong to the durable library.
  const taskTarget = computed(() => {
    const current = owner.availableStorageTarget('tasks')
    return current?.instanceId === instanceId ? current : undefined
  })
  const pendingCommit = computed(() => !!commitKey.value)
  const otherImportPending = computed(() => !pendingCommit.value && !!instanceId && pending.has(instanceId))

  function forgetCommit() {
    if (instanceId && pending.get(instanceId)?.key === commitKey.value) pending.delete(instanceId)
    commitKey.value = undefined
  }

  async function submit(target: StorageTarget, previewId: string, signal: AbortSignal) {
    const api = mediaService(owner.client, target)
    const key = crypto.randomUUID()
    commitKey.value = key
    pending.set(target.instanceId, { key, creatingSequence, claimed: true })
    try {
      const operation = await api.commit(previewId, key, signal)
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
    const api = mediaService(owner.client, taskTarget.value)
    const operation = await api.lookup('import', key, undefined, signal)
    if (operation.kind !== 'import') throw new TypeError('Unexpected import receipt')
    if (!signal.aborted) accepted(operation.operation_id)
  }

  return { pendingCommit, otherImportPending, taskTarget, creatingSequence, submit, lookup, forgetCommit }
}
