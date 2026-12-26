import { expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import { fetchRuntimeStatus } from '@/runtime/services/runtimeStatus'
import { comfyTransport } from '@/host/comfyApi'
import { statusExamples } from '../support/runtimeFixtures'

it('reads degraded status without cached target identities or a storage dependency', async () => {
  const fetchApi = vi.fn<(route: string, init?: RequestInit) => Promise<Response>>()
    .mockResolvedValue(Response.json(statusExamples.EX04))
  const client = createApiClient(comfyTransport({ fetchApi }))
  await expect(fetchRuntimeStatus(client)).resolves.toStrictEqual(statusExamples.EX04)
  expect(fetchApi).toHaveBeenCalledTimes(1)
  const [route, init] = fetchApi.mock.calls[0]
  expect(route).toBe('/astrophoto/v1/status')
  expect(init).toMatchObject({ method: 'GET', cache: 'no-store', timeoutMs: null, skipStatusRetry: true })
  expect(init?.body).toBeUndefined()
  const headers = new Headers(init?.headers)
  expect(headers.get('X-AstroPhoto-Local')).toBe('1')
  expect(headers.has('X-AstroPhoto-Runtime-ID')).toBe(false)
  expect(headers.has('X-AstroPhoto-Instance-ID')).toBe(false)
})

it('retains HTTP evidence when a successful response has an invalid identity', async () => {
  const client = createApiClient(async () => Response.json(
    { ...statusExamples.EX04, runtime_id: '' }, { headers: { 'X-Request-ID': 'req-001' } },
  ))
  await expect(fetchRuntimeStatus(client)).rejects.toMatchObject({
    kind: 'schema', status: 200, requestId: 'req-001',
  })
})

it('propagates access refusal instead of producing a degraded snapshot', async () => {
  const client = createApiClient(async () => Response.json({
    error: { code: 'UNAUTHORIZED_STORAGE_OPERATION' }, request_id: 'req-002',
  }, { status: 403 }))
  await expect(fetchRuntimeStatus(client)).rejects.toMatchObject({
    kind: 'http', status: 403, code: 'UNAUTHORIZED_STORAGE_OPERATION', requestId: 'req-002',
  })
})
