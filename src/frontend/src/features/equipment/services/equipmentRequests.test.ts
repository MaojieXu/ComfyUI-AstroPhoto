import { expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import type { Transport } from '@/api/types'
import { camera, connect, pageOf, setup } from '../../../../tests/support/equipmentFixtures'
import { equipmentService } from './equipmentService'
import { equipmentSetupService } from './equipmentSetupService'
import { readBack } from './equipmentRequests'

it('only accepts a relation on device usage and strips it from untyped setup calls', async () => {
  const transport = vi.fn<Transport>(async () => Response.json({ counts: {}, items: [], next_cursor: null }))
  const { owner, target } = await connect(transport)
  const devices = equipmentService(owner.client, target)
  const groups = equipmentSetupService(owner.client, target)
  const query = { relation: 'equipment_setup', limit: 10 } as const
  await devices.usage(camera.id, query)
  // @ts-expect-error Setup usage accepts pagination only, even for a prebuilt query.
  await groups.usage(setup.id, query)
  expect(transport.mock.calls.map(([route]) => route)).toEqual([
    '/astrophoto/v1/equipment/' + camera.id + '/usage?relation=equipment_setup&limit=10',
    '/astrophoto/v1/equipment-setups/' + setup.id + '/usage?limit=10',
  ])
})

it.each(['device', 'setup'])('uses an exact archived-inclusive lookup for %s', async kind => {
  const record = kind === 'device' ? camera : setup
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(pageOf(record)))
    .mockResolvedValueOnce(Response.json(record))
  const { owner, target } = await connect(transport)
  const service = kind === 'device' ? equipmentService(owner.client, target) : equipmentSetupService(owner.client, target)
  const result = await readBack<typeof camera | typeof setup>(service, undefined, undefined, record.name, new AbortController().signal)
  expect(result?.id).toBe(record.id)
  expect(transport.mock.calls[0][0]).toContain('exact_name=' + record.name + '&status=all')
  expect(transport.mock.calls[1][0].endsWith('/' + record.id)).toBe(true)
  expect(transport.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true)
})

it('never reads an unrelated valid reference when recovering an edit', async () => {
  const service = { list: vi.fn(), detail: vi.fn() }
  const error = new ApiError({ kind: 'http', status: 409, code: 'WRITE_UNCONFIRMED', details: { resource_id: setup.id } })
  await expect(readBack(service, camera.id, error, camera.name, new AbortController().signal)).rejects.toThrow('Invalid write reference')
  expect(service.list).not.toHaveBeenCalled()
  expect(service.detail).not.toHaveBeenCalled()
})
