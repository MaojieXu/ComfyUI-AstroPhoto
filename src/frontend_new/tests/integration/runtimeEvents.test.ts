import { expect, it, vi } from 'vitest'
import { InvalidTargetError, useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { subscribeRuntimeEvents } from '@/host/runtimeEvents'
import { deferred, readyStatus, resourceChange, RuntimeEventApi } from '../support/runtimeFixtures'

async function mount(api: RuntimeEventApi) {
  const fetch = vi.fn<(route: string, init: RequestInit) => Promise<Response>>(
    async () => Response.json(readyStatus()),
  )
  const owner = useRuntimeStatus(fetch, ['PATCH /test/probe'])
  await owner.refresh()
  const changed = vi.fn()
  const checkIdentity = vi.fn()
  const reconnected = vi.fn()
  const unsubscribe = subscribeRuntimeEvents(api, {
    currentStorage() {
      try {
        return owner.storageTarget()
      } catch (error) {
        if (!(error instanceof InvalidTargetError)) throw error
      }
    },
    changed, checkIdentity, disconnected: owner.invalidate, reconnected,
  })
  function unmount() {
    unsubscribe()
    owner.dispose()
  }
  return { owner, fetch, changed, checkIdentity, reconnected, unmount }
}

it('treats changes as hints and checks the live target after switching libraries', async () => {
  const api = new RuntimeEventApi()
  const { owner, fetch, changed, checkIdentity, unmount } = await mount(api)
  const before = owner.state.value
  api.change()
  api.change()
  expect(changed).toHaveBeenCalledTimes(2)
  expect(owner.state.value).toBe(before)
  expect(fetch).toHaveBeenCalledTimes(1)

  fetch.mockResolvedValueOnce(Response.json({
    ...readyStatus(), storage: { status: 'ready', instance_id: 'library-b' },
  }))
  await owner.refresh()
  api.change()
  expect(changed).toHaveBeenCalledTimes(2)
  expect(checkIdentity).toHaveBeenCalledOnce()
  api.change({ ...resourceChange(), instance_id: 'library-b', scope: 'library' })
  expect(changed).toHaveBeenLastCalledWith('library')
  expect(fetch).toHaveBeenCalledTimes(2)
  unmount()
})

it('revokes the old write and cancels a pending read without restoring access on reconnect', async () => {
  const api = new RuntimeEventApi()
  const { owner, reconnected, fetch, changed, unmount } = await mount(api)
  const target = owner.storageTarget()
  const write = () => owner.client.json('/test/probe', {
    target, method: 'PATCH', body: { value: 'after', expected_version: 1 },
  })
  const late = deferred<Response>()
  fetch.mockReturnValueOnce(late.promise)
  const pending = owner.refresh()
  api.dispatchEvent(new Event('reconnecting'))
  expect(owner.state.value.phase).toBe('stale')
  await expect(write()).rejects.toThrow(InvalidTargetError)
  api.change()
  api.dispatchEvent(new Event('reconnected'))
  expect(reconnected).toHaveBeenCalledOnce()
  expect(owner.runtimeTarget).toThrow(InvalidTargetError)
  await expect(write()).rejects.toThrow(InvalidTargetError)
  late.resolve(Response.json(readyStatus()))
  await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  expect(owner.storageTarget).toThrow(InvalidTargetError)
  expect(changed).not.toHaveBeenCalled()
  expect(fetch).toHaveBeenCalledTimes(2)

  await owner.refresh()
  expect(owner.storageTarget()).not.toBe(target)
  await expect(write()).rejects.toThrow(InvalidTargetError)
  expect(fetch).toHaveBeenCalledTimes(3)
  unmount()
})

it('cleans up pending reads and subscriptions across remounts', async () => {
  const api = new RuntimeEventApi()
  const first = await mount(api)
  const late = deferred<Response>()
  first.fetch.mockReturnValueOnce(late.promise)
  const pending = first.owner.refresh()
  const signal = first.fetch.mock.calls[1][1].signal
  expect(signal?.aborted).toBe(false)
  first.unmount()
  expect(signal?.aborted).toBe(true)
  const second = await mount(api)
  late.resolve(Response.json(readyStatus()))
  await expect(pending).rejects.toThrow(InvalidTargetError)
  expect(first.owner.storageTarget).toThrow(InvalidTargetError)
  api.change()
  api.dispatchEvent(new Event('reconnecting'))
  api.dispatchEvent(new Event('reconnected'))
  expect(first.changed).not.toHaveBeenCalled()
  expect(first.reconnected).not.toHaveBeenCalled()
  expect(second.changed).toHaveBeenCalledOnce()
  expect(second.reconnected).toHaveBeenCalledOnce()
  expect(second.owner.state.value.phase).toBe('stale')
  second.unmount()
})
