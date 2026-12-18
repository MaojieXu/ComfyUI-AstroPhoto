import { expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import type { Transport } from '@/api/types'
import { equipmentService } from './equipmentService'
import { opticalTrainService } from './opticalTrainService'

const id = '00000000-0000-4000-8000-000000000001'
const draft = { name: 'Main', product_name: 'ASI', notes: null, pixel_size_um: 3.76 }
const camera = { ...draft, equipment_type: 'camera' as const, id, row_version: 4, usage_summary: [] }

it('round trips opaque cursors and escapes search terms', async () => {
  const transport = vi.fn<Transport>(async () => Response.json({ items: [camera], total: 2, next: 'b==' }))
  const service = equipmentService(createApiClient(transport))
  const page = await service.list({ type: 'camera', q: 'A&B', after: 'c+/=' })
  const params = new URL(transport.mock.calls[0][0], 'https://localhost').searchParams
  expect(Object.fromEntries(params)).toEqual({ type: 'camera', q: 'A&B', after: 'c+/=' })
  expect(page.next).toBe('b==')
})

it('creates a typed device, skips unchanged saves and explicitly clears optional fields', async () => {
  const transport = vi.fn<Transport>(async () => Response.json(camera))
  const devices = equipmentService(createApiClient(transport))
  const original = await devices.create('camera', draft)
  await devices.update(original, draft)
  await devices.update(original, { ...draft, pixel_size_um: null })
  expect(transport).toHaveBeenCalledTimes(2)
  const [create, patch] = transport.mock.calls
  expect(create[1].method).toBe('POST')
  expect(JSON.parse(String(create[1].body))).toEqual({ ...draft, equipment_type: 'camera' })
  expect(patch[0]).toBe('/astrophoto/v1/equipment/' + id)
  expect(patch[1].method).toBe('PATCH')
  expect(JSON.parse(String(patch[1].body))).toEqual({ pixel_size_um: null, expected_version: 4 })
})

it.each([{ usage_summary: null }, { pixel_size_um: 'invalid' }, { equipment_type: 'unknown' }])(
  'rejects malformed device details %o', async invalid => {
    const service = equipmentService(createApiClient(async () => Response.json({ ...camera, ...invalid })))
    await expect(service.detail(id)).rejects.toMatchObject({ kind: 'schema' })
  },
)

it('keeps group members ordered and propagates a save-as conflict without replay', async () => {
  const filters = [id.replace(/1$/, '2'), id.replace(/1$/, '3')]
  const input = {
    name: 'Group', notes: null, camera_id: id, primary_optics_id: null, accessory_id: null,
    filter_ids: filters, other_ids: [],
  }
  const train = {
    ...input, id, row_version: 2, components: [camera], has_capture_references: true,
    summary: { camera: 'Main', primary_optics: null, accessories: [], filters: ['Ha', 'OIII'], others: [] },
  }
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(train))
    .mockResolvedValueOnce(Response.json({ error: { code: 'REVISION_CONFLICT', details: { reason: 'save_as_required' } } }, { status: 409 }))
  const groups = opticalTrainService(createApiClient(transport))
  const original = await groups.detail(id)
  await groups.update(original, { ...input, filter_ids: [...filters] })
  const reversed = [...filters].reverse()
  await expect(groups.update(original, { ...input, filter_ids: reversed, camera_id: null })).rejects.toMatchObject({
    code: 'REVISION_CONFLICT', details: { reason: 'save_as_required' },
  })
  expect(transport).toHaveBeenCalledTimes(2)
  expect(JSON.parse(String(transport.mock.calls[1][1].body))).toEqual({ camera_id: null, filter_ids: reversed, expected_version: 2 })
})

it.each(['/equipment', '/optical-trains'])('uses the confirmed impact token for %s and accepts 204', async base => {
  const token = 'a'.repeat(64)
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({ token, references: { trains: [], assets: [], attributes: [] } }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  const client = createApiClient(transport)
  const service = base === '/equipment' ? equipmentService(client) : opticalTrainService(client)
  const impact = await service.impact(id)
  await service.delete(id, impact.token)
  const url = '/astrophoto/v1' + base + '/' + id
  expect(transport.mock.calls[0][0]).toBe(url + '/deletion-impact')
  expect(transport.mock.calls[1]).toEqual([url, expect.objectContaining({ method: 'DELETE', body: JSON.stringify({ token }) })])
})

it('rejects a group whose labels cannot be paired with its member IDs', async () => {
  const train = {
    id, name: 'Group', notes: null, row_version: 1, camera_id: null, primary_optics_id: null,
    accessory_id: null, filter_ids: [id], other_ids: [],
    summary: { camera: null, primary_optics: null, accessories: [], filters: [], others: [] },
  }
  const client = createApiClient(async () => Response.json({ items: [train], total: 1, next: null }))
  await expect(opticalTrainService(client).list({})).rejects.toMatchObject({ kind: 'schema' })
})
