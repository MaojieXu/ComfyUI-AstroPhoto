import { expect, it, vi } from 'vitest'
import { readyStatus, RuntimeEventApi } from '../../../../tests/support/runtimeFixtures'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { useMcpDetails } from './useMcpDetails'

it('rereads the listener after reconnect and detaches on close', async () => {
  const events = new RuntimeEventApi()
  const calls: string[] = []
  const url = 'http://127.0.0.1:8765/mcp'
  const owner = useRuntimeStatus(async (route, init) => {
    if (route.endsWith('/status')) return Response.json(readyStatus())
    calls.push(route)
    expect(new Headers(init.headers).get('X-AstroPhoto-Runtime-ID')).toBe(readyStatus().runtime_id)
    return Response.json({ status: 'running', transport: 'streamable_http', url, error: null, recent_clients: [] })
  })
  const sync = useRuntimeSync(events, owner)
  const view = useMcpDetails(owner)
  view.open()
  await vi.waitFor(() => expect(view.state.value.details?.url).toBe(url))
  events.dispatchEvent(new Event('reconnecting'))
  expect(view.state.value.details).toBeUndefined()
  await view.query()
  expect(view.state.value.details).toBeUndefined()
  expect(() => owner.runtimeTarget()).toThrow()
  expect(calls).toHaveLength(1)
  events.dispatchEvent(new Event('reconnected'))
  await vi.waitFor(() => expect(view.state.value.details?.url).toBe(url))
  view.close()
  sync.dispose()
  expect(calls).toEqual(['/astrophoto/v1/mcp', '/astrophoto/v1/mcp'])
})
