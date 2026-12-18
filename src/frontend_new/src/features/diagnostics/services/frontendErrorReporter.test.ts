import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import type { Transport } from '@/api/types'
import { createFailureReporter } from './frontendErrorReporter'

describe('createFailureReporter', () => {
  it.each([
    ['/equipment/00000000-0000-4000-8000-000000000001/deletion-impact', '/equipment'],
    ['/equipment/00000000-0000-4000-8000-000000000001/private', undefined],
    ['/equipment/private', undefined],
  ])('only reports recognized collection paths for %s', async (path, operation) => {
    const transport = vi.fn<Transport>(async () => new Response(null, { status: 204 }))
    await createFailureReporter(transport)(path, new ApiError({ kind: 'network', code: 'network' }), null)
    expect(JSON.parse(String(transport.mock.calls[0][1].body)).operation).toBe(operation)
  })

  it('reports the equipment collection without the device ID or private query', async () => {
    const transport = vi.fn<Transport>(async () => new Response(null, { status: 204 }))
    const report = createFailureReporter(transport)
    await report('/equipment/00000000-0000-4000-8000-000000000001?q=private', new ApiError({
      kind: 'schema', code: 'schema',
    }), null)
    expect(JSON.parse(String(transport.mock.calls[0][1].body))).toEqual({
      area: 'app', operation: '/equipment', kind: 'response_decode_error', failure_detail: 'invalid_schema',
    })
  })

  it('omits an unlisted path and a non-UUID request ID from the first report', async () => {
    const transport = vi.fn<Transport>(async () => new Response(null, { status: 204 }))
    const report = createFailureReporter(transport)
    await report('/equipment/private.fit', new ApiError({
      kind: 'schema',
      code: 'schema',
      requestId: 'private-device-name',
    }), null)
    expect(transport).toHaveBeenCalledOnce()
    const [route, init] = transport.mock.calls[0]
    expect(route).toBe('/astrophoto/v1/diagnostics/frontend-errors')
    expect(JSON.parse(String(init.body))).toEqual({
      area: 'app',
      kind: 'response_decode_error',
      failure_detail: 'invalid_schema',
    })
  })

  it('sends only allowlisted evidence on the first request with private data', async () => {
    const transport = vi.fn<Transport>(async () => new Response(null, { status: 204 }))
    const report = createFailureReporter(transport)
    await report('/status?path=private.fit', new ApiError({
      kind: 'schema',
      code: 'schema',
      cause: new Error('sensitive'),
      details: { path: 'private.fit' },
    }), null)
    const [path, init] = transport.mock.calls[0]
    expect(path).toBe('/astrophoto/v1/diagnostics/frontend-errors')
    expect(init.method).toBe('POST')
    expect(JSON.parse(String(init.body))).toEqual({
      area: 'app',
      operation: '/status',
      kind: 'response_decode_error',
      failure_detail: 'invalid_schema',
    })
  })

  it('limits identical failures for five seconds without suppressing distinct failures', async () => {
    const transport = vi.fn<Transport>(async () => new Response(null, { status: 204 }))
    const report = createFailureReporter(transport)
    const timeout = new ApiError({ kind: 'timeout', code: 'timeout' })
    const clock = vi.spyOn(Date, 'now').mockReturnValue(10000)
    try {
      await report('/status', timeout, 1000)
      clock.mockReturnValue(14999)
      await report('/status?refresh=1', timeout, 1000)
      expect(transport).toHaveBeenCalledOnce()
      await report('/status', new ApiError({ kind: 'network', code: 'network' }), null)
      await report('/storage', timeout, 1000)
      expect(transport).toHaveBeenCalledTimes(3)
      clock.mockReturnValue(15000)
      await report('/status', timeout, 1000)
      expect(transport).toHaveBeenCalledTimes(4)
    } finally {
      clock.mockRestore()
    }
  })
})
