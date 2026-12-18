import { describe, expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import { createFailureReporter } from '@/features/diagnostics/services/frontendErrorReporter'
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

  it('preserves the original status error when reporting fails', async () => {
    const id = '12345678-1234-1234-1234-123456789abc'
    const transport = vi.fn<Transport>(async path => {
      if (path.includes('/diagnostics/')) return new Response(null, { status: 503 })
      return Response.json({}, { headers: { 'X-Request-ID': id } })
    })
    const log = vi.spyOn(console, 'error').mockImplementation(() => {})
    try {
      const client = createApiClient(transport, createFailureReporter(transport))
      await expect(fetchRuntimeStatus(client)).rejects.toMatchObject({ kind: 'schema', requestId: id })
      await vi.waitFor(() => expect(log).toHaveBeenCalledOnce())
      const reports = transport.mock.calls.filter(([route]) => route.endsWith('/diagnostics/frontend-errors'))
      expect(reports).toHaveLength(1)
      expect(JSON.parse(String(reports[0][1].body))).toEqual({
        kind: 'response_decode_error', area: 'app', operation: '/status', failure_detail: 'invalid_schema',
        http_status: 200, request_id: id,
      })
    } finally {
      log.mockRestore()
    }
  })

  it('never reports a failed diagnostic call recursively', async () => {
    const report = vi.fn()
    const client = createApiClient(async () => { throw new TypeError('Offline') }, report)
    await expect(client.json('/diagnostics/frontend-errors', { method: 'POST' }))
      .rejects.toMatchObject({ kind: 'network' })
    expect(report).not.toHaveBeenCalled()
  })
})
