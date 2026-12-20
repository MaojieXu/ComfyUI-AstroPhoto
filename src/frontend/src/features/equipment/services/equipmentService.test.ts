import { expect, it, vi } from 'vitest'
import type { Transport } from '@/api/types'
import { ApiError } from '@/api/errors'
import { camera, connect, pageOf, setup } from '../../../../tests/support/equipmentFixtures'
import { equipmentService } from './equipmentService'
import { equipmentSetupService } from './equipmentSetupService'

it('round trips escaped queries, opaque cursors and both identities without requiring detail fields', async () => {
  const transport = vi.fn<Transport>(async () => Response.json({ ...pageOf({
    id: camera.id, name: 'A', product_name: 'ASI', status: 'active', row_version: 1, equipment_type: 'camera',
  }), total: 3, next_cursor: 'b==' }))
  const { owner, target } = await connect(transport)
  const query = { type: 'camera', q: 'A&B', after: 'c+/=', status: 'all', sort: 'name', direction: 'asc' } as const
  expect(await equipmentService(owner.client, target).list(query)).toMatchObject({ next_cursor: 'b==', total: 3 })
  const [route, init] = transport.mock.calls[0]
  expect(Object.fromEntries(new URL(route, 'http://localhost').searchParams)).toEqual(query)
  expect(new Headers(init.headers).get('X-AstroPhoto-Runtime-ID')).toBe(target.runtimeId)
  expect(new Headers(init.headers).get('X-AstroPhoto-Instance-ID')).toBe(target.instanceId)
  for (const path of ['/equipment/:id', '/equipment/not-an-id', '/equipment/0', '/equipment/01', '/equipment/12345678-1234-1234-1234-123456789abc', '/equipment/' + camera.id + '/extra'])
    await expect(owner.client.json(path, { target })).rejects.toThrow()
  await expect(owner.client.json('/equipment/' + camera.id, { target, method: 'POST' })).rejects.toThrow()
  expect(transport).toHaveBeenCalledOnce()
})

it.each([{ usage_summary: null }, { specifications: { cfa_pattern: 'RGB' } }, { equipment_type: 'unknown' },
  { status: null }, { id: setup.id }, { id: '1' }, { id: 0 }, { id: 1.5 }, { id: Number.MAX_SAFE_INTEGER + 1 }, { type_change_allowed: 1 }])('rejects invalid details %o', async invalid => {
  const { owner, target } = await connect(async () => Response.json({ ...camera, ...invalid }))
  await expect(equipmentService(owner.client, target).detail(camera.id)).rejects.toMatchObject({ kind: 'schema' })
})

it('rejects an invalid role and preserves save-as conflict details without replay', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({ ...setup, components: [{ ...setup.components[0], role: 'filter' }] }))
    .mockResolvedValueOnce(Response.json({ error: { code: 'REVISION_CONFLICT', details: { reason: 'save_as_required' } } }, { status: 409 }))
  const { owner, target } = await connect(transport)
  const service = equipmentSetupService(owner.client, target)
  await expect(service.detail(setup.id)).rejects.toMatchObject({ kind: 'schema' })
  await expect(service.update(setup.id, 2, { primary_optics_id: null, optical_accessory_ids: [] }))
    .rejects.toMatchObject({ details: { reason: 'save_as_required' } })
  expect(JSON.parse(String(transport.mock.calls[1][1].body))).toEqual({ expected_version: 2, primary_optics_id: null, optical_accessory_ids: [] })
  expect(transport).toHaveBeenCalledTimes(2)
})

it.each([false, true])('supports all seven storage operations (setup=%s)', async group => {
  const record = group ? setup : camera
  const impact = { id: record.id, row_version: 2, counts: {}, allowed: true, blockers: [], confirmation: 'opaque' }
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(pageOf(record)))
    .mockResolvedValueOnce(Response.json(record, { status: 201 }))
    .mockResolvedValueOnce(Response.json(record))
    .mockResolvedValueOnce(Response.json({ ...record, row_version: 2 }))
    .mockResolvedValueOnce(Response.json({ counts: {}, items: [], next_cursor: null }))
    .mockResolvedValueOnce(Response.json(impact))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  const { owner, target } = await connect(transport)
  const service = group ? equipmentSetupService(owner.client, target) : equipmentService(owner.client, target)
  await service.list({})
  if (group) await equipmentSetupService(owner.client, target).create({ name: setup.name, camera_id: camera.id })
  else await equipmentService(owner.client, target).create({ name: camera.name, product_name: 'ASI', equipment_type: 'camera' })
  await service.detail(record.id)
  await service.update(record.id, 1, { notes: 'Test' })
  await service.usage(record.id, {})
  const result = await service.impact(record.id)
  if (!result.allowed) throw new Error('Unexpected blocker')
  expect(await service.delete(record.id, result.row_version, result.confirmation)).toBeNull()
  const base = '/astrophoto/v1/equipment' + (group ? '-setups' : '')
  const path = base + '/' + record.id
  expect(transport.mock.calls.map(([url]) => url)).toEqual([base, base, path, path, path + '/usage', path + '/deletion-impact', path])
  expect(JSON.parse(String(transport.mock.calls[6][1].body))).toEqual({ expected_version: 2, confirmation: 'opaque' })
})

it('preserves the server reference for an unconfirmed equipment update', async () => {
  const { owner, target } = await connect(async () => Response.json({
    error: { code: 'WRITE_UNCONFIRMED', details: { resource_id: camera.id } }, request_id: 'request',
  }, { status: 409 }))
  const error = await equipmentService(owner.client, target).update(camera.id, 1, { name: 'Next' }).catch(e => e)
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ code: 'WRITE_UNCONFIRMED', requestId: 'request', details: { resource_id: camera.id } })
})
