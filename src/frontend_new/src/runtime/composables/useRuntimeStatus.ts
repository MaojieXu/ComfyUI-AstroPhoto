import { computed, shallowRef } from 'vue'
import { createApiClient } from '@/api/client'
import type { RequestGuard, RequestTarget, Transport } from '@/api/types'
import { fetchRuntimeStatus, type RuntimeStatus } from '../services/runtimeStatus'

export type QueryState =
  | { phase: 'idle' | 'loading' | 'stale'; snapshot?: RuntimeStatus }
  | { phase: 'ready'; snapshot: RuntimeStatus }
  | { phase: 'failed'; error: unknown; snapshot?: RuntimeStatus }

export class InvalidTargetError extends Error {
  constructor() {
    super('Request target is unavailable or expired')
  }
}

export function useRuntimeStatus(
  transport: Transport,
  storageRoutes: readonly string[] = [],
) {
  const current = shallowRef<QueryState>({ phase: 'idle' })
  let pending: { controller: AbortController; promise: Promise<RuntimeStatus> } | undefined
  let disposed = false
  const offline = shallowRef(false)
  // Frozen object identity is the target generation, independent of the status request.
  let runtime: Extract<RequestTarget, { scope: 'runtime' }> | undefined
  let storage: Extract<RequestTarget, { scope: 'storage' }> | undefined

  function invalidate(storageOnly = false) {
    const previous = pending
    pending = undefined
    if (!storageOnly) runtime = undefined
    storage = undefined
    current.value = { phase: 'stale', snapshot: current.value.snapshot }
    previous?.controller.abort()
  }

  const guard: RequestGuard = {
    check(method, path, target) {
      const route = method + ' ' + path.split('?', 1)[0]
      if (disposed) throw new InvalidTargetError()
      if (route === 'GET /status' && !target) return
      if (!target) throw new InvalidTargetError()
      if (route === 'GET /mcp' || route === 'POST /mcp/retry') {
        if (target === runtime) return
      } else if (target === storage && !route.includes(':id')) {
        const pattern = route.replace(/\/[1-9][0-9]*(?=\/|$)/, '/:id')
        if (storageRoutes.includes(route) || storageRoutes.includes(pattern)) return
      }
      throw new InvalidTargetError()
    },
    rejected(target, code) {
      if (code === 'TARGET_INSTANCE_MISMATCH') invalidate()
      if (code === 'STORAGE_NOT_OPEN' && target.scope === 'storage') invalidate(true)
    },
  }
  const client = createApiClient(transport, guard)

  function publish(snapshot: RuntimeStatus) {
    const { runtime_id: runtimeId, storage: store } = snapshot
    if (snapshot.status === 'stopping') runtime = undefined
    else if (runtime?.runtimeId !== runtimeId)
      runtime = Object.freeze({ scope: 'runtime', runtimeId })

    if (!runtime || snapshot.status === 'starting' || store.status !== 'ready')
      storage = undefined
    else if (storage?.runtimeId !== runtimeId || storage.instanceId !== store.instance_id)
      storage = Object.freeze({ scope: 'storage', runtimeId, instanceId: store.instance_id })
    current.value = { phase: 'ready', snapshot }
  }

  function refresh(): Promise<RuntimeStatus> {
    if (disposed || offline.value) return Promise.reject(new InvalidTargetError())
    if (pending) return pending.promise
    const controller = new AbortController()
    const promise = fetchRuntimeStatus(client, controller.signal).then(snapshot => {
      if (pending?.controller !== controller) throw new InvalidTargetError()
      publish(snapshot)
      return snapshot
    }).catch((error: unknown) => {
      if (pending?.controller === controller) {
        runtime = undefined
        storage = undefined
        current.value = { phase: 'failed', error, snapshot: current.value.snapshot }
      }
      throw error
    }).finally(() => {
      if (pending?.controller === controller) pending = undefined
    })
    pending = { controller, promise }
    current.value = { phase: 'loading', snapshot: current.value.snapshot }
    return promise
  }

  function runtimeTarget() {
    if (!runtime) throw new InvalidTargetError()
    return runtime
  }

  function availableStorageTarget(capability: string) {
    const state = current.value
    if (offline.value || state.phase !== 'ready' || !state.snapshot.capabilities[capability]?.available) return
    return storage
  }

  function storageTarget() {
    if (!storage) throw new InvalidTargetError()
    return storage
  }

  function dispose() {
    disposed = true
    invalidate()
  }

  return {
    state: computed(() => current.value), client, refresh, runtimeTarget, storageTarget, availableStorageTarget,
    offline: computed(() => offline.value),
    setOffline(value: boolean) {
      if (value === offline.value) return
      offline.value = value
      if (value) invalidate()
    },
    invalidate: () => invalidate(), dispose,
  }
}
