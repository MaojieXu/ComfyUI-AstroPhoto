import { computed, shallowRef, toRaw } from 'vue'
import { ApiError, knownRejection } from '@/api/errors'
import type { RequestTarget } from '@/api/types'

type Storage = Extract<RequestTarget, { scope: 'storage' }>
interface Revision {
  target: Storage
  id: number
  version: number
}

export type Receipt<T> =
  | { kind: 'idle' | 'confirmed' | 'pending' }
  | { kind: 'rejected'; error: unknown }
  | { kind: 'unknown'; submitted: T; error: unknown }

// Return the same revision object until a new detail read succeeds, or undefined while unavailable.
export function useDraftGuard<T>(original: Revision, current: () => Revision | undefined) {
  const { id, version, target } = original
  let authorized = target
  const receipt = shallowRef<Receipt<T>>({ kind: 'idle' })

  function sameRecord(latest: Revision | undefined): latest is Revision {
    return !!latest && latest.target.instanceId === target.instanceId && latest.id === id
  }

  function matches(latest: Revision | undefined) {
    return sameRecord(latest) && latest.target === authorized && latest.version === version
  }

  function busy() {
    return receipt.value.kind === 'pending'
  }

  function resume() {
    const latest = current()
    if (busy() || receipt.value.kind === 'unknown' || !sameRecord(latest) || latest.version !== version)
      return false
    authorized = latest.target
    return true
  }

  async function submit(input: T, send: (revision: Revision, submitted: T) => Promise<unknown>) {
    const last = receipt.value
    if (last.kind === 'rejected' && last.error instanceof ApiError && last.error.code === 'REVISION_CONFLICT')
      return false
    if (busy() || last.kind === 'unknown' || last.kind === 'confirmed'
      || !matches(current())) return false
    const submitted = structuredClone(toRaw(input))
    const bound = authorized
    receipt.value = { kind: 'pending' }
    try {
      await send({ id, version, target: bound }, submitted)
      receipt.value = { kind: 'confirmed' }
      return true
    } catch (error) {
      receipt.value = knownRejection(error)
        ? { kind: 'rejected', error }
        : { kind: 'unknown', submitted, error }
      return false
    }
  }

  return {
    receipt: computed(() => receipt.value),
    resume, submit,
  }
}
