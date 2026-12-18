import { effectScope, nextTick } from 'vue'
import { expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import type { Transport } from '@/api/types'
import { useEquipmentList } from './useEquipmentList'

it('cancels stale searches and releases a pending page on disposal', async () => {
  const camera = { id: '00000000-0000-4000-8000-000000000001', equipment_type: 'camera', row_version: 1,
    name: 'Latest', product_name: 'A', notes: null }
  let resolveFirst!: (response: Response) => void
  const first = new Promise<Response>(resolve => { resolveFirst = resolve })
  const transport = vi.fn<Transport>()
    .mockReturnValueOnce(first)
    .mockResolvedValueOnce(Response.json({ items: [camera], total: 1, next: null }))
    .mockReturnValueOnce(new Promise(() => {}))
  const scope = effectScope()
  const list = scope.run(() => useEquipmentList(createApiClient(transport), false))!
  list.query.value = 'latest'
  await nextTick()
  expect(transport.mock.calls[0][1].signal?.aborted).toBe(true)
  await vi.waitFor(() => expect(list.devices.loading.value).toBe(false))
  resolveFirst(Response.json({ items: [{ ...camera, name: 'Stale' }], total: 10, next: camera.id }))
  await first
  await nextTick()
  expect(list.devices.items.value.map(item => item.name)).toEqual(['Latest'])
  expect(transport).toHaveBeenCalledTimes(2)
  expect(list.devices.failure.value).toBeUndefined()
  list.query.value = 'camera'
  await nextTick()
  scope.stop()
  expect(transport.mock.calls[2][1].signal?.aborted).toBe(true)
})

it('resumes only interrupted work with the latest search', async () => {
  const transport = vi.fn<Transport>()
    .mockReturnValueOnce(new Promise(() => {}))
    .mockResolvedValueOnce(Response.json({ items: [], total: 0, next: null }))
  const scope = effectScope()
  const list = scope.run(() => useEquipmentList(createApiClient(transport), false))!
  try {
    list.pause()
    expect(transport.mock.calls[0][1].signal?.aborted).toBe(true)
    list.query.value = 'latest'
    await nextTick()
    expect(transport).toHaveBeenCalledOnce()
    list.resume()
    await vi.waitFor(() => expect(list.devices.loading.value).toBe(false))
    expect(transport.mock.calls[1][0]).toContain('q=latest')
    list.pause()
    list.resume()
    expect(transport).toHaveBeenCalledTimes(2)
  } finally {
    scope.stop()
  }
})

it('stops at a repeated cursor without publishing partial rows', async () => {
  const id = '00000000-0000-4000-8000-000000000001'
  const item = { id, equipment_type: 'camera', row_version: 1, name: 'A', product_name: 'A', notes: null }
  const transport = vi.fn<Transport>(async () => Response.json({ items: [item], total: 3, next: id }))
  const scope = effectScope()
  const list = scope.run(() => useEquipmentList(createApiClient(transport), false))!
  try {
    await vi.waitFor(() => expect(list.devices.failure.value).toMatchObject({ message: 'Repeated equipment cursor' }))
    expect(transport).toHaveBeenCalledTimes(2)
    expect(list.devices.items.value).toEqual([])
  } finally {
    scope.stop()
  }
})

it('keeps physical devices available when the independent combination query fails', async () => {
  const transport = vi.fn<Transport>(async route => {
    if (route.includes('/optical-trains')) return new Response(null, { status: 503 })
    return Response.json({
      items: [{ id: '00000000-0000-4000-8000-000000000001', equipment_type: 'camera', row_version: 1,
        name: 'Camera', product_name: 'A', notes: null }], total: 1, next: null,
    })
  })
  const scope = effectScope()
  const list = scope.run(() => useEquipmentList(createApiClient(transport), true))!
  await vi.waitFor(() => expect(list.trains.failure.value).toMatchObject({ status: 503 }))
  expect(list.devices.items.value[0].name).toBe('Camera')
  expect(list.devices.failure.value).toBeUndefined()
  expect(transport.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true)
  scope.stop()
})
