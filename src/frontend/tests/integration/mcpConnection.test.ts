import { expect, it, vi } from 'vitest'
import { useMcpDetails } from '@/features/mcp/composables/useMcpDetails'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { deferred, readyStatus, RuntimeEventApi, statusExamples } from '../support/runtimeFixtures'

const running = {
  status: 'running', transport: 'streamable_http', url: 'http://127.0.0.1:8766/mcp',
  recent_clients: [{ name: 'Codex', active: true, last_seen: new Date().toISOString() }], error: null,
}
const failed = {
  ...running, status: 'failed', url: null, recent_clients: [], error: { code: 'PORT_IN_USE', port: 8765 },
}

async function setup(initial: unknown = readyStatus()) {
  const status = vi.fn(async () => Response.json(initial))
  const details = vi.fn(async () => Response.json(running))
  const retry = vi.fn(async () => Response.json(readyStatus()))
  const calls: [string, RequestInit][] = []
  const owner = useRuntimeStatus(async (route, init) => {
    calls.push([route, init])
    if (route.endsWith('/status')) return status()
    if (route.endsWith('/retry')) return retry()
    return details()
  })
  await owner.refresh()
  const view = useMcpDetails(owner)
  const wait = () => vi.waitFor(() => expect(view.state.value.loading).toBe(false))
  return { status, details, retry, calls, owner, view, wait }
}

it('reads activity without storage, drops old data before refresh and releases the subscription', async () => {
  const { view, wait, details, calls, owner } = await setup(statusExamples.EX03)
  view.open()
  view.open()
  await wait()
  expect(view.state.value.details?.recent_clients).toEqual(running.recent_clients)
  expect(calls[1][1]).toMatchObject({ method: 'GET', cache: 'no-store' })
  const headers = new Headers(calls[1][1].headers)
  expect(headers.get('X-AstroPhoto-Local')).toBe('1')
  expect(headers.get('X-AstroPhoto-Runtime-ID')).toBe(readyStatus().runtime_id)
  expect(headers.has('X-AstroPhoto-Instance-ID')).toBe(false)
  details.mockResolvedValueOnce(Response.json({ ...running, recent_clients: [] }))
  const refreshed = view.refresh()
  expect(view.state.value.details).toBeUndefined()
  await refreshed
  expect(view.state.value.details?.recent_clients).toEqual([])
  view.close()
  owner.invalidate()
  await owner.refresh()
  expect(details).toHaveBeenCalledTimes(2)
  expect(view.state.value.details).toBeUndefined()
})

it('rejects a stale snapshot after disconnect and reads only the new listener', async () => {
  const { view, wait, owner, status, details, calls } = await setup()
  const late = deferred<Response>()
  details.mockReturnValueOnce(late.promise)
  view.open()
  owner.invalidate()
  expect(calls[1][1].signal?.aborted).toBe(true)
  expect(view.state.value.details).toBeUndefined()
  status.mockResolvedValueOnce(Response.json({ ...readyStatus(), runtime_id: 'replacement' }))
  await owner.refresh()
  await wait()
  late.resolve(Response.json({ ...running, url: 'http://127.0.0.1:8765/mcp' }))
  await new Promise(resolve => setTimeout(resolve, 0))
  expect(view.state.value.details?.url).toBe(running.url)
  expect(new Headers(calls.at(-1)?.[1].headers).get('X-AstroPhoto-Runtime-ID')).toBe('replacement')
  view.close()
})

it('rechecks only once on a contradictory snapshot', async () => {
  const { view, wait, details, status } = await setup()
  details.mockImplementation(async () => Response.json(failed))
  view.open()
  await wait()
  expect(view.state.value.failure).toBeInstanceOf(Error)
  expect(view.state.value.details).toBeUndefined()
  expect(status).toHaveBeenCalledTimes(2)
  expect(details).toHaveBeenCalledTimes(2)
  view.close()
})

it('does not revive an address after a failure or start a listener on a failed GET', async () => {
  const { view, wait, details, retry } = await setup()
  view.open()
  await wait()
  expect(view.state.value.details?.url).toBe(running.url)
  details.mockResolvedValueOnce(Response.json({ ...running, url: running.url + '\n' }))
  await view.refresh()
  expect(view.state.value.failure).toMatchObject({ kind: 'schema' })
  expect(view.state.value.details).toBeUndefined()
  await view.retry()
  expect(retry).not.toHaveBeenCalled()
  view.close()
})

it('waits for an older status request without cancelling it and refreshes after one POST', async () => {
  const { view, wait, status, retry, calls, owner, details } = await setup(statusExamples.EX09)
  details.mockResolvedValueOnce(Response.json(failed))
  view.open()
  await wait()
  const old = deferred<Response>()
  status.mockReturnValueOnce(old.promise).mockResolvedValueOnce(Response.json(readyStatus()))
  const other = owner.refresh()
  const pending = view.retry()
  await view.retry()
  expect(retry).toHaveBeenCalledOnce()
  expect(view.state.value.details).toBeUndefined()
  old.resolve(Response.json(statusExamples.EX09))
  await expect(other).resolves.toEqual(statusExamples.EX09)
  await pending
  const posts = calls.filter(([, init]) => init.method === 'POST')
  expect(posts).toHaveLength(1)
  const [route, post] = posts[0]
  expect(route).toBe('/astrophoto/v1/mcp/retry')
  expect(post).toMatchObject({ method: 'POST', body: '{}' })
  expect(new Headers(post.headers).has('X-AstroPhoto-Instance-ID')).toBe(false)
  expect(view.state.value.details?.url).toBe(running.url)
  view.close()
})

it('treats a 200 failed retry as failed and only offers the current details', async () => {
  const { view, wait, details, retry } = await setup(statusExamples.EX09)
  details.mockImplementation(async () => Response.json(failed))
  retry.mockResolvedValueOnce(Response.json(statusExamples.EX09))
  view.open()
  await wait()
  await view.retry()
  expect(view.state.value.details).toMatchObject({ status: 'failed', url: null, error: failed.error })
  expect(details).toHaveBeenCalledTimes(2)
  view.close()
})

it('keeps a pending POST single across closing and reopening', async () => {
  const { view, wait, status, retry, details } = await setup(statusExamples.EX09)
  details.mockResolvedValueOnce(Response.json(failed))
  status.mockResolvedValueOnce(Response.json(readyStatus()))
  const delayed = deferred<Response>()
  retry.mockReturnValueOnce(delayed.promise)
  view.open()
  await wait()
  const pending = view.retry()
  view.close()
  view.open()
  await view.retry()
  delayed.resolve(Response.json(readyStatus()))
  await pending
  expect(retry).toHaveBeenCalledOnce()
  expect(view.state.value.details?.url).toBe(running.url)
  view.close()
})

it('checks the current status after a timeout without replaying the POST', async () => {
  const { view, wait, status, retry, details, calls } = await setup(statusExamples.EX09)
  details.mockResolvedValueOnce(Response.json(failed))
  status.mockResolvedValueOnce(Response.json(readyStatus()))
  view.open()
  await wait()
  vi.useFakeTimers()
  try {
    retry.mockImplementationOnce(() => new Promise<Response>((_, reject) => {
      const signal = calls.at(-1)?.[1].signal
      signal?.addEventListener('abort', () => reject(signal.reason), { once: true })
    }))
    const pending = view.retry()
    await vi.advanceTimersByTimeAsync(10_000)
    await pending
    expect(retry).toHaveBeenCalledOnce()
    expect(view.state.value.details?.url).toBe(running.url)
    expect(status).toHaveBeenCalledTimes(2)
  } finally {
    vi.useRealTimers()
    view.close()
  }
})

it('rejects a retry receipt from another runtime', async () => {
  const { view, wait, details, retry } = await setup(statusExamples.EX09)
  details.mockResolvedValueOnce(Response.json(failed))
  retry.mockResolvedValueOnce(Response.json({ ...readyStatus(), runtime_id: 'foreign' }))
  view.open()
  await wait()
  await view.retry()
  expect(view.state.value.failure).toMatchObject({ kind: 'schema' })
  expect(view.state.value.details).toBeUndefined()
  view.close()
})

it('rediscovers the runtime after a 409 and only repeats the read on a fresh target', async () => {
  const { view, details, owner, status } = await setup()
  status.mockResolvedValueOnce(Response.json({ ...readyStatus(), runtime_id: 'new' }))
  details.mockResolvedValueOnce(Response.json({ error: { code: 'TARGET_INSTANCE_MISMATCH' } }, { status: 409 }))
  view.open()
  await vi.waitFor(() => expect(view.state.value.details?.url).toBe(running.url))
  expect(owner.runtimeTarget().runtimeId).toBe('new')
  expect(details).toHaveBeenCalledTimes(2)
  view.close()
})

it('stops after a repeated identity conflict', async () => {
  const { view, details, status, owner } = await setup()
  details.mockImplementation(async () => Response.json({ error: { code: 'TARGET_INSTANCE_MISMATCH' } }, { status: 409 }))
  view.open()
  await vi.waitFor(() => expect(view.state.value.failure).toMatchObject({ status: 409 }))
  expect(owner.state.value.phase).toBe('stale')
  expect(view.state.value.details).toBeUndefined()
  expect(status).toHaveBeenCalledTimes(2)
  expect(details).toHaveBeenCalledTimes(2)
  view.close()
})

it('keeps retry permission failures separate from listener failures', async () => {
  const { view, wait, details, retry } = await setup(statusExamples.EX09)
  details.mockResolvedValueOnce(Response.json(failed))
  retry.mockResolvedValueOnce(Response.json({ error: { code: 'UNAUTHORIZED_STORAGE_OPERATION' } }, { status: 403 }))
  view.open()
  await wait()
  await view.retry()
  expect(view.state.value.failure).toMatchObject({ kind: 'http', status: 403 })
  expect(view.state.value.details).toBeUndefined()
  expect(retry).toHaveBeenCalledOnce()
  view.close()
})

it.each([403, 422])('does not retry HTTP %i or expose an old address', async code => {
  const { view, wait, details, retry } = await setup()
  details.mockResolvedValueOnce(Response.json({ error: { code: 'INVALID_REQUEST' } }, { status: code }))
  view.open()
  await wait()
  expect(view.state.value.failure).toMatchObject({ kind: 'http', status: code })
  expect(view.state.value.details).toBeUndefined()
  expect(retry).not.toHaveBeenCalled()
  view.close()
})

it('rechecks activity on the same runtime after an offline query', async () => {
  const { owner, view, wait, details, status } = await setup()
  const events = new RuntimeEventApi()
  const sync = useRuntimeSync(events, owner)
  try {
    view.open()
    await wait()
    expect(view.state.value.details?.recent_clients[0].active).toBe(true)
    events.dispatchEvent(new Event('reconnecting'))
    await view.query()
    expect(status).toHaveBeenCalledOnce()
    expect(view.state.value.details).toBeUndefined()
    expect(() => owner.runtimeTarget()).toThrow()
    details.mockResolvedValueOnce(Response.json({ ...running, recent_clients: [] }))
    events.dispatchEvent(new Event('reconnected'))
    await vi.waitFor(() => expect(view.state.value.details?.recent_clients).toEqual([]))
    expect(details).toHaveBeenCalledTimes(2)
    expect(status).toHaveBeenCalledTimes(2)
  } finally {
    view.close()
    sync.dispose()
  }
})
