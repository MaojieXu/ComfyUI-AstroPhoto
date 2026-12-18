import { expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import { deferred } from '../../../tests/support/runtimeFixtures'
import { useDraftGuard } from './useDraftGuard'

function setup() {
  const target = { scope: 'storage' as const, instanceId: 'A', runtimeId: 'first' }
  const original = { target, id: 'one', version: 1 }
  const latest: { value?: typeof original } = { value: original }
  const guard = useDraftGuard<{ value: string }>(original, () => latest.value)
  return { guard, latest, original, draft: { value: 'edited' }, send: vi.fn(async () => undefined) }
}

it.each([true, false, null])('honors the current leave decision %s and blocks duplicate prompts', async decision => {
  const { guard } = setup()
  const answer = deferred<boolean | null>()
  const confirm = vi.fn(() => answer.promise)
  const first = guard.canLeave(true, confirm)
  expect(await guard.canLeave(true, confirm)).toBe(false)
  expect(confirm).toHaveBeenCalledOnce()
  answer.resolve(decision)
  expect(await first).toBe(decision === true)
  expect(await guard.canLeave(false, confirm)).toBe(true)
  expect(confirm).toHaveBeenCalledOnce()
})

it('an obsolete prompt cannot release the next view or discard newer input', async () => {
  const { guard, send, draft } = setup()
  const old = deferred<boolean>()
  const next = deferred<boolean>()
  const first = guard.canLeave(true, () => old.promise)
  guard.invalidateConfirmation()
  const second = guard.canLeave(true, () => next.promise)
  old.resolve(true)
  expect(await first).toBe(false)
  expect(await guard.submit(draft, send)).toBe(false)
  next.resolve(true)
  expect(await second).toBe(true)
  expect(send).not.toHaveBeenCalled()
})

it.each(['deleted', 'revision', 'resource', 'generation'])('invalidates a confirmation after %s changes', async reason => {
  const { guard, original, latest, draft, send } = setup()
  const leaving = guard.canLeave(true, async () => true)
  if (reason === 'deleted') latest.value = undefined
  if (reason === 'revision') latest.value = { ...original, version: 2 }
  if (reason === 'resource') latest.value = { ...original, id: 'other' }
  if (reason === 'generation') latest.value = { ...original, target: { ...original.target } }
  expect(await leaving).toBe(false)
  expect(await guard.submit(draft, send)).toBe(false)
  expect(send).not.toHaveBeenCalled()
  expect(guard.receipt.value.kind).toBe('idle')
})

it('blocks concurrent saves and leave while waiting for the original receipt', async () => {
  const { guard, draft, send } = setup()
  const sent = deferred<void>()
  const pending = guard.submit(draft, () => sent.promise)
  expect(await guard.submit(draft, send)).toBe(false)
  expect(await guard.canLeave(false, async () => true)).toBe(false)
  sent.resolve()
  expect(await pending).toBe(true)
  expect(guard.receipt.value.kind).toBe('confirmed')
  expect(await guard.submit(draft, send)).toBe(false)
  expect(send).not.toHaveBeenCalled()
})

it.each([403, 409, 422])('distinguishes HTTP %i refusal from an uncertain write', async status => {
  const { guard, draft, send } = setup()
  const error = new ApiError({ kind: 'http', status, code: status === 409 ? 'REVISION_CONFLICT' : 'denied' })
  send.mockRejectedValueOnce(error)
  expect(await guard.submit(draft, send)).toBe(false)
  expect(guard.receipt.value).toEqual({ kind: 'rejected', error })
  if (status === 409) expect(await guard.submit(draft, send)).toBe(false)
  expect(send).toHaveBeenCalledOnce()
})

it.each([
  new ApiError({ kind: 'timeout', code: 'timeout' }),
  new ApiError({ kind: 'http', status: 408, code: 'timeout' }),
  new ApiError({ kind: 'http', status: 500, code: 'failure' }),
  new ApiError({ kind: 'decode', code: 'json' }),
  new DOMException('Cancelled', 'AbortError'),
])('retains an independent snapshot after a lost receipt %s', async error => {
  const { guard, send, draft, latest } = setup()
  send.mockRejectedValueOnce(error)
  await guard.submit(draft, send)
  draft.value = 'later'
  latest.value = undefined
  expect(guard.compareReadback(() => true)).toBe('unverified')
  expect(guard.receipt.value).toMatchObject({ kind: 'unknown', submitted: { value: 'edited' } })
  expect(await guard.submit(draft, send)).toBe(false)
  expect(send).toHaveBeenCalledOnce()
})
