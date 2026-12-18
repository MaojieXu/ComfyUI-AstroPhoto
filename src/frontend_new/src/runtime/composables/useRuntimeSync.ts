import { computed, shallowRef, watch } from 'vue'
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
  refresh(): void
  reconcile(): void
  dispose(): void
}

export function useRuntimeSync(api: EventApi, owner: Owner) {
  const consumers = new Set<Consumer>()
  const { offline } = owner
  let sawConnectionEvent = false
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

  const unsubscribe = subscribeRuntimeEvents(api, {
    currentStorage,
    checkIdentity,
    changed(scope) {
      for (const consumer of consumers)
        if (consumer.scope === scope) consumer.refresh()
    },
    disconnected() {
      sawConnectionEvent = true
      owner.setOffline(true)
    },
    reconnected() {
      // A sidebar opened during an outage may miss the disconnect event.
      if (sawConnectionEvent && !offline.value) return
      sawConnectionEvent = true
      if (offline.value) owner.setOffline(false)
      else {
        if (owner.state.value.phase === 'ready') return
        owner.invalidate()
      }
      checkIdentity()
    },
  })

  const unwatch = watch(owner.state, state => {
    if (state.phase !== 'loading')
      for (const consumer of consumers) consumer.reconcile()
  }, { flush: 'sync' })

  function observe<T>(
    scope: ChangeScope,
    read: (target: Storage, signal: AbortSignal) => Promise<T>,
    options: { capability?: string; instanceId?: string } = {},
  ) {
    if (disposed) throw new InvalidTargetError()
    const state = shallowRef<ReadState<T>>({ phase: 'unavailable' })
    let visible = false
    let target: Storage | undefined
    let running: AbortController | undefined
    let dirty = false

    function cancel() {
      const previous = running
      running = undefined
      dirty = false
      previous?.abort()
    }

    function refresh() {
      if (!visible || !target || running) {
        if (running) dirty = true
        return
      }
      const controller = new AbortController()
      running = controller
      const bound = target
      const data = state.value.phase === 'unavailable' ? undefined : state.value.data
      state.value = { phase: 'loading', data }
      // Fold synchronous notifications into one read. During I/O keep one trailing read.
      queueMicrotask(async () => {
        if (running !== controller) return
        dirty = false
        try {
          const result = await read(bound, controller.signal)
          if (running === controller && !dirty && bound === currentStorage())
            state.value = { phase: 'ready', data: result }
        } catch (error) {
          if (running === controller && !dirty && bound === currentStorage())
            state.value = { phase: 'failed', data, error }
        } finally {
          if (running === controller) {
            running = undefined
            if (dirty) refresh()
          }
        }
      })
    }

    function reconcile() {
      const next = currentStorage()
      const allowed = next && (!options.instanceId || next.instanceId === options.instanceId)
        && (!options.capability || owner.state.value.snapshot?.capabilities[options.capability]?.available)
      const available = allowed ? next : undefined
      if (available === target) return
      cancel()
      target = available
      state.value = target ? { phase: 'stale' } : { phase: 'unavailable' }
      refresh()
    }

    function setVisible(value: boolean) {
      if (!consumers.has(consumer) || visible === value) return
      visible = value
      if (visible) refresh()
      else {
        cancel()
        if (state.value.phase !== 'unavailable')
          state.value = { phase: 'stale', data: state.value.data }
      }
    }

    const consumer: Consumer = {
      scope, refresh, reconcile,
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
    return { state: computed(() => state.value), setVisible, refresh, dispose: consumer.dispose }
  }

  function dispose() {
    if (disposed) return
    disposed = true
    unsubscribe()
    unwatch()
    for (const consumer of consumers) consumer.dispose()
    owner.dispose()
  }

  return { observe, checkIdentity, offline, dispose }
}
