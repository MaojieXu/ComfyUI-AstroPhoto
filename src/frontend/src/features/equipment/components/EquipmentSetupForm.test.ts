import { flushPromises } from '@vue/test-utils'
import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { afterEach, expect, it, vi } from 'vitest'
import type { Transport } from '@/api/types'
import { confirmKey } from '@/host/types'
import { createFrontendI18n } from '@/i18n'
import { camera, connect, pageOf, setup } from '../../../../tests/support/equipmentFixtures'
import type { SetupDetail } from '../model/types'
import EquipmentSetupForm from './EquipmentSetupForm.vue'
import EquipmentMemberPicker from './EquipmentMemberPicker.vue'
import DeviceForm from './DeviceForm.vue'

const cleanup: (() => void)[] = []
afterEach(() => cleanup.splice(0).forEach(stop => stop()))
const backup = { ...camera, name: 'Backup', id: 2 }
const accessories = ['A', 'B'].map((name, position) => ({
  role: 'optical_accessory' as const, position,
  equipment: { ...camera, name, equipment_type: 'optical_accessory' as const, id: 3 + position },
}))
const group = { ...setup, components: [...setup.components, ...accessories], summary: { ...setup.summary, accessories: ['A', 'B'] } }

async function render(transport: Transport, original?: SetupDetail, copy = false) {
  const { owner, sync, target } = await connect(transport)
  const wrapper = mountWithTooltips(EquipmentSetupForm, {
    props: { owner, sync, target, original, latest: original, ready: !!original, copy, devicesAvailable: true },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: async () => true } },
    attachTo: document.body,
  })
  cleanup.push(() => { wrapper.unmount(); sync.dispose() })
  await flushPromises()
  return wrapper
}

it('sends one revision-bound change for reordering and does not mutate the source', async () => {
  const transport = vi.fn<Transport>(async () => Response.json(group))
  const wrapper = await render(transport, group)
  await wrapper.get('[aria-label="Move A down"]').trigger('click')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(transport).toHaveBeenCalledOnce()
  expect(transport.mock.calls[0][1].method).toBe('PATCH')
  expect(JSON.parse(String(transport.mock.calls[0][1].body))).toEqual({
    expected_version: 1, optical_accessory_ids: accessories.map(a => a.equipment.id).reverse(),
  })
  expect(group.components[1].equipment.name).toBe('A')
})

it.each([true, false])('offers an explicit copy for protected core changes (known=%s)', async known => {
  const transport = vi.fn<Transport>(async (_, init) => init.method === 'PATCH'
    ? Response.json({ error: { code: 'REVISION_CONFLICT', details: { reason: 'save_as_required' } } }, { status: 409 })
    : Response.json({ ...group, id: backup.id }))
  const wrapper = await render(transport, { ...group, has_capture_references: known })
  await wrapper.get('[aria-label="Move A down"]').trigger('click')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(transport).toHaveBeenCalledTimes(known ? 0 : 1)
  await wrapper.findAll('button').find(button => button.text() === 'Save as')!.trigger('click')
  expect(wrapper.get<HTMLInputElement>('#setup-name').element.value).toBe('')
  expect(wrapper.get<HTMLTextAreaElement>('#setup-notes').element.value).toBe('Night rig')
  await wrapper.get('#setup-name').setValue('Copy')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  const request = transport.mock.calls.at(-1)![1]
  expect(request.method).toBe('POST')
  expect(JSON.parse(String(request.body))).toMatchObject({
    camera_id: camera.id, name: 'Copy', optical_accessory_ids: accessories.map(a => a.equipment.id).reverse(),
  })
  expect(JSON.parse(String(request.body))).not.toHaveProperty('expected_version')
})

it('keeps inactive members visible on copy until replaced or removed', async () => {
  const disabled = { ...camera, status: 'inactive' as const }
  const source: SetupDetail = { ...setup, components: [
    { role: 'camera', position: 0, equipment: disabled },
    { role: 'filter', position: 0, equipment: { ...disabled, name: 'SII', equipment_type: 'filter', id: 5 } },
  ] }
  const transport = vi.fn<Transport>(async (_, init) => Response.json(init.method === 'POST' ? setup : pageOf(backup)))
  const wrapper = await render(transport, source, true)
  await wrapper.get('#setup-name').setValue('Copy')
  expect(wrapper.text()).toContain('SII')
  await wrapper.get('[aria-label="Remove SII"]').trigger('click')
  expect(wrapper.get('[type=submit]').attributes('disabled')).toBeDefined()
  await wrapper.get('#pick-camera').trigger('click')
  await flushPromises()
  await wrapper.get('.options button').trigger('click')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(JSON.parse(String(transport.mock.calls.at(-1)![1].body))).toMatchObject({ camera_id: backup.id, filter_ids: [] })
})

it('returns to the same picker after cancellation and uses only the newly saved ID', async () => {
  const transport = vi.fn<Transport>(async (url, init) => Response.json(init.method === 'GET' ? pageOf(camera)
    : url.endsWith('/equipment') ? backup : setup))
  const wrapper = await render(transport)
  await wrapper.get('#setup-name').setValue('Pending')
  await wrapper.get('#pick-camera').trigger('click')
  await flushPromises()
  const picker = wrapper.getComponent(EquipmentMemberPicker)
  await picker.get('input').setValue('ASI')
  picker.vm.$emit('create')
  await flushPromises()
  await wrapper.getComponent(DeviceForm).get('header button').trigger('click')
  await flushPromises()
  expect(wrapper.getComponent(EquipmentMemberPicker).get<HTMLInputElement>('input').element.value).toBe('ASI')
  picker.vm.$emit('create')
  await flushPromises()
  const child = wrapper.getComponent(DeviceForm)
  await child.get('#ap-product_name').setValue('ASI')
  await child.get('#ap-name').setValue('Backup')
  await child.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('#pick-camera').text()).toContain('Backup')
  expect(wrapper.get<HTMLInputElement>('#setup-name').element.value).toBe('Pending')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(JSON.parse(String(transport.mock.calls.at(-1)![1].body))).toMatchObject({ camera_id: backup.id })
})

it('does not replay a lost creation when the exact name is absent', async () => {
  const transport = vi.fn<Transport>(async (route, init) => {
    if (init.method === 'POST') throw new Error('Response lost')
    expect(route).toContain('exact_name=Main')
    return Response.json(pageOf())
  })
  const wrapper = await render(transport, setup, true)
  await wrapper.get('#setup-name').setValue('Main')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await wrapper.get('[role=alert] button').trigger('click')
  await flushPromises()
  await wrapper.get('form').trigger('submit')
  expect(wrapper.text()).toContain('No matching group')
  expect(transport.mock.calls.map(([, init]) => init.method)).toEqual(['POST', 'GET'])
})

it.each(['edit', 'copy', 'history'])('allows clearing the camera only in the draft (%s)', async mode => {
  const transport = vi.fn<Transport>(async (_, init) => Response.json(init.method === 'GET' ? pageOf(backup) : group))
  const wrapper = await render(transport, { ...group, has_capture_references: mode === 'history' }, mode === 'copy')
  if (mode === 'copy') await wrapper.get('#setup-name').setValue('Copy')
  await wrapper.get('[aria-label="Remove Main"]').trigger('click')
  await flushPromises()
  expect(wrapper.get('#pick-camera').attributes('aria-invalid')).toBe('true')
  expect(wrapper.get('#pick-camera-description').text()).toContain('required')
  expect(document.activeElement).toBe(wrapper.get('#pick-camera').element)
  expect(wrapper.get('[type=submit]').attributes('disabled')).toBeDefined()
  await wrapper.get('form').trigger('submit')
  expect(transport).not.toHaveBeenCalled()
  expect(wrapper.find('[aria-label="Move A down"]').exists()).toBe(true)
  await wrapper.get('#pick-camera').trigger('click')
  await flushPromises()
  await wrapper.get('.options button').trigger('click')
  await flushPromises()
  expect(wrapper.get('#pick-camera').text()).toContain('Backup')
  expect(wrapper.find('#pick-camera-description').exists()).toBe(false)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  const writes = transport.mock.calls.filter(([, init]) => init.method !== 'GET')
  if (mode === 'history') {
    expect(writes).toHaveLength(0)
    expect(wrapper.get('[role=alert]').text()).toContain('Save as')
  } else {
    expect(writes).toHaveLength(1)
    expect(writes[0][1].method).toBe(mode === 'copy' ? 'POST' : 'PATCH')
    expect(JSON.parse(String(writes[0][1].body)).camera_id).toBe(backup.id)
  }
  expect(group.components[0].equipment.id).toBe(camera.id)
})

it('retains the second candidate page when quick creation is cancelled', async () => {
  const transport = vi.fn<Transport>(async url => Response.json(url.includes('after=more')
    ? pageOf(backup) : { ...pageOf(camera), total: 2, next_cursor: 'more' }))
  const wrapper = await render(transport)
  await wrapper.get('#pick-camera').trigger('click')
  await flushPromises()
  const picker = wrapper.getComponent(EquipmentMemberPicker)
  await picker.findAll('button').find(button => button.text() === 'Load more')!.trigger('click')
  await flushPromises()
  expect(picker.text()).toContain('Backup')
  picker.vm.$emit('create')
  await flushPromises()
  await wrapper.getComponent(DeviceForm).get('header button').trigger('click')
  await flushPromises()
  expect(picker.text()).toContain('Backup')
  expect(transport).toHaveBeenCalledTimes(2)
})
