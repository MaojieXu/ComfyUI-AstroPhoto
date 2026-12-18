import { effectScope, shallowReactive } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import type { Transport } from '@/api/types'
import { camera, connect, setup } from '../../../../tests/support/equipmentFixtures'
import { deferred } from '../../../../tests/support/runtimeFixtures'
import { useEquipmentReceipts } from './useEquipmentReceipts'
import { useEquipmentActions } from './useEquipmentActions'

const cleanup: (() => void)[] = []
afterEach(() => cleanup.splice(0).forEach(stop => stop()))
const impact = { id: camera.id, allowed: true, row_version: 1, counts: {}, blockers: [], confirmation: 'initial' }

async function actions(transport: Transport, approve = async () => true) {
  const { owner, sync } = await connect(transport)
  const props = shallowReactive({ owner, record: camera, ready: true, setupsAvailable: true })
  const scope = effectScope()
  cleanup.push(() => { scope.stop(); sync.dispose() })
  const changed = vi.fn()
  const confirm = vi.fn(approve)
  const receipts = scope.run(() => useEquipmentReceipts(owner, vi.fn()))!
  const form = scope.run(() => useEquipmentActions(props, confirm, key => key, changed, receipts))!
  return { form, confirm, changed, props, receipts }
}

it('does not request confirmation for a blocked delete and pages through links', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({ id: camera.id, row_version: 1, allowed: false,
      counts: { equipment_setup: 2 }, blockers: ['equipment_setup', 'capture_history'] }))
    .mockResolvedValueOnce(Response.json({ counts: { equipment_setup: 2 }, next_cursor: 'more',
      items: [{ id: setup.id, relation: 'equipment_setup', name: 'First' }] }))
    .mockResolvedValueOnce(Response.json({ counts: { equipment_setup: 2 }, next_cursor: null,
      items: [{ id: camera.id, relation: 'equipment_setup', name: 'Second' }] }))
  const { form, confirm } = await actions(transport)
  await form.change(true)
  expect(form.blockers.value).toEqual(['equipment_setup', 'capture_history'])
  expect(confirm).not.toHaveBeenCalled()
  await form.showUsage()
  await form.showUsage('more')
  expect(form.usage.value?.items.map(item => item.name)).toEqual(['First', 'Second'])
  expect(transport.mock.calls[2][0]).toContain('/usage?after=more')
  expect(transport.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true)
})

it.each(['cancel', 'revision', 'offline'])('discards confirmation on %s', async reason => {
  const answer = deferred<boolean>()
  const transport = vi.fn<Transport>(async () => Response.json(impact))
  const { form, props, confirm } = await actions(transport, () => answer.promise)
  const pending = form.change(true)
  await vi.waitFor(() => expect(confirm).toHaveBeenCalledOnce())
  if (reason === 'revision') props.record = { ...camera, row_version: 2 }
  if (reason === 'offline') props.owner.setOffline(true)
  answer.resolve(reason !== 'cancel')
  await pending
  expect(transport).toHaveBeenCalledOnce()
})

it('requires a new impact and confirmation after token expiry', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(impact))
    .mockResolvedValueOnce(Response.json({ error: { code: 'EQUIPMENT_CONFLICT',
      details: { reason: 'confirmation_invalid' } } }, { status: 409 }))
    .mockResolvedValueOnce(Response.json({ ...impact, confirmation: 'fresh' }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
  const { form, changed, confirm } = await actions(transport)
  await form.change(true)
  expect(form.notice.value).toBe('confirmationExpired')
  expect(changed).not.toHaveBeenCalled()
  await form.change(true)
  expect(confirm).toHaveBeenCalledTimes(2)
  expect(JSON.parse(String(transport.mock.calls[3][1].body))).toEqual({ expected_version: 1, confirmation: 'fresh' })
  expect(changed).toHaveBeenCalledWith(true)
})

it('does not claim deletion on a lost response followed by a missing record', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(impact))
    .mockRejectedValueOnce(new Error('Lost'))
    .mockResolvedValueOnce(Response.json({ error: { code: 'RESOURCE_NOT_FOUND' } }, { status: 404 }))
  const { form, changed, receipts } = await actions(transport)
  await form.change(true)
  await form.change(true)
  await receipts.verify(receipts.visible.value[0][0])
  expect(receipts.visible.value[0][1].message).toBe('absentUnconfirmed')
  expect(transport.mock.calls.map(([, init]) => init.method)).toEqual(['GET', 'DELETE', 'GET'])
  expect(changed).not.toHaveBeenCalled()
})

it('explains affected groups and sends only status with the displayed version', async () => {
  const transport = vi.fn<Transport>(async () => Response.json({ ...camera, status: 'inactive', row_version: 2 }))
  const { form, props, confirm, changed } = await actions(transport)
  props.record = { ...camera, usage_summary: [{ id: setup.id, name: 'SHO' }] }
  await Promise.all([form.change(false), form.change(false)])
  expect(confirm).toHaveBeenCalledWith('Main', 'retireCore SHO')
  expect(transport).toHaveBeenCalledOnce()
  expect(JSON.parse(String(transport.mock.calls[0][1].body))).toEqual({ status: 'inactive', expected_version: 1 })
  expect(changed).toHaveBeenCalledWith(false)
})
