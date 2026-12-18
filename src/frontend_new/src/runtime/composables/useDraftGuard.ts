import { computed, shallowRef, toRaw } from 'vue'
import { ApiError, knownRejection } from '@/api/errors'
import type { RequestTarget } from '@/api/types'

type Storage = Extract<RequestTarget, { scope: 'storage' }>
interface Revision {
  target: Storage
  id: string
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
  let generation = 0
  let previousRead: object | undefined
  const asking = shallowRef(false)
  const receipt = shallowRef<Receipt<T>>({ kind: 'idle' })

  function sameRecord(latest: Revision | undefined): latest is Revision {
    return !!latest && latest.target.instanceId === target.instanceId && latest.id === id
  }

  function matches(latest: Revision | undefined) {
    return sameRecord(latest) && latest.target === authorized && latest.version === version
  }

  function busy() {
    return asking.value || receipt.value.kind === 'pending'
  }

  function resume() {
    const latest = current()
    if (busy() || receipt.value.kind === 'unknown' || !sameRecord(latest) || latest.version !== version)
      return false
    authorized = latest.target
    invalidateConfirmation()
    return true
  }

  // Call when the input changes or the view detaches, without losing a pending write.
  function invalidateConfirmation() {
    generation++
    asking.value = false
  }

  async function canLeave(dirty: boolean, confirm: () => Promise<boolean | null>) {
    if (busy()) return false
    if (!dirty && receipt.value.kind !== 'unknown') return true
    const before = current()
    if (!sameRecord(before)) return false
    const token = ++generation
    asking.value = true
    try {
      if (!await confirm() || token !== generation) return false
      const after = current()
      return sameRecord(after) && before.target === after.target && before.version === after.version
    } finally {
      if (token === generation) asking.value = false
    }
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
      previousRead = current()
      receipt.value = knownRejection(error)
        ? { kind: 'rejected', error }
        : { kind: 'unknown', submitted, error }
      return false
    }
  }

  // A matching read describes the record, not which request produced it.
  function compareReadback(equals: (submitted: T) => boolean) {
    const latest = current()
    const result = receipt.value
    if (result.kind !== 'unknown' || !sameRecord(latest) || latest === previousRead) return 'unverified'
    return latest.version > version && equals(result.submitted) ? 'matches' : 'different'
  }

  return {
    receipt: computed(() => receipt.value),
    canLeave, invalidateConfirmation, resume, submit, compareReadback,
  }
}
