import { expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import { deferred } from '../../../tests/support/runtimeFixtures'
import { useDraftGuard } from './useDraftGuard'

function setup() {
  const target = { scope: 'storage' as const, instanceId: 'A', runtimeId: 'first' }
  const original = { target, id: 1, version: 1 }
  const latest: { value?: typeof original } = { value: original }
  const guard = useDraftGuard<{ value: string }>(original, () => latest.value)
  return { guard, latest, original, draft: { value: 'edited' }, send: vi.fn(async () => undefined) }
}

it('blocks concurrent saves while waiting for the original receipt', async () => {
  const { guard, draft, send } = setup()
  const sent = deferred<void>()
  const pending = guard.submit(draft, () => sent.promise)
  expect(await guard.submit(draft, send)).toBe(false)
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
  expect(guard.receipt.value).toMatchObject({ kind: 'unknown', submitted: { value: 'edited' } })
  expect(await guard.submit(draft, send)).toBe(false)
  expect(send).toHaveBeenCalledOnce()
})
