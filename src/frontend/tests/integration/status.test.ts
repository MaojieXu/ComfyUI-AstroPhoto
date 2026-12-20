import { describe, expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import { fetchRuntimeStatus } from '@/runtime/services/runtimeStatus'
import { comfyTransport } from '@/host/comfyApi'
import type { Transport } from '@/api/types'

describe('fetchRuntimeStatus', () => {
  it('uses host routing and leaves the request deadline to the client', async () => {
    const fetchApi = vi.fn(async () => Response.json({
      runtime_id: 'runtime', mcp: { status: 'running' }, status: 'degraded',
      storage: { status: 'ready', instance_id: 'library' },
      capabilities: { equipment: { available: true }, equipment_setups: { available: false } },
    }))
    const client = createApiClient(comfyTransport({ fetchApi }))
    expect(await fetchRuntimeStatus(client)).toMatchObject({
      status: 'degraded', storage: { status: 'ready' },
      capabilities: { equipment: { available: true }, equipment_setups: { available: false } },
    })
    expect(fetchApi).toHaveBeenCalledWith('/astrophoto/v1/status', expect.objectContaining({
      cache: 'no-store', timeoutMs: null, skipStatusRetry: true,
    }))
  })

  it('keeps the request ID when the status payload is invalid', async () => {
    const transport = vi.fn<Transport>(async () => Response.json({}, { headers: { 'X-Request-ID': 'req' } }))
    await expect(fetchRuntimeStatus(createApiClient(transport))).rejects.toMatchObject({ kind: 'schema', requestId: 'req' })
    expect(transport).toHaveBeenCalledOnce()
  })
})
