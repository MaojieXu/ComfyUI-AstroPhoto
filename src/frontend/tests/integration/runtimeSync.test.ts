import { expect, it, vi } from 'vitest'
import { InvalidTargetError, useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { deferred, readyStatus, resourceChange, RuntimeEventApi } from '../support/runtimeFixtures'

const path = '/test/probe'
async function mount(api = new RuntimeEventApi()) {
  const requests: string[] = []
  const signals: AbortSignal[] = []
  const status = vi.fn(async () => Response.json(readyStatus()))
  const probe = vi.fn(async () => Response.json({ value: 'before', row_version: 1 }))
  const owner = useRuntimeStatus((route, init) => {
    requests.push(init.method + ' ' + route)
    if (init.signal) signals.push(init.signal)
    return route.endsWith('/status') ? status() : probe()
  }, ['GET ' + path, 'PATCH ' + path])
  const sync = useRuntimeSync(api, owner)
  await owner.refresh()
  const read = (target: ReturnType<typeof owner.storageTarget>, signal: AbortSignal) =>
    owner.client.json(path, { target, signal })
  const list = sync.observe('equipment', read)
  list.setVisible(true)
  await vi.waitFor(() => expect(list.state.value.phase).toBe('ready'))
  return { api, status, probe, owner, sync, read, list, requests, signals }
}

it('rereads the visible list and open detail, without writing or loading an unavailable capability', async () => {
  const { api, probe, owner, sync, read, list, requests } = await mount()
  const detail = sync.observe('equipment', read, { instanceId: owner.storageTarget().instanceId })
  const missing = sync.observe('equipment', read, { capability: 'equipment_setups' })
  detail.setVisible(true)
  missing.setVisible(true)
  await vi.waitFor(() => expect(detail.state.value.phase).toBe('ready'))
  probe.mockImplementation(async () => Response.json({ value: 'after', row_version: 2 }))
  api.change()
  await vi.waitFor(() => {
    expect(list.state.value).toMatchObject({ phase: 'ready', data: { value: 'after', row_version: 2 } })
    expect(detail.state.value).toEqual(list.state.value)
  })
  expect(missing.state.value.phase).toBe('unavailable')
  expect(probe).toHaveBeenCalledTimes(4)
  detail.dispose()
  api.change()
  await vi.waitFor(() => expect(probe).toHaveBeenCalledTimes(5))
  expect(requests.every(requestLine => requestLine.startsWith('GET '))).toBe(true)
  sync.dispose()
})

it.each(['failed', 'pending', 'ready'])('handles a first unpaired reconnect after %s discovery', async phase => {
  const events = new RuntimeEventApi()
  const late = deferred<Response>()
  const status = vi.fn(async () => Response.json(readyStatus()))
  if (phase === 'pending') status.mockReturnValueOnce(late.promise)
  if (phase === 'failed') status.mockRejectedValueOnce(new Error('unreachable'))
  const owner = useRuntimeStatus(status)
  const sync = useRuntimeSync(events, owner)
  try {
    const initial = owner.refresh().catch(() => undefined)
    if (phase !== 'pending') await initial
    events.dispatchEvent(new Event('reconnected'))
    events.dispatchEvent(new Event('reconnected'))
    late.resolve(Response.json({ ...readyStatus(), runtime_id: 'obsolete' }))
    await initial
    await vi.waitFor(() => expect(owner.state.value.phase).toBe('ready'))
    expect(owner.runtimeTarget().runtimeId).toBe(readyStatus().runtime_id)
    expect(status).toHaveBeenCalledTimes(phase === 'ready' ? 1 : 2)
  } finally {
    sync.dispose()
  }
})

it('clears both visible and hidden data on a confirmed library change even if the next read fails', async () => {
  const { api, status, probe, owner, sync, read, list } = await mount()
  const detail = sync.observe('equipment', read, { instanceId: owner.storageTarget().instanceId })
  detail.setVisible(true)
  await vi.waitFor(() => expect(detail.state.value.phase).toBe('ready'))
  detail.setVisible(false)
  status.mockResolvedValueOnce(Response.json({
    ...readyStatus(), storage: { status: 'ready', instance_id: 'other' },
  }))
  const next = deferred<Response>()
  probe.mockReturnValueOnce(next.promise)
  api.change({ ...resourceChange(), instance_id: 'other' })
  await vi.waitFor(() => expect(owner.storageTarget().instanceId).toBe('other'))
  expect(list.state.value).toEqual({ phase: 'loading' })
  expect(detail.state.value).toStrictEqual({ phase: 'unavailable' })
  detail.setVisible(true)
  next.reject(new Error('unavailable'))
  await vi.waitFor(() => expect(list.state.value.phase).toBe('failed'))
  expect(list.state.value).toMatchObject({ phase: 'failed', data: undefined })
  expect(probe).toHaveBeenCalledTimes(3)
  sync.dispose()
})

it('checks status once before resuming and rejects a late recovery after another disconnect', async () => {
  const { api, status, probe, owner, sync, list, requests } = await mount()
  const originalTarget = owner.storageTarget()
  const write = () => owner.client.json(path, { method: 'PATCH', target: originalTarget, body: { expected_version: 1 } })
  const late = deferred<Response>()
  status.mockReturnValueOnce(late.promise)
  const disconnect = () => api.dispatchEvent(new Event('reconnecting'))
  const reconnect = () => api.dispatchEvent(new Event('reconnected'))
  disconnect()
  disconnect()
  reconnect()
  reconnect()
  expect(status).toHaveBeenCalledTimes(2)
  expect(probe).toHaveBeenCalledOnce()
  await expect(write()).rejects.toThrow(InvalidTargetError)
  disconnect()
  reconnect()
  await vi.waitFor(() => expect(probe).toHaveBeenCalledTimes(2))
  late.resolve(Response.json({ ...readyStatus(), runtime_id: 'late' }))
  await new Promise(resolve => setTimeout(resolve, 0))
  reconnect()
  expect(owner.runtimeTarget().runtimeId).toBe(readyStatus().runtime_id)
  expect(list.state.value.phase).toBe('ready')
  await expect(write()).rejects.toThrow(InvalidTargetError)
  expect(requests.every(requestLine => requestLine.startsWith('GET '))).toBe(true)
  sync.dispose()
})

it('stays unavailable after failed recovery until explicit retry', async () => {
  const { api, status, probe, owner, sync, list } = await mount()
  api.dispatchEvent(new Event('reconnecting'))
  status.mockRejectedValueOnce(new Error('offline'))
  api.dispatchEvent(new Event('reconnected'))
  await vi.waitFor(() => expect(owner.state.value.phase).toBe('failed'))
  expect(list.state.value).toEqual({ phase: 'unavailable' })
  expect(probe).toHaveBeenCalledOnce()
  sync.checkIdentity()
  await vi.waitFor(() => expect(list.state.value.phase).toBe('ready'))
  expect(probe).toHaveBeenCalledTimes(2)
  sync.dispose()
})

it('cancels old reads on disconnect and removes subscriptions before remounting', async () => {
  const first = await mount()
  const late = deferred<Response>()
  first.probe.mockReturnValueOnce(late.promise)
  first.api.change()
  await vi.waitFor(() => expect(first.probe).toHaveBeenCalledTimes(2))
  const signal = first.signals.at(-1)
  expect(signal?.aborted).toBe(false)
  first.api.dispatchEvent(new Event('reconnecting'))
  expect(signal?.aborted).toBe(true)
  first.sync.dispose()
  const second = await mount(first.api)
  late.resolve(Response.json({ value: 'obsolete' }))
  second.api.change()
  await vi.waitFor(() => expect(second.probe).toHaveBeenCalledTimes(2))
  expect(first.list.state.value.phase).toBe('unavailable')
  expect(first.probe).toHaveBeenCalledTimes(2)
  expect(second.list.state.value).toMatchObject({ phase: 'ready', data: { value: 'before' } })
  second.sync.dispose()
})

it('merges foreign hints into a status check and keeps unchanged targets intact', async () => {
  const { api, status, probe, owner, sync, list } = await mount()
  const before = list.state.value
  const other = { ...resourceChange(), runtime_id: 'foreign' }
  api.change(other)
  api.change(other)
  await vi.waitFor(() => expect(owner.state.value.phase).toBe('ready'))
  expect(status).toHaveBeenCalledTimes(2)
  expect(list.state.value).toBe(before)
  expect(probe).toHaveBeenCalledOnce()
  sync.dispose()
})
