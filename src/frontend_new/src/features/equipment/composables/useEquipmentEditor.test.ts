import { effectScope } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import type { Transport } from '@/api/types'
import { camera, connect, pageOf } from '../../../../tests/support/equipmentFixtures'
import { editable, validate, changedFields } from '../model/equipmentChanges'
import { useEquipmentEditor } from './useEquipmentEditor'

const cleanup: (() => void)[] = []
afterEach(() => cleanup.splice(0).forEach(stop => stop()))
async function editor(transport: Transport) {
  const { owner, sync, target } = await connect(transport)
  const scope = effectScope()
  cleanup.push(() => { scope.stop(); sync.dispose() })
  return scope.run(() => useEquipmentEditor(owner, sync, target, 'camera'))!
}

it('stops auto-naming after manual input and drops incompatible fields', async () => {
  const transport = vi.fn<Transport>(async () => Response.json({ ...camera, equipment_type: 'filter' }))
  const form = await editor(transport)
  form.update('product_name', 'A')
  expect(form.draft.value.name).toBe('A')
  form.update('name', 'Custom')
  form.update('cfa_pattern', 'GBRG')
  form.switchKind('filter')
  form.update('product_name', 'Ha')
  await form.save()
  expect(JSON.parse(String(transport.mock.calls[0][1].body))).toEqual({
    equipment_type: 'filter', product_name: 'Ha', name: 'Custom', notes: null,
  })
})

it('counts Unicode code points after trimming without silently truncating', async () => {
  const transport = vi.fn<Transport>()
  const form = await editor(transport)
  form.update('product_name', 'a'.repeat(256))
  form.update('name', ' ' + '𠮷'.repeat(128) + ' ')
  form.update('notes', 'x'.repeat(2000))
  expect(validate(form.input.value)).toEqual({})
  form.update('name', '𠮷'.repeat(129))
  form.update('product_name', 'a'.repeat(257))
  form.update('notes', 'x'.repeat(2001))
  await form.save()
  expect(form.errors.value).toEqual({ name: 'tooLong', product_name: 'tooLong', notes: 'tooLong' })
  expect(transport).not.toHaveBeenCalled()
})

it('distinguishes omission, explicit clearing and type correction', () => {
  const original = editable('camera', { ...camera, specifications: { cfa_pattern: 'Mono' } })
  expect(changedFields(original, { ...original })).toEqual({})
  expect(changedFields({ ...original, cfa_pattern: null }, original)).toEqual({ specifications: { cfa_pattern: null } })
  expect(changedFields({ ...original, equipment_type: 'filter', cfa_pattern: null }, original)).toEqual({ equipment_type: 'filter' })
})

it.each([
  [423, 'DATABASE_BUSY', 'databaseBusy', false],
  [503, 'DATABASE_READ_ONLY', 'readOnlyUnknown', true],
  [507, 'INSUFFICIENT_DISK_SPACE', 'diskFullUnknown', true],
  [503, 'DATABASE_UNAVAILABLE', 'databaseUnknown', true],
] as const)('keeps the draft and respects the write outcome for %s %s', async (status, code, key, unknown) => {
  const transport = vi.fn<Transport>(async () => Response.json({ error: { code } }, { status }))
  const form = await editor(transport)
  form.update('product_name', 'Main')
  await form.save()
  expect(form.draft.value.name).toBe('Main')
  expect(form.notice.value).toBe(key)
  expect(!!form.unconfirmed.value).toBe(unknown)
  expect(form.canSave.value).toBe(!unknown)
  expect(transport).toHaveBeenCalledOnce()
})

it.each(['broken', 'unconfirmed', 'network'])('never replays a %s write and checks the original target', async mode => {
  const transport = vi.fn<Transport>()
  if (mode === 'broken') transport.mockResolvedValueOnce(new Response('broken', { status: 409 }))
  else if (mode === 'unconfirmed') transport.mockResolvedValueOnce(Response.json({
    error: { code: 'WRITE_UNCONFIRMED', details: { resource_id: camera.id } },
  }, { status: 409 }))
  else transport.mockRejectedValueOnce(new Error('Lost response'))
  transport.mockRejectedValueOnce(new Error('Read failed'))
  if (mode !== 'unconfirmed') transport
    .mockResolvedValueOnce(Response.json(pageOf(camera)))
  transport.mockResolvedValueOnce(Response.json(camera))
  const form = await editor(transport)
  form.update('product_name', 'ASI')
  form.update('name', 'Main')
  await form.save()
  await form.verify()
  expect(form.notice.value).toBe('verifyFailed')
  await form.verify()
  expect(form.notice.value).toBe('draftMatch')
  expect(form.unconfirmed.value?.name).toBe('Main')
  await form.save()
  expect(transport.mock.calls.filter(([, init]) => init.method === 'POST')).toHaveLength(1)
  if (mode !== 'unconfirmed') expect(transport.mock.calls[2][0]).toContain('exact_name=Main&status=all')
  else expect(transport.mock.calls[1][0]).toContain('/equipment/' + camera.id)
})
