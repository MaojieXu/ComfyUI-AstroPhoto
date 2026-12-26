import { afterEach, expect, it, vi } from 'vitest'
import { deferred } from '../../../tests/support/runtimeFixtures'
import { installBridge } from './bridge'

afterEach(() => { vi.unstubAllGlobals() })

it('registers during setup before window.app exists and replies after the graph mounts', async () => {
  const api = Object.assign(new EventTarget(), { clientId: 'browser' })
  const initialRegistration = deferred<unknown>()
  const json = vi.fn().mockReturnValueOnce(initialRegistration.promise).mockResolvedValue(null)
  const target = { scope: 'runtime', runtimeId: 'host' }
  const runtime = { workflowClient: { json }, getRuntimeTarget: () => target }
  const changed = vi.fn()
  vi.stubGlobal('window', {})
  const events = Object.assign(api, { addCustomEventListener: api.addEventListener.bind(api) })
  installBridge(events as unknown as Parameters<typeof installBridge>[0],
    runtime as unknown as Parameters<typeof installBridge>[1], changed)
  await vi.waitFor(() => expect(json).toHaveBeenCalledWith('/workflow/register',
    { method: 'POST', target, body: { client_id: 'browser' } }))
  api.dispatchEvent(new Event('reconnecting'))
  api.dispatchEvent(new Event('reconnected'))
  await vi.waitFor(() => expect(json).toHaveBeenCalledTimes(2))
  initialRegistration.reject(new Error('previous connection expired'))
  await Promise.resolve()
  api.dispatchEvent(new Event('status'))
  vi.stubGlobal('window', { app: { extensionManager: { workflow: { openWorkflows: [] } }, isGraphReady: true } })
  api.dispatchEvent(new CustomEvent('astrophoto.workflow', {
    detail: { request_id: 12, operation: 'list_canvas', arguments: {} },
  }))
  await vi.waitFor(() => expect(json).toHaveBeenCalledWith('/workflow/reply', {
    method: 'POST', target, body: {
      client_id: 'browser', request_id: 12, result: { ok: true, data: { workflows: [], total: 0 } },
    },
  }))
  expect(json.mock.calls.filter(([path]) => path === '/workflow/register')).toHaveLength(2)
})
