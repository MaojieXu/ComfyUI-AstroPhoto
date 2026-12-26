import { expect, it, vi } from 'vitest'
import { deferred, readyStatus, statusExamples } from '../../../tests/support/runtimeFixtures'
import { InvalidTargetError, useRuntimeStatus } from './useRuntimeStatus'

it('shares one read and preserves target identity across ordinary refreshes', async () => {
  const fetch = vi.fn(async () => Response.json(readyStatus()))
  const owner = useRuntimeStatus(fetch)
  expect(owner.storageTarget).toThrow(InvalidTargetError)
  expect(owner.runtimeTarget).toThrow(InvalidTargetError)
  const first = owner.refresh()
  expect(owner.state.value.phase).toBe('loading')
  expect(owner.refresh()).toBe(first)
  await first
  expect(fetch).toHaveBeenCalledTimes(1)
  const target = owner.storageTarget()
  await owner.refresh()
  expect(owner.storageTarget()).toBe(target)
  owner.invalidate()
  expect(owner.state.value.phase).toBe('stale')
  await owner.refresh()
  expect(owner.storageTarget()).not.toBe(target)
})

it.each([statusExamples.EX02, statusExamples.EX03, statusExamples.EX04])(
  'allows runtime access without a usable library: %j', async snapshot => {
    const owner = useRuntimeStatus(async () => Response.json(snapshot))
    await owner.refresh()
    expect(owner.runtimeTarget().runtimeId).toBe(snapshot.runtime_id)
    expect(owner.storageTarget).toThrow(InvalidTargetError)
  },
)

it('keeps storage and independent capabilities available when MCP fails', async () => {
  const capabilities = { equipment: { available: true }, equipment_setups: { available: false } }
  const owner = useRuntimeStatus(async () => Response.json({ ...statusExamples.EX09, capabilities }))
  await owner.refresh()
  expect(owner.storageTarget().instanceId).toBe(readyStatus().storage.instance_id)
  expect(owner.state.value.snapshot?.capabilities).toEqual(capabilities)
})

it('revokes both targets on status failure and allows a fresh attempt', async () => {
  const fetch = vi.fn(async () => Response.json(readyStatus()))
  const owner = useRuntimeStatus(fetch)
  await owner.refresh()
  const old = owner.runtimeTarget()
  fetch.mockRejectedValueOnce(new Error('offline'))
  await expect(owner.refresh()).rejects.toMatchObject({ kind: 'network' })
  expect(owner.state.value).toMatchObject({ phase: 'failed', snapshot: readyStatus() })
  expect(owner.runtimeTarget).toThrow(InvalidTargetError)
  expect(owner.storageTarget).toThrow(InvalidTargetError)
  await owner.refresh()
  expect(owner.runtimeTarget()).not.toBe(old)
})

it('an obsolete completion cannot clear a newer in-flight read', async () => {
  const first = deferred<Response>()
  const next = deferred<Response>()
  const fetch = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(next.promise)
  const owner = useRuntimeStatus(fetch)
  const obsolete = owner.refresh()
  owner.invalidate()
  const latest = owner.refresh()
  first.resolve(Response.json(readyStatus()))
  await expect(obsolete).rejects.toMatchObject({ name: 'AbortError' })
  expect(owner.refresh()).toBe(latest)
  next.resolve(Response.json({ ...readyStatus(), runtime_id: 'new' }))
  await latest
  expect(owner.runtimeTarget().runtimeId).toBe('new')
})

it('ignores late failures after a replacement and prevents reads after disposal', async () => {
  const late = deferred<Response>()
  const fetch = vi.fn(async () => Response.json(readyStatus())).mockReturnValueOnce(late.promise)
  const owner = useRuntimeStatus(fetch)
  const obsolete = owner.refresh()
  owner.invalidate()
  await owner.refresh()
  late.reject(new Error('late'))
  await expect(obsolete).rejects.toMatchObject({ name: 'AbortError' })
  expect(owner.state.value.phase).toBe('ready')
  owner.dispose()
  await expect(owner.refresh()).rejects.toThrow(InvalidTargetError)
  expect(owner.storageTarget).toThrow(InvalidTargetError)
  expect(fetch).toHaveBeenCalledTimes(2)
})

it('revokes prior targets when stopping', async () => {
  const fetch = vi.fn(async () => Response.json(readyStatus()))
  const owner = useRuntimeStatus(fetch)
  await owner.refresh()
  fetch.mockResolvedValueOnce(Response.json({ ...readyStatus(), status: 'stopping' }))
  await owner.refresh()
  expect(owner.runtimeTarget).toThrow(InvalidTargetError)
  expect(owner.storageTarget).toThrow(InvalidTargetError)
})

it('matches explicit storage route templates for numeric, upload, preview and operation IDs', async () => {
  const transport = vi.fn(async (path: string) => Response.json(path.endsWith('/status') ? readyStatus() : { ok: true }))
  const owner = useRuntimeStatus(transport, [
    'GET /assets/:id/files/:id',
    'PUT /asset-uploads/:upload_uuid',
    'GET /asset-imports/preview/:preview_id',
    'POST /storage/operations/:operation_id/cancel',
  ])
  await owner.refresh()
  const target = owner.storageTarget()
  const restricted = owner.createScopedClient(['GET /assets'])
  await expect(restricted.json('/assets/12/files/6', { target })).rejects.toThrow(InvalidTargetError)
  await expect(owner.client.json('/assets', { target })).rejects.toThrow(InvalidTargetError)
  await owner.client.json('/assets/12/files/6', { target })
  await owner.client.upload('/asset-uploads/123e4567-e89b-42d3-a456-426614174000', new File(['x'], 'a.fit'), { target, parse: value => value })
  await owner.client.json('/asset-imports/preview/p-1', { target })
  await owner.client.json('/storage/operations/19/cancel', { target, method: 'POST', body: {} })
  await expect(owner.client.json('/asset-imports/preview/p%2F1', { target })).rejects.toThrow(InvalidTargetError)
  await expect(owner.client.upload('/asset-uploads/not-a-uuid', new File(['x'], 'a.fit'), { target, parse: value => value }))
    .rejects.toThrow(InvalidTargetError)
  await expect(owner.client.json('/assets/12/files/../6', { target })).rejects.toThrow(InvalidTargetError)
  expect(transport).toHaveBeenCalledTimes(5)
})
