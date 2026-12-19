import { computed, shallowReactive, toRaw } from 'vue'
import { knownRejection } from '@/api/errors'
import { mediaService } from '@/api/media/mediaService'
import type { OperationDetail } from '@/api/media/mediaTypes'
import type { AssetDetail, AssetFile, Owner, StorageTarget, Sync } from '../model/types'

interface FileRequest {
  instanceId: string
  assetId: number
  frameId?: number
  name: string
  kind: 'delete' | 'delete_frame' | 'repair' | 'export'
  key: string
  operationId?: number
  status?: OperationDetail['status']
  busy: boolean
  failed?: boolean
}

// The sidebar owns the runtime. Keep request IDs across detail remounts, never paths or tokens.
const byOwner = new WeakMap<Owner, Map<string, FileRequest>>()

export function useAssetFileReceipts(owner: Owner, sync: Sync) {
  const runtime = toRaw(owner)
  const records = byOwner.get(runtime) ?? shallowReactive(new Map<string, FileRequest>())
  byOwner.set(runtime, records)
  const visible = computed(() => {
    const target = owner.availableStorageTarget('tasks')
    return target ? [...records.values()].filter(request => request.instanceId === target.instanceId) : []
  })

  function begin(target: StorageTarget, asset: AssetDetail, kind: FileRequest['kind'], frame?: AssetFile) {
    const request: FileRequest = {
      instanceId: target.instanceId, assetId: asset.id, frameId: frame?.file_id,
      name: frame?.name ?? asset.name, kind, key: crypto.randomUUID(), busy: true,
    }
    records.set(request.key, request)
    return request
  }

  function finish(request: FileRequest, pendingId?: number) {
    if (pendingId) records.set(request.key, { ...request, operationId: pendingId, busy: false })
    else records.delete(request.key)
  }

  async function verify(request: FileRequest) {
    const target = owner.availableStorageTarget('tasks')
    if (target?.instanceId !== request.instanceId || records.get(request.key) !== request || request.busy) return
    records.set(request.key, { ...request, busy: true })
    try {
      const api = mediaService(owner.client, target)
      const operation = request.operationId
        ? await api.operation(request.operationId)
        : await api.lookup(request.kind, request.key)
      if (operation.kind !== request.kind || (request.operationId && operation.operation_id !== request.operationId))
        throw new TypeError('Operation does not match request')
      if (owner.availableStorageTarget('tasks') !== target) {
        records.set(request.key, request)
        return
      }
      if (['completed', 'failed', 'partial', 'blocked', 'cancelled'].includes(operation.status)) {
        records.delete(request.key)
        if (operation.status === 'completed' && request.kind !== 'export') sync.invalidateScope('library')
      } else {
        records.set(request.key, {
          ...request, operationId: operation.operation_id, status: operation.status, busy: false, failed: false,
        })
      }
      return operation
    } catch {
      records.set(request.key, { ...request, busy: false, failed: true })
    }
  }

  async function recover(request: FileRequest, cause: unknown) {
    if (knownRejection(cause)) {
      finish(request)
      return
    }
    const pending = { ...request, busy: false }
    records.set(request.key, pending)
    return verify(pending)
  }

  return { visible, begin, finish, verify, recover }
}
