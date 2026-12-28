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

function matchesStorageRoute(route: string, template: string): boolean {
  const split = (value: string) => {
    const index = value.indexOf(' ')
    return index < 0 ? undefined : { method: value.slice(0, index), path: value.slice(index + 1) }
  }
  const actual = split(route)
  const expected = split(template)
  if (!actual || !expected || actual.method !== expected.method) return false
  const actualParts = actual.path.split('/')
  const expectedParts = expected.path.split('/')
  if (actualParts.length !== expectedParts.length) return false
  return expectedParts.every((part, index) => {
    const value = actualParts[index]
    if (!part.startsWith(':')) return part === value
    if (!value || value === '.' || value === '..') return false
    switch (part) {
      case ':id':
      case ':operation_id':
        return /^[1-9][0-9]*$/.test(value)
      case ':upload_uuid':
        return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value)
      case ':preview_id':
      case ':destination_id':
        return /^[A-Za-z0-9_-]{1,128}$/.test(value)
      default:
        return false
    }
  })
}

export function useRuntimeStatus(
  transport: Transport,
  storageRoutes: readonly string[] = [],
) {
  const current = shallowRef<QueryState>({ phase: 'idle' })
  let pending: { statusController: AbortController; promise: Promise<RuntimeStatus> } | undefined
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
    previous?.statusController.abort()
  }

  function createScopedClient(routes: readonly string[]) {
    const guard: RequestGuard = {
      check(method, path, target) {
        const route = method + ' ' + path.split('?', 1)[0]
        if (disposed) throw new InvalidTargetError()
        if (route === 'GET /status' && !target) return
        if (!target) throw new InvalidTargetError()
        if (route === 'GET /mcp' || route === 'POST /mcp/retry'
          || route === 'GET /resources/status' || route === 'POST /resources/release-idle'
          || route === 'GET /resources/details' || route === 'POST /resources/trace'
          || /^POST \/storage\/recovery\/(select|history|impact|restore|lookup|\d+\/cancel)$/.test(route)
          || /^GET \/storage\/recovery\/\d+$/.test(route)
          || route === 'POST /workflow/register' || route === 'POST /workflow/reply'
          || route === 'GET /software' || /^PUT \/software\/[^/]+\/(enabled|program)$/.test(route)
          || /^POST \/software\/[^/]+\/(detect|validate|products)$/.test(route)
          || route === 'GET /settings/environment' || route === 'PATCH /settings/environment') {
          if (target === runtime) return
        } else if (target === storage) {
          if (routes.some(template => matchesStorageRoute(route, template))) return
        }
        throw new InvalidTargetError()
      },
      rejected(target, code) {
        if (code === 'TARGET_INSTANCE_MISMATCH') invalidate()
        if (code === 'STORAGE_NOT_OPEN' && target.scope === 'storage') invalidate(true)
      },
    }
    return createApiClient(transport, guard)
  }
  const client = createScopedClient(storageRoutes)

  function publish(snapshot: RuntimeStatus) {
    const { runtime_id: runtimeId, storage: store } = snapshot
    if (snapshot.status === 'stopping') runtime = undefined
    else if (runtime?.runtimeId !== runtimeId)
      runtime = Object.freeze({ scope: 'runtime', runtimeId })

    if (!runtime || snapshot.status === 'starting' || store.status !== 'ready')
      storage = undefined
    else if (storage?.runtimeId !== runtimeId || storage.instanceId !== store.instance_id)
      storage = Object.freeze({ scope: 'storage', runtimeId, instanceId: store.instance_id })
    const previous = current.value.snapshot
    if (previous?.runtime_id === runtimeId && previous.preview && snapshot.preview && previous.preview.revision > snapshot.preview.revision)
      snapshot = { ...snapshot, preview: previous.preview }
    current.value = { phase: 'ready', snapshot }
  }

  function refresh(): Promise<RuntimeStatus> {
    if (disposed || offline.value) return Promise.reject(new InvalidTargetError())
    if (pending) return pending.promise
    const statusController = new AbortController()
    const promise = fetchRuntimeStatus(client, statusController.signal).then(snapshot => {
      if (pending?.statusController !== statusController) throw new InvalidTargetError()
      publish(snapshot)
      return snapshot
    }).catch((error: unknown) => {
      if (pending?.statusController === statusController) {
        runtime = undefined
        storage = undefined
        current.value = { phase: 'failed', error, snapshot: current.value.snapshot }
      }
      throw error
    }).finally(() => {
      if (pending?.statusController === statusController) pending = undefined
    })
    pending = { statusController, promise }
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
    applyPreview(preview: NonNullable<RuntimeStatus['preview']>) {
      const state = current.value
      if (state.phase === 'ready' && (state.snapshot.preview?.revision ?? -1) <= preview.revision)
        current.value = { ...state, snapshot: { ...state.snapshot, preview } }
    },
    state: computed(() => current.value), client, createScopedClient, refresh, runtimeTarget, storageTarget, availableStorageTarget,
    offline: computed(() => offline.value),
    setOffline(value: boolean) {
      if (value === offline.value) return
      offline.value = value
      if (value) invalidate()
    },
    invalidate: () => invalidate(), dispose,
  }
}
