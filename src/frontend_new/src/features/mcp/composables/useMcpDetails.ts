import { computed, shallowRef, watch } from 'vue'
import { ApiError } from '@/api/errors'
import { InvalidTargetError, type useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { readMcpDetails, retryMcp } from '../services/mcpConnection'

type Owner = ReturnType<typeof useRuntimeStatus>
type Details = Awaited<ReturnType<typeof readMcpDetails>>
type Target = ReturnType<Owner['runtimeTarget']>

export function useMcpDetails(owner: Owner) {
  const details = shallowRef<Details>()
  const failure = shallowRef<unknown>()
  const loading = shallowRef(false)
  const retrying = shallowRef(false)
  let read: AbortController | undefined
  let active: Target | undefined
  let unwatch: (() => void) | undefined
  let recovering = false
  let pendingActivity = false

  async function recoverTarget(error: unknown) {
    if (!unwatch || active || !(error instanceof ApiError) || error.code !== 'TARGET_INSTANCE_MISMATCH') return
    if (recovering) {
      failure.value = error
      return
    }
    recovering = true
    const subscription = unwatch
    try {
      await owner.refresh()
    } catch (cause) {
      if (unwatch === subscription && !active) failure.value = cause
    }
  }

  function clear() {
    read?.abort()
    read = undefined
    details.value = undefined
    failure.value = undefined
    loading.value = false
  }

  function activityChanged() {
    if (!unwatch || !active || retrying.value) return
    if (read) pendingActivity = true
    else void refresh(true)
  }

  async function refresh(quiet = false) {
    pendingActivity = false
    if (!quiet) clear()
    const target = active
    if (!unwatch || retrying.value || !target) return
    const controller = new AbortController()
    read = controller
    loading.value = !quiet
    try {
      let result = await readMcpDetails(owner.client, target, controller.signal)
      if (controller.signal.aborted) return
      if (owner.state.value.phase === 'loading') await owner.refresh()
      if (controller.signal.aborted) return
      if (result.status !== owner.state.value.snapshot?.mcp.status) {
        await owner.refresh()
        if (controller.signal.aborted) return
        result = await readMcpDetails(owner.client, target, controller.signal)
        if (controller.signal.aborted) return
        if (result.status !== owner.state.value.snapshot?.mcp.status)
          throw new Error('MCP summary and details disagree')
      }
      recovering = false
      failure.value = undefined
      details.value = result
    } catch (error) {
      if (!controller.signal.aborted) {
        details.value = undefined
        failure.value = error
      } else await recoverTarget(error)
    } finally {
      if (read === controller) {
        read = undefined
        loading.value = false
        if (pendingActivity) activityChanged()
      }
    }
  }

  function reconcile() {
    let next: Target | undefined
    try {
      next = owner.runtimeTarget()
    } catch (error) {
      if (!(error instanceof InvalidTargetError)) throw error
    }
    if (active !== next) {
      active = next
      void refresh()
    } else if (details.value && details.value.status !== owner.state.value.snapshot?.mcp.status) {
      void refresh()
    }
  }

  function open() {
    if (unwatch) return
    unwatch = watch(owner.state, reconcile, { flush: 'sync' })
    reconcile()
    if (!active && owner.state.value.phase === 'idle') void query()
  }

  async function query() {
    if (!unwatch || owner.offline.value || retrying.value) return
    recovering = false
    if (active) return refresh()
    const subscription = unwatch
    clear()
    try {
      await owner.refresh()
    } catch (error) {
      if (subscription === unwatch) failure.value = error
    }
  }

  function close() {
    unwatch?.()
    unwatch = undefined
    active = undefined
    recovering = false
    clear()
  }

  async function retry() {
    const target = active
    if (!unwatch || retrying.value || details.value?.status !== 'failed') return
    const subscription = unwatch
    clear()
    retrying.value = true
    let reload = false
    try {
      try {
        if (target) await retryMcp(owner.client, target)
      } catch (error) {
        if (!(error instanceof ApiError && error.kind === 'timeout')) throw error
      }
      // A read begun before POST must settle before requesting a new summary.
      if (owner.state.value.phase === 'loading') await owner.refresh()
      if (owner.runtimeTarget() !== target) return
      // Neither a 200 receipt nor a timeout proves readiness. Reconcile with the live listener.
      await owner.refresh()
      reload = true
    } catch (error) {
      if (active === target && subscription === unwatch) failure.value = error
      else await recoverTarget(error)
    } finally {
      retrying.value = false
      if (active && (reload || active !== target || subscription !== unwatch)) await refresh()
    }
  }

  return {
    state: computed(() => ({
      details: details.value, failure: failure.value, loading: loading.value, retrying: retrying.value,
    })),
    open, close, refresh, query, retry, activityChanged,
  }
}
