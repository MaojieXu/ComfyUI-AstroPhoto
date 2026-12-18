import { expect, it, vi } from 'vitest'
import { resourceChange, RuntimeEventApi } from '../../tests/support/runtimeFixtures'
import { subscribeRuntimeEvents } from './runtimeEvents'

function handlers() {
  const { runtime_id, instance_id } = resourceChange()
  return {
    currentStorage: () => ({ scope: 'storage' as const, runtimeId: runtime_id, instanceId: instance_id }),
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

it('removes the original callbacks exactly once', () => {
  const api = new RuntimeEventApi()
  const add = vi.spyOn(api, 'addEventListener')
  const remove = vi.spyOn(api, 'removeEventListener')
  const custom = vi.spyOn(api, 'addCustomEventListener')
  const release = vi.spyOn(api, 'removeCustomEventListener')
  const stop = subscribeRuntimeEvents(api, handlers())
  expect(custom).toHaveBeenCalledWith('astrophoto.resources.changed', expect.any(Function))
  expect(add.mock.calls.map(([name]) => name)).toEqual([
    'astrophoto.resources.changed', 'reconnecting', 'reconnected',
  ])
  stop()
  stop()
  expect(remove.mock.calls).toEqual([...add.mock.calls].reverse())
  expect(release.mock.calls).toEqual(custom.mock.calls)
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
