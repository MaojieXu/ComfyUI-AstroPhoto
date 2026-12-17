import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApiClient } from './client'
import type { Transport } from './types'

afterEach(() => vi.useRealTimers())

describe('transport', () => {
  it.each(['https://example.org', '//example.org', '/..', '/%2e%2e/status', '/foo/../bar', '/a\\b'])(
    'rejects invalid path %s before sending local headers', async path => {
      const transport = vi.fn<Transport>()
      await expect(createApiClient(transport).json(path)).rejects.toThrow(TypeError)
      expect(transport).not.toHaveBeenCalled()
    })

  it('skips cancelled requests and releases timers after a caller abort', async () => {
    vi.useFakeTimers()
    const transport = vi.fn<Transport>((_, { signal }) => new Promise((_, reject) => {
      signal!.addEventListener('abort', () => reject(signal!.reason), { once: true })
    }))
    const report = vi.fn()
    const client = createApiClient(transport, report)
    await expect(client.json('/status', { signal: AbortSignal.abort() })).rejects.toMatchObject({ name: 'AbortError' })
    expect(transport).not.toHaveBeenCalled()
    const controller = new AbortController()
    const pending = client.json('/status', { signal: controller.signal })
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
    expect(report).not.toHaveBeenCalled()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('distinguishes a deadline from explicit cancellation while waiting for headers', async () => {
    vi.useFakeTimers()
    const client = createApiClient((_, { signal }) => new Promise((_, reject) => {
      signal!.addEventListener('abort', () => reject(signal!.reason), { once: true })
    }))
    const pending = client.json('/status')
    vi.advanceTimersByTime(10_000)
    await expect(pending).rejects.toMatchObject({ kind: 'timeout' })
    expect(vi.getTimerCount()).toBe(0)
  })

  it.each(['timeout', 'cancel'])('handles %s while consuming the response body', async action => {
    vi.useFakeTimers()
    const caller = new AbortController()
    const report = vi.fn()
    const client = createApiClient(async (_, { signal }) => new Response(new ReadableStream({
      start(controller) {
        signal!.addEventListener('abort', () => controller.error(signal!.reason), { once: true })
      },
    }), { headers: { 'X-Request-ID': 'body' } }), report)
    const pending = client.json('/status', { timeoutMs: 25, signal: caller.signal })
    await Promise.resolve()
    if (action === 'cancel') {
      caller.abort()
      await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
      expect(report).not.toHaveBeenCalled()
    } else {
      vi.advanceTimersByTime(25)
      await expect(pending).rejects.toMatchObject({ kind: 'timeout', status: 200, requestId: 'body' })
    }
    expect(vi.getTimerCount()).toBe(0)
  })

  it.each(['cancel', 'timeout'])('preserves the first abort reason when %s wins a race', async first => {
    vi.useFakeTimers()
    const caller = new AbortController()
    const report = vi.fn()
    let finish!: (response: Response) => void
    const client = createApiClient(() => new Promise(resolve => { finish = resolve }), report)
    const pending = client.json('/status', { signal: caller.signal, timeoutMs: 25 })
    if (first === 'cancel') caller.abort()
    vi.advanceTimersByTime(25)
    if (first === 'timeout') caller.abort()
    finish(Response.json('late'))
    if (first === 'cancel') {
      await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
      expect(report).not.toHaveBeenCalled()
    } else {
      await expect(pending).rejects.toMatchObject({ kind: 'timeout' })
      expect(report).toHaveBeenCalledOnce()
    }
  })

  it.each(['success', 'cancel', 'reject'])('ends the network deadline before delayed parser %s', async outcome => {
    vi.useFakeTimers()
    const caller = new AbortController()
    const report = vi.fn()
    const client = createApiClient(async () => Response.json('body', {
      headers: { 'X-Request-ID': 'parsed' },
    }), report)
    let start!: () => void
    const started = new Promise<void>(resolve => { start = resolve })
    let finish!: () => void
    const parsing = new Promise<void>(resolve => { finish = resolve })
    const pending = client.json('/status', {
      signal: caller.signal,
      timeoutMs: 25,
      parse: async value => {
        start()
        await parsing
        if (outcome === 'reject') throw new TypeError('Invalid status')
        return String(value)
      },
    })
    await started
    vi.advanceTimersByTime(100)
    if (outcome === 'cancel') {
      caller.abort()
      await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
      finish()
      expect(report).not.toHaveBeenCalled()
    } else {
      finish()
      if (outcome === 'success') await expect(pending).resolves.toBe('body')
      else await expect(pending).rejects.toMatchObject({ kind: 'schema', status: 200, requestId: 'parsed' })
    }
  })

  it('allows unbounded uploads and clears the timer after successful requests', async () => {
    vi.useFakeTimers()
    const client = createApiClient(async () => Response.json('ok'))
    const pending = client.upload('/upload', new File([], 'test'), { parse: String })
    expect(vi.getTimerCount()).toBe(0)
    await pending
    await client.json('/status')
    expect(vi.getTimerCount()).toBe(0)
  })
})
