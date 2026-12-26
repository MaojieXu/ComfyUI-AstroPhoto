import { computed, shallowReactive, toRaw, watch, type Ref } from 'vue'
import { knownRejection } from '@/api/errors'
import { createMediaService } from '@/api/media/mediaService'
import type { OperationDetailResponse } from '@/api/media/mediaTypes'
import type { AssetDetail, AssetFile, Owner, StorageTarget, Sync } from '../model/types'

interface FileRequest {
  instanceId: string
  assetId: number
  frameId?: number
  name: string
  operationKind: 'delete' | 'delete_frame' | 'repair'
  key: string
  operationId?: number
  operationStatus?: OperationDetailResponse['status']
  busy: boolean
  failed?: boolean
}

// The sidebar owns the runtime. Keep request IDs across detail remounts, never paths or tokens.
const byOwner = new WeakMap<Owner, Map<string, FileRequest>>()

export function useAssetFileReceipts(owner: Owner, sync: Sync) {
  const runtime = toRaw(owner)
  const requestsByKey = byOwner.get(runtime) ?? shallowReactive(new Map<string, FileRequest>())
  byOwner.set(runtime, requestsByKey)
  const visibleRequests = computed(() => {
    const taskTarget = owner.availableStorageTarget('tasks')
    return taskTarget ? [...requestsByKey.values()].filter(fileRequest => fileRequest.instanceId === taskTarget.instanceId) : []
  })

  function begin(storageTarget: StorageTarget, asset: AssetDetail, operationKind: FileRequest['operationKind'], frame?: AssetFile, key: string = crypto.randomUUID()) {
    const fileRequest: FileRequest = {
      instanceId: storageTarget.instanceId, assetId: asset.id, frameId: frame?.file_id,
      name: frame?.name ?? asset.name, operationKind, key, busy: true,
    }
    requestsByKey.set(fileRequest.key, fileRequest)
    return fileRequest
  }

  function finish(fileRequest: FileRequest, pendingId?: number) {
    if (pendingId) requestsByKey.set(fileRequest.key, { ...fileRequest, operationId: pendingId, busy: false })
    else requestsByKey.delete(fileRequest.key)
  }

  async function verify(fileRequest: FileRequest) {
    const taskTarget = owner.availableStorageTarget('tasks')
    if (taskTarget?.instanceId !== fileRequest.instanceId || requestsByKey.get(fileRequest.key) !== fileRequest || fileRequest.busy) return
    requestsByKey.set(fileRequest.key, { ...fileRequest, busy: true })
    try {
      const mediaApi = createMediaService(owner.client, taskTarget)
      const operation = fileRequest.operationId
        ? await mediaApi.getOperation(fileRequest.operationId)
        : await mediaApi.lookup(fileRequest.operationKind, fileRequest.key)
      if (operation.kind !== fileRequest.operationKind || (fileRequest.operationId && operation.operation_id !== fileRequest.operationId)
        || (operation.resource_id != null && operation.resource_id !== fileRequest.assetId)
        || (fileRequest.frameId && fileRequest.operationKind === 'delete_frame' && operation.result?.file_id != null && operation.result.file_id !== fileRequest.frameId))
        throw new TypeError('Operation does not match request')
      if (owner.availableStorageTarget('tasks') !== taskTarget) {
        requestsByKey.set(fileRequest.key, fileRequest)
        return
      }
      if (['completed', 'failed', 'partial', 'blocked', 'cancelled'].includes(operation.status)) {
        requestsByKey.delete(fileRequest.key)
        if (operation.status === 'completed') sync.invalidateScope('library')
      } else {
        requestsByKey.set(fileRequest.key, {
          ...fileRequest, operationId: operation.operation_id, operationStatus: operation.status, busy: false,
          failed: operation.status === 'unconfirmed' || operation.status === 'paused',
        })
      }
      return operation
    } catch {
      requestsByKey.set(fileRequest.key, { ...fileRequest, busy: false, failed: true })
    }
  }

  async function recover(fileRequest: FileRequest, cause: unknown) {
    if (knownRejection(cause)) {
      finish(fileRequest)
      return
    }
    const pending = { ...fileRequest, busy: false }
    requestsByKey.set(fileRequest.key, pending)
    return verify(pending)
  }

  // Only the visible library follows receipts. Detail and frame components can
  // disappear as soon as the server announces a change, before the POST returns.
  function watchPendingReceipts(active: Ref<boolean>, check: (fileRequest: FileRequest) => Promise<void>) {
    watch([visibleRequests, active], ([requests, enabled], _, cleanup) => {
      if (!enabled) return
      const pendingRequests = requests.filter(fileRequest => fileRequest.operationId && !fileRequest.busy && !fileRequest.failed)
      if (!pendingRequests.length) return
      const timer = setTimeout(() => {
        for (const fileRequest of pendingRequests) void check(fileRequest)
      }, pendingRequests.some(fileRequest => !fileRequest.operationStatus) ? 0 : 1000)
      cleanup(() => clearTimeout(timer))
    }, { immediate: true })
  }

  return { visibleRequests, begin, finish, verify, recover, watchPendingReceipts }
}
