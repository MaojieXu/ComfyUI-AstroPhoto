import { expect, it, vi } from 'vitest'
import { resourceChange, RuntimeEventApi } from '../../tests/support/runtimeFixtures'
import { subscribeRuntimeEvents } from './runtimeEvents'

function handlers() {
  const { runtime_id, instance_id } = resourceChange()
  const getStorageTarget = () => ({ scope: 'storage' as const, runtimeId: runtime_id, instanceId: instance_id })
  return {
    currentStorage: getStorageTarget,
    changed: vi.fn(), checkIdentity: vi.fn(), disconnected: vi.fn(), reconnected: vi.fn(),
  }
}

it('only passes the matching resource scope to consumers', () => {
  const api = new RuntimeEventApi()
  const callbacks = handlers()
  const stop = subscribeRuntimeEvents(api, callbacks)
  api.change()
  api.change({ ...resourceChange(), scope: 'library', extra: 'ignored' })
  expect(callbacks.changed.mock.calls).toEqual([['equipment'], ['library']])
  expect(callbacks.checkIdentity).not.toHaveBeenCalled()
  stop()
})

it('ignores malformed notifications without scheduling a status read', () => {
  const api = new RuntimeEventApi()
  const callbacks = handlers()
  const stop = subscribeRuntimeEvents(api, callbacks)
  const valid = resourceChange()
  for (const detail of [
    null, [], 'bad', {}, { ...valid, runtime_id: undefined }, { ...valid, instance_id: undefined },
    { ...valid, runtime_id: ' ' }, { ...valid, instance_id: 42 }, { ...valid, scope: 'unknown' },
  ]) api.change(detail)
  expect(callbacks.changed).not.toHaveBeenCalled()
  expect(callbacks.checkIdentity).not.toHaveBeenCalled()
  stop()
})

it('requests identity checks without forwarding foreign scopes', () => {
  const api = new RuntimeEventApi()
  const callbacks = handlers()
  const stop = subscribeRuntimeEvents(api, callbacks)
  api.change({ ...resourceChange(), runtime_id: 'old' })
  api.change({ ...resourceChange(), instance_id: 'other' })
  expect(callbacks.checkIdentity).toHaveBeenCalledTimes(2)
  expect(callbacks.changed).not.toHaveBeenCalled()
  stop()
})

it('stops delivering changes and reconnections after unmount', () => {
  const api = new RuntimeEventApi()
  const callbacks = handlers()
  const stop = subscribeRuntimeEvents(api, callbacks)
  stop()
  stop()
  api.change()
  api.dispatchEvent(new Event('reconnecting'))
  api.dispatchEvent(new Event('reconnected'))
  expect(callbacks.changed).not.toHaveBeenCalled()
  expect(callbacks.disconnected).not.toHaveBeenCalled()
  expect(callbacks.reconnected).not.toHaveBeenCalled()
})

it.each(['reconnecting', 'reconnected'])('rolls back a partial registration at %s', failed => {
  const api = new RuntimeEventApi()
  const callbacks = handlers()
  const add = api.addEventListener.bind(api)
  const remove = vi.spyOn(api, 'removeEventListener')
  const register = vi.spyOn(api, 'addEventListener').mockImplementation((type, fn) => {
    add(type, fn)
    if (type === failed) throw new Error('registration failed')
  })
  expect(() => subscribeRuntimeEvents(api, callbacks)).toThrow('registration failed')
  for (const [name, listener] of register.mock.calls)
    expect(remove).toHaveBeenCalledWith(name, listener)
  api.change()
  api.dispatchEvent(new Event('reconnecting'))
  api.dispatchEvent(new Event('reconnected'))
  expect(callbacks.changed).not.toHaveBeenCalled()
  expect(callbacks.disconnected).not.toHaveBeenCalled()
  expect(callbacks.reconnected).not.toHaveBeenCalled()
})
