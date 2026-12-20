import { expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import { nodeCatalog } from '@/host/nodeCatalog'
import { InvalidTargetError, useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { deferred, readyStatus } from '../support/runtimeFixtures'

const path = '/test/probe'
const routes = ['GET ' + path, 'PATCH ' + path, 'PUT ' + path]
const patch = { method: 'PATCH', body: { value: 'after', expected_version: 1 } } as const

async function setup() {
  const fetch = vi.fn<(route: string, init: RequestInit) => Promise<Response>>(async route =>
    Response.json(route.endsWith('/status') ? readyStatus() : {}))
  const owner = useRuntimeStatus(fetch, routes)
  await owner.refresh()
  return { ...owner, fetch, target: owner.storageTarget() }
}

function failure(code: string, status = 409) {
  return Response.json({ error: { code }, request_id: 'req-001' }, { status })
}

it('scopes headers by endpoint across JSON, upload, binary and native calls', async () => {
  const { client, fetch, runtimeTarget, target } = await setup()
  await client.json('/mcp', { target: runtimeTarget() })
  await client.json('/mcp/retry', { method: 'POST', body: {}, target: runtimeTarget() })
  await client.json(path, { target })
  await client.json(path, { ...patch, target })
  await client.upload(path, new File(['data'], 'file'), { target, parse: value => value })
  await client.binary(path, { target })
  await nodeCatalog(fetch, 'http://localhost/extensions/example/main.js')(new AbortController().signal)
  const local = ['1', null, null]
  const runtime = ['1', target.runtimeId, null]
  const storage = ['1', target.runtimeId, target.instanceId]
  expect(fetch.mock.calls.map(([, init]) => {
    const headers = new Headers(init.headers)
    return ['Local', 'Runtime-ID', 'Instance-ID'].map(key => headers.get('X-AstroPhoto-' + key))
  })).toEqual([local, runtime, runtime, storage, storage, storage, storage, [null, null, null]])
})

it('rejects missing, forged, mismatched and undeclared targets before sending', async () => {
  const { client, fetch, target, runtimeTarget } = await setup()
  for (const request of [
    client.json('/mcp'), client.json('/mcp', { target }), client.json(path),
    client.json(path, { target: runtimeTarget() }), client.json(path, { target: { ...target } }),
    client.json('/status', { target }), client.json('/unknown', { target }),
  ]) await expect(request).rejects.toThrow(InvalidTargetError)
  expect(fetch).toHaveBeenCalledTimes(1)
})

it('allows unbound discovery but rejects a target without a guard', async () => {
  const { fetch, target } = await setup()
  const display = createApiClient(fetch)
  await display.json('/status')
  expect(new Headers(fetch.mock.calls[1][1].headers).has('X-AstroPhoto-Runtime-ID')).toBe(false)
  await expect(display.json(path, { target })).rejects.toThrow(TypeError)
  expect(fetch).toHaveBeenCalledTimes(2)
})

it.each([
  { ...readyStatus(), runtime_id: 'restart' },
  { ...readyStatus(), storage: { status: 'ready', instance_id: 'another-library' } },
])('blocks a captured write to the same record after target replacement %j', async snapshot => {
  const { client, target, refresh, fetch } = await setup()
  fetch.mockResolvedValueOnce(Response.json(snapshot))
  await refresh()
  await expect(client.json(path, { ...patch, target })).rejects.toThrow(InvalidTargetError)
  expect(fetch).toHaveBeenCalledTimes(2)
})

it.each(['success', 'error'])('discards late %s before parsing without revoking the new target', async outcome => {
  const { client, target, refresh, fetch, storageTarget } = await setup()
  const late = deferred<Response>()
  fetch.mockReturnValueOnce(late.promise)
  const parse = vi.fn()
  const pending = client.json(path, { target, parse })
  fetch.mockResolvedValueOnce(Response.json({ ...readyStatus(), runtime_id: 'new' }))
  await refresh()
  late.resolve(outcome === 'error' ? failure('TARGET_INSTANCE_MISMATCH') : Response.json({}))
  await expect(pending).rejects.toThrow(InvalidTargetError)
  expect(parse).not.toHaveBeenCalled()
  expect(storageTarget().runtimeId).toBe('new')
})

it.each(['success', 'error'])('discards late parser %s across target generations', async outcome => {
  const { client, target, invalidate, refresh, storageTarget } = await setup()
  const started = deferred<void>()
  const late = deferred<string>()
  const pending = client.json(path, { target, parse: () => {
    started.resolve()
    return late.promise
  } })
  await started.promise
  invalidate()
  await refresh()
  if (outcome === 'error') late.reject(new Error('invalid'))
  else late.resolve('old')
  await expect(pending).rejects.toThrow(InvalidTargetError)
  expect(storageTarget()).not.toBe(target)
})

it.each([
  [409, 'REVISION_CONFLICT'], [403, 'UNAUTHORIZED_STORAGE_OPERATION'], [422, 'INVALID_REQUEST'],
] as const)('preserves targets for %i %s', async (status, code) => {
  const { client, target, fetch, storageTarget } = await setup()
  fetch.mockResolvedValueOnce(failure(code, status))
  await expect(client.json(path, { ...patch, target })).rejects.toMatchObject({ code, status })
  expect(storageTarget()).toBe(target)
})

it.each(['runtime', 'storage'])('revokes identities on a current %s mismatch', async scope => {
  const { client, target, fetch, runtimeTarget, storageTarget } = await setup()
  fetch.mockResolvedValueOnce(failure('TARGET_INSTANCE_MISMATCH'))
  const request = scope === 'runtime'
    ? client.json('/mcp', { target: runtimeTarget() })
    : client.json(path, { target })
  await expect(request).rejects.toMatchObject({ status: 409, requestId: 'req-001' })
  expect(runtimeTarget).toThrow(InvalidTargetError)
  expect(storageTarget).toThrow(InvalidTargetError)
})

it('keeps runtime access after storage closes', async () => {
  const { client, target, fetch, runtimeTarget, storageTarget, refresh } = await setup()
  const late = deferred<Response>()
  fetch.mockReturnValueOnce(late.promise)
  const pending = refresh()
  fetch.mockResolvedValueOnce(failure('STORAGE_NOT_OPEN', 503))
  await expect(client.json(path, { target })).rejects.toMatchObject({ status: 503 })
  late.resolve(Response.json(readyStatus()))
  await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  expect(storageTarget).toThrow(InvalidTargetError)
  await client.json('/mcp', { target: runtimeTarget() })
})

it('cannot reuse a captured write after a failed status check, even after recovery', async () => {
  const { client, target, fetch, refresh } = await setup()
  fetch.mockResolvedValueOnce(Response.json({}))
  await expect(refresh()).rejects.toMatchObject({ kind: 'schema' })
  await expect(client.json(path, { ...patch, target })).rejects.toThrow(InvalidTargetError)
  await refresh()
  await expect(client.json(path, { ...patch, target })).rejects.toThrow(InvalidTargetError)
  expect(fetch.mock.calls.every(([route]) => route.endsWith('/status'))).toBe(true)
})

it('does not replay a write with an unknown outcome', async () => {
  const { client, target, fetch, refresh } = await setup()
  fetch.mockRejectedValueOnce(new Error('lost response'))
  await expect(client.json(path, { ...patch, target })).rejects.toMatchObject({ kind: 'network' })
  await refresh()
  expect(fetch.mock.calls.filter(([, init]) => init.method === 'PATCH')).toHaveLength(1)
})
