import { computed, reactive, shallowRef, watch } from 'vue'
import type { RequestTarget } from '@/api/types'
import { subscribeRuntimeEvents, type ChangeScope } from '@/host/runtimeEvents'
import { InvalidTargetError, type useRuntimeStatus } from './useRuntimeStatus'

type Storage = Extract<RequestTarget, { scope: 'storage' }>
type Owner = ReturnType<typeof useRuntimeStatus>
type EventApi = Parameters<typeof subscribeRuntimeEvents>[0]
export type ReadState<T> =
  | { phase: 'unavailable' }
  | { phase: 'loading' | 'stale'; data?: T }
  | { phase: 'ready'; data: T }
  | { phase: 'failed'; data?: T; error: unknown }

interface Consumer {
  scope: ChangeScope
  mediaType?: string
  refresh(): void
  reconcile(): void
  dispose(): void
}

export function useRuntimeSync(api: EventApi | undefined, owner: Owner) {
  // Count accepted hints, not server revisions. A write can finish after a newer hint.
  const changes = reactive<Record<ChangeScope, number>>({ equipment: 0, library: 0 })
  const consumers = new Set<Consumer>()
  const { offline } = owner
  const connectionEvent = shallowRef<'disconnected' | 'reconnected'>()
  let disposed = false

  function currentStorage() {
    if (offline.value || disposed) return
    try {
      return owner.storageTarget()
    } catch (error) {
      if (!(error instanceof InvalidTargetError)) throw error
    }
  }

  function checkIdentity() {
    // The owner publishes failures to state. Superseded reads have no UI effect.
    if (!offline.value && !disposed) void owner.refresh().catch(() => undefined)
  }

  function invalidateScope(scope: ChangeScope, mediaType?: 'image') {
    changes[scope]++
    for (const consumer of consumers)
      if (consumer.scope === scope && (!mediaType || !consumer.mediaType || consumer.mediaType === mediaType))
        consumer.refresh()
  }

  const unsubscribe = api && subscribeRuntimeEvents(api, {
    currentStorage,
    checkIdentity,
    changed: invalidateScope,
    disconnected() {
      owner.setOffline(true)
      connectionEvent.value = 'disconnected'
    },
    reconnected() {
      // A sidebar opened during an outage may miss the disconnect event.
      if (connectionEvent.value === 'reconnected' && !offline.value) return
      if (offline.value) owner.setOffline(false)
      else if (owner.state.value.phase !== 'ready') owner.invalidate()
      connectionEvent.value = 'reconnected'
      if (owner.state.value.phase !== 'ready') checkIdentity()
    },
  })

  const unwatch = watch(owner.state, state => {
    if (state.phase !== 'loading')
      for (const consumer of consumers) consumer.reconcile()
  }, { flush: 'sync' })

  function observe<T>(
    scope: ChangeScope,
    read: (target: Storage, signal: AbortSignal) => Promise<T>,
    options: { capability?: string; instanceId?: string; mediaType?: 'image' | 'sequence' | 'video' } = {},
  ) {
    if (disposed) throw new InvalidTargetError()
    const state = shallowRef<ReadState<T>>({ phase: 'unavailable' })
    let visible = false
    let target: Storage | undefined
    let activeReadController: AbortController | undefined
    let dirty = false
    let reusable = false

    function cancel() {
      const previous = activeReadController
      activeReadController = undefined
      dirty = false
      previous?.abort()
    }

    function refresh() {
      reusable = false
      if (!visible || !target || activeReadController) {
        if (activeReadController) dirty = true
        return
      }
      const controller = new AbortController()
      activeReadController = controller
      const bound = target
      const data = state.value.phase === 'unavailable' ? undefined : state.value.data
      state.value = { phase: 'loading', data }
      // Fold synchronous notifications into one read. During I/O keep one trailing read.
      queueMicrotask(async () => {
        if (activeReadController !== controller) return
        dirty = false
        try {
          const result = await read(bound, controller.signal)
          if (activeReadController === controller && !dirty && bound === currentStorage())
            state.value = { phase: 'ready', data: result }
        } catch (error) {
          if (activeReadController === controller && !dirty && bound === currentStorage())
            state.value = { phase: 'failed', data, error }
        } finally {
          if (activeReadController === controller) {
            activeReadController = undefined
            if (dirty) refresh()
          }
        }
      })
    }

    function accept(data: T) {
      if (!target || target !== currentStorage()) return
      cancel()
      state.value = { phase: 'ready', data }
    }

    function reconcile() {
      const next = currentStorage()
      const allowed = next && (!options.instanceId || next.instanceId === options.instanceId)
        && (!options.capability || owner.state.value.snapshot?.capabilities[options.capability]?.available)
      const available = allowed ? next : undefined
      if (available === target) return
      reusable = false
      cancel()
      target = available
      state.value = target ? { phase: 'stale' } : { phase: 'unavailable' }
      refresh()
    }

    function setVisible(value: boolean, reuseIfClean = false) {
      if (!consumers.has(consumer) || visible === value) return
      visible = value
      if (visible) {
        const last = state.value
        if (reuseIfClean && reusable && last.phase === 'stale' && last.data !== undefined)
          state.value = { phase: 'ready', data: last.data }
        else refresh()
      } else {
        reusable = state.value.phase === 'ready'
        cancel()
        if (state.value.phase !== 'unavailable')
          state.value = { phase: 'stale', data: state.value.data }
      }
    }

    const consumer: Consumer = {
      scope, mediaType: options.mediaType, refresh, reconcile,
      dispose() {
        consumers.delete(consumer)
        cancel()
        visible = false
        target = undefined
        state.value = { phase: 'unavailable' }
      },
    }
    consumers.add(consumer)
    reconcile()
    return { state: computed(() => state.value), setVisible, refresh, accept, dispose: consumer.dispose }
  }

  function dispose() {
    if (disposed) return
    disposed = true
    unsubscribe?.()
    unwatch()
    for (const consumer of consumers) consumer.dispose()
    owner.dispose()
  }

  return { observe, invalidateScope, checkIdentity, offline, connectionEvent, dispose, changeCount: (scope: ChangeScope) => changes[scope] }
}
