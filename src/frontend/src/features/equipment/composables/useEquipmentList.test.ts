import { effectScope, nextTick, ref } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import type { Transport } from '@/api/types'
import { camera, connect, pageOf } from '../../../../tests/support/equipmentFixtures'
import { deferred } from '../../../../tests/support/runtimeFixtures'
import { useEquipmentList } from './useEquipmentList'

const cleanup: (() => void)[] = []
afterEach(() => cleanup.splice(0).forEach(stop => stop()))

async function start(transport: Transport) {
  const { owner, sync, events } = await connect(transport)
  const visible = ref(true)
  const scope = effectScope()
  cleanup.push(() => { scope.stop(); sync.dispose() })
  const list = scope.run(() => useEquipmentList(owner, sync, visible))!
  const section = () => list.sections.value.find(s => s.group === 'camera')!
  await nextTick()
  return { list, visible, events, section, scope }
}

it('cancels stale queries and hidden reads, then resumes only selected groups', async () => {
  const first = deferred<Response>()
  const transport = vi.fn<Transport>(async route => route.includes('q=latest') ? Response.json(pageOf(camera)) : first.promise)
  const { list, visible, scope, section } = await start(transport)
  expect(transport).toHaveBeenCalledTimes(6)
  visible.value = false
  await nextTick()
  expect(transport.mock.calls.every(([, init]) => init.signal?.aborted)).toBe(true)
  list.filters.value = { camera: true }
  list.status.value = 'inactive'
  list.sort.value = 'name'
  list.direction.value = 'asc'
  list.find('latest')
  await nextTick()
  expect(transport).toHaveBeenCalledTimes(6)
  visible.value = true
  await vi.waitFor(() => expect(section().page?.total).toBe(1))
  expect(transport).toHaveBeenCalledTimes(7)
  const url = new URL(transport.mock.calls[6][0], 'http://localhost')
  expect(Object.fromEntries(url.searchParams)).toEqual({ type: 'camera', q: 'latest', sort: 'name', direction: 'asc', status: 'inactive' })
  first.resolve(Response.json(pageOf()))
  await nextTick()
  expect(section().page?.items[0].id).toBe(camera.id)
  list.find('new')
  await nextTick()
  await nextTick()
  scope.stop()
  expect(transport.mock.calls.at(-1)![1].signal?.aborted).toBe(true)
})

it.each(['failure', 'repeat', 'invalid'])('keeps other groups independent on %s while paging', async mode => {
  let calls = 0
  const transport = vi.fn<Transport>(async route => {
    if (!route.includes('type=camera')) return Response.json(pageOf())
    calls++
    if (!route.includes('after=')) return Response.json({ ...pageOf(camera), total: 2, next_cursor: 'more' })
    if (calls === 2) {
      if (mode === 'invalid') return Response.json({ error: { code: 'EQUIPMENT_VALIDATION_FAILED',
        details: { fields: { after: 'invalid_cursor' } } } }, { status: 422 })
      if (mode === 'repeat') return Response.json({ ...pageOf(camera), next_cursor: 'more' })
      throw new Error('Offline')
    }
    return Response.json({ ...pageOf({ ...camera, id: 2 }), total: 2 })
  })
  const { list, section, events } = await start(transport)
  await vi.waitFor(() => expect(section().page?.total).toBe(2))
  expect(calls).toBe(1)
  list.load('camera', true)
  await vi.waitFor(() => expect(section().loading).toBe(false))
  expect(section().page?.items).toHaveLength(1)
  if (mode !== 'invalid') {
    expect(section().error).toBeTruthy()
    list.load('camera')
    await vi.waitFor(() => expect(section().page?.items).toHaveLength(2))
  } else expect(transport.mock.calls.at(-1)![0]).not.toContain('after=')
  expect(transport).toHaveBeenCalledTimes(8)
  expect(calls).toBe(3)
  events.change()
  await vi.waitFor(() => expect(calls).toBe(4))
  expect(section().page?.items).toHaveLength(1)
})

it('cannot append an obsolete page after a failed invalidation refresh', async () => {
  let calls = 0
  const transport = vi.fn<Transport>(async route => {
    if (!route.includes('type=camera')) return Response.json(pageOf())
    calls++
    if (calls === 2) throw new Error('Unavailable')
    return Response.json(calls === 1 ? { ...pageOf(camera), total: 2, next_cursor: 'old' } : pageOf())
  })
  const { list, section, events } = await start(transport)
  await vi.waitFor(() => expect(section().page?.next_cursor).toBe('old'))
  events.change()
  await vi.waitFor(() => expect(section().error).toBeTruthy())
  expect(section().page?.next_cursor).toBeNull()
  list.load('camera', true)
  list.load('camera')
  await vi.waitFor(() => expect(section().page?.total).toBe(0))
  expect(transport.mock.calls.every(([url]) => !url.includes('after='))).toBe(true)
})
