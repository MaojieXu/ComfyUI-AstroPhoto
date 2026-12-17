import { describe, expect, expectTypeOf, it, vi } from 'vitest'
import { createApiClient } from './client'
import type { Transport } from './types'

describe('createApiClient', () => {
  it('sends a local GET with explicit cache and task options and infers the parsed result', async () => {
    const transport = vi.fn<Transport>().mockResolvedValue(Response.json(5))
    const client = createApiClient(transport)
    const result = await client.json('/storage/operations?page=2', {
      cache: 'no-store', background: 'tasks', parse: value => Number(value),
    })
    expectTypeOf(result).toEqualTypeOf<number>()
    expect(result).toBe(5)
    const [path, init] = transport.mock.calls[0]
    expect(path).toBe('/astrophoto/v1/storage/operations?page=2')
    expect(init).toMatchObject({ method: 'GET', cache: 'no-store', redirect: 'error' })
    expect(Object.fromEntries(new Headers(init.headers))).toEqual({
      'x-astrophoto-local': '1', 'x-astrophoto-background': 'tasks',
    })
    expect(init.body).toBeUndefined()
  })

  it('sends a DELETE body and accepts an empty 204', async () => {
    const method = 'DELETE'
    const transport = vi.fn<Transport>().mockResolvedValue(new Response(null, { status: 204 }))
    const result = await createApiClient(transport).json('/equipment/1', { method, body: { token: 'abc' } })
    expectTypeOf(result).toBeUnknown()
    expect(result).toBeNull()
    const init = transport.mock.calls[0][1]
    expect(init).toMatchObject({ method, body: '{"token":"abc"}' })
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/json')
  })

  it('keeps serialization errors separate from network failures', async () => {
    const transport = vi.fn<Transport>()
    const report = vi.fn()
    await expect(createApiClient(transport, report).json('/equipment', {
      method: 'POST', body: { id: 1n },
    })).rejects.toThrow(TypeError)
    expect(transport).not.toHaveBeenCalled()
    expect(report).not.toHaveBeenCalled()
  })

  it('does not replay a write after a connection failure', async () => {
    const cause = new TypeError('Offline')
    const transport = vi.fn<Transport>().mockRejectedValue(cause)
    await expect(createApiClient(transport).json('/equipment', { method: 'POST', body: {} }))
      .rejects.toMatchObject({ kind: 'network', cause })
    expect(transport).toHaveBeenCalledOnce()
  })

  it('preserves response evidence for malformed JSON and invalid data', async () => {
    const headers = { 'X-Request-ID': 'req' }
    const transport = vi.fn<Transport>()
      .mockResolvedValueOnce(new Response('{', { headers }))
      .mockResolvedValueOnce(Response.json({}, { headers }))
    const client = createApiClient(transport)
    const evidence = { requestId: 'req', status: 200 }
    await expect(client.json('/status')).rejects.toMatchObject({ ...evidence, kind: 'decode', code: 'json' })
    const cause = new TypeError('Invalid status')
    await expect(client.json('/status', { parse() { throw cause } }))
      .rejects.toMatchObject({ ...evidence, kind: 'schema', cause })
  })

  it('preserves schema evidence when an asynchronous parser rejects', async () => {
    const cause = new TypeError('Invalid response')
    const client = createApiClient(async () => Response.json({}, {
      headers: { 'X-Request-ID': 'async' },
    }))
    await expect(client.json('/status', { parse: async () => { throw cause } }))
      .rejects.toMatchObject({ kind: 'schema', status: 200, requestId: 'async', cause })
  })

  it('passes the original file to the transport and parses its receipt', async () => {
    const file = new File(['sample'], 'frame.fits')
    const transport = vi.fn<Transport>().mockResolvedValue(Response.json('uploaded'))
    expect(await createApiClient(transport).upload('/upload', file, { parse: String })).toBe('uploaded')
    const init = transport.mock.calls[0][1]
    expect(init.method).toBe('PUT')
    expect(init.body).toBe(file)
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/octet-stream')
  })

  it('returns a blob and its download metadata', async () => {
    const response = new Response('log', { headers: { 'Content-Disposition': 'attachment' } })
    const { blob, headers } = await createApiClient(async () => response).binary('/diagnostics/session-log')
    expect(await blob.text()).toBe('log')
    expect(headers.get('Content-Disposition')).toBe('attachment')
  })

  it('keeps the request ID when the download stream fails', async () => {
    const response = new Response(new ReadableStream({
      start(controller) { controller.error(new Error('Read failed')) },
    }), { headers: { 'X-Request-ID': 'download' } })
    await expect(createApiClient(async () => response).binary('/download'))
      .rejects.toMatchObject({ kind: 'decode', code: 'binary', requestId: 'download' })
  })

  it('uses the same HTTP error contract for JSON, uploads and downloads', async () => {
    const client = createApiClient(async () => Response.json({ error: { code: 'DENIED' } }, { status: 403 }))
    const denied = { kind: 'http', status: 403, code: 'DENIED' }
    await expect(client.json('/asset')).rejects.toMatchObject(denied)
    await expect(client.upload('/asset', new File([], 'a'), { parse: String })).rejects.toMatchObject(denied)
    await expect(client.binary('/asset')).rejects.toMatchObject(denied)
  })
})
