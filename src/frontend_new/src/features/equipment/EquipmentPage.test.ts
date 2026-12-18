import { h, KeepAlive, nextTick, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { createApiClient } from '@/api/client'
import { confirmKey } from '@/host/types'
import type { Transport } from '@/api/types'
import { createFrontendI18n } from '@/i18n'
import { SearchInput } from '@/shared/ui'
import EquipmentPage from './EquipmentPage.vue'
import EquipmentTree from './components/EquipmentTree.vue'
import type { EquipmentEntry } from './model/equipmentTree'

const status = {
  status: 'degraded', runtime_id: 'runtime', mcp: { status: 'running' },
  storage: { status: 'ready', instance_id: 'library' }, capabilities: { equipment: { available: true } },
}
const camera = {
  name: 'Camera A', product_name: 'ASI', id: '00000000-0000-4000-8000-000000000001',
  notes: null, row_version: 1, equipment_type: 'camera', pixel_size_um: 3.76, sensor_color: 'mono',
}
const list = { items: [camera], next: null, total: 1 }

async function render(transport: Transport) {
  const owner = useRuntimeStatus(transport)
  const client = createApiClient(transport)
  const refresh = () => owner.refresh()
  void refresh()
  const wrapper = mount(() => h(EquipmentPage, { client, runtime: owner.state.value, onRefresh: refresh }), {
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: async () => true } },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

afterEach(() => document.body.replaceChildren())

it('does not query an unavailable library and checks again on retry', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({ ...status, storage: { status: 'closed', instance_id: null } }))
    .mockResolvedValueOnce(Response.json(status))
    .mockResolvedValueOnce(Response.json({ items: [], next: null, total: 0 }))
  const wrapper = await render(transport)
  expect(transport).toHaveBeenCalledOnce()
  expect(wrapper.get('input').attributes('disabled')).toBeDefined()
  expect(wrapper.text()).not.toContain('No equipment yet')
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('No equipment yet')
  wrapper.unmount()
})

it('keeps filters, focus and results when returning from a real detail request', async () => {
  const transport = vi.fn<Transport>(async route => {
    if (route.endsWith('/status')) return Response.json(status)
    if (route.endsWith(camera.id)) return Response.json({ ...camera, usage_summary: [{ train_id: camera.id, name: 'SHO' }] })
    return Response.json(list)
  })
  const wrapper = await render(transport)
  wrapper.getComponent(SearchInput).vm.$emit('search', 'ASI')
  await flushPromises()
  const route = transport.mock.calls.at(-1)![0]
  expect(route).toContain('q=ASI')
  const row = wrapper.get('input')
  wrapper.getComponent(EquipmentTree).vm.$emit('open', camera.id, row.element)
  await flushPromises()
  expect(wrapper.text()).toContain('3.76 μm')
  expect(wrapper.text()).toContain('Monochrome')
  expect(wrapper.text()).toContain('SHO')
  await wrapper.get('button[aria-label="Back"]').trigger('click')
  await flushPromises()
  expect(document.activeElement).toBe(row.element)
  expect(transport.mock.calls.at(-1)![0]).toContain(camera.id)
  wrapper.unmount()
})

it.each([camera.id, 'private-text'])('only shows safe localized request references: %s', async id => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(status))
    .mockResolvedValueOnce(Response.json({ request_id: id, error: { code: 'PRIVATE_CODE' } }, { status: 500 }))
  const wrapper = await render(transport)
  const message = wrapper.get('[role="alert"]').text()
  expect(message).not.toContain('PRIVATE_CODE')
  if (id === camera.id) expect(message).toContain('Request ID ' + id)
  else expect(message).not.toContain(id)
  wrapper.unmount()
})

it('retries a failed page without reporting incomplete category counts', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(status))
    .mockResolvedValueOnce(Response.json({ ...list, next: camera.id, total: 2 }))
    .mockRejectedValueOnce(new Error('Offline'))
    .mockResolvedValueOnce(Response.json({ ...list, next: camera.id, total: 2 }))
    .mockResolvedValueOnce(Response.json({ ...list, items: [{ ...camera, id: camera.id.replace(/1$/, '2'), name: 'Camera B' }], total: 2 }))
  const wrapper = await render(transport)
  expect(wrapper.get('[role="alert"]').text()).toContain('Could not load equipment')
  const incomplete: EquipmentEntry = wrapper.getComponent({ name: 'TreeExplorerV2' }).props('root')
  const category = incomplete.children?.find(child => child.key === 'camera')
  expect(category?.data?.count).toBeUndefined()
  expect(category?.children).toEqual([])
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(transport.mock.calls[4][0]).toContain('after=' + camera.id)
  const tree: EquipmentEntry = wrapper.getComponent({ name: 'TreeExplorerV2' }).props('root')
  const complete = tree.children?.find(child => child.key === 'camera')
  expect(complete?.data?.count).toBe(2)
  expect(complete?.children?.map(row => row.data?.deviceId)).toEqual([camera.id, camera.id.replace(/1$/, '2')])
  wrapper.unmount()
})

it('keeps the create draft on duplicate name, edits the returned device and refreshes the filtered list once', async () => {
  const created = { ...camera, usage_summary: [] }
  const updated = { ...created, name: 'Camera B', row_version: 2 }
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(status))
    .mockResolvedValueOnce(Response.json(list))
    .mockResolvedValueOnce(Response.json(list))
    .mockResolvedValueOnce(Response.json({
      error: { code: 'EQUIPMENT_VALIDATION_FAILED', details: { fields: { name: 'duplicate' } } },
    }, { status: 422 }))
    .mockResolvedValueOnce(Response.json(created, { status: 201 }))
    .mockResolvedValueOnce(Response.json(updated))
    .mockResolvedValueOnce(Response.json({ ...list, items: [updated] }))
  const wrapper = await render(transport)
  const button = (text: string) => wrapper.findAll('button').find(el => el.text() === text)!
  wrapper.getComponent(SearchInput).vm.$emit('search', 'ASI')
  await flushPromises()
  wrapper.getComponent(EquipmentTree).vm.$emit('create', 'camera', wrapper.get('input').element)
  await flushPromises()
  await wrapper.get('#ap-product_name').setValue('ASI')
  expect(wrapper.get<HTMLInputElement>('#ap-name').element.value).toBe('ASI')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toContain('already in use')
  expect(wrapper.get<HTMLInputElement>('#ap-product_name').element.value).toBe('ASI')
  await wrapper.get('#ap-name').setValue('Camera A')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('header').text()).toContain('Camera A')
  await button('Edit').trigger('click')
  expect(wrapper.find('#ap-device-type').exists()).toBe(false)
  await wrapper.get('#ap-name').setValue('Camera B')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('header').text()).toContain('Camera B')
  expect(JSON.parse(String(transport.mock.calls[5][1].body))).toEqual({ name: 'Camera B', expected_version: 1 })
  await wrapper.get('button[aria-label="Back"]').trigger('click')
  await flushPromises()
  const tree: EquipmentEntry = wrapper.getComponent({ name: 'TreeExplorerV2' }).props('root')
  expect(tree.children?.[0].children?.[0].label).toBe('Camera B')
  expect(transport.mock.calls[6][0]).toContain('q=ASI')
  expect(transport).toHaveBeenCalledTimes(7)
  wrapper.unmount()
})

it('keeps the shared status request alive while the device page is hidden', async () => {
  let finish!: (value: Response) => void
  const first = new Promise<Response>(resolve => { finish = resolve })
  const transport = vi.fn<Transport>().mockReturnValueOnce(first).mockResolvedValue(Response.json(list))
  const owner = useRuntimeStatus(transport)
  const client = createApiClient(transport)
  const active = ref(true)
  const pending = owner.refresh()
  const wrapper = mount(() => h(KeepAlive, () => active.value
    ? h(EquipmentPage, { client, runtime: owner.state.value }) : null), {
    global: { plugins: [createFrontendI18n('en')] },
  })
  active.value = false
  await nextTick()
  expect(transport.mock.calls[0][1].signal?.aborted).toBe(false)
  finish(Response.json(status))
  await pending
  expect(transport).toHaveBeenCalledOnce()
  active.value = true
  await flushPromises()
  expect(transport.mock.calls.map(([route]) => route.split('?')[0])).toEqual([
    '/astrophoto/v1/status', '/astrophoto/v1/equipment',
  ])
  wrapper.unmount()
  owner.dispose()
})

it('checks a committed creation independently of the current search and refreshes on return', async () => {
  const created = { ...camera, name: 'A & B', usage_summary: [], pixel_size_um: null, sensor_color: null }
  const empty = { items: [], total: 0, next: null }
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(status))
    .mockResolvedValueOnce(Response.json(list))
    .mockResolvedValueOnce(Response.json(empty))
    .mockRejectedValueOnce(new Error('Reply lost'))
    .mockResolvedValueOnce(Response.json({ ...list, items: [created] }))
    .mockResolvedValueOnce(Response.json(created))
    .mockResolvedValueOnce(Response.json(empty))
  const wrapper = await render(transport)
  wrapper.getComponent(SearchInput).vm.$emit('search', 'unrelated')
  await flushPromises()
  wrapper.getComponent(EquipmentTree).vm.$emit('create', 'camera', wrapper.get('input').element)
  await nextTick()
  await wrapper.get('#ap-product_name').setValue('ASI')
  await wrapper.get('#ap-name').setValue('A & B')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get<HTMLInputElement>('#ap-name').element.value).toBe('A & B')
  expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()
  await wrapper.get('form').trigger('submit')
  await wrapper.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(wrapper.get('header').text()).toContain('A & B')
  expect(transport.mock.calls[4][0]).toContain('?exact_name=A+%26+B')
  await wrapper.get('button[aria-label="Back"]').trigger('click')
  await flushPromises()
  expect(transport.mock.calls[6][0]).toContain('q=unrelated')
  expect(transport.mock.calls.filter(([, init]) => init.method === 'POST')).toHaveLength(1)
  wrapper.unmount()
})

it.each(['conflict', 'lost response'])('does not reuse stale details after cancelling a %s', async reason => {
  const current = { ...camera, name: 'Updated', row_version: 2, usage_summary: [] }
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(status))
    .mockResolvedValueOnce(Response.json(list))
    .mockResolvedValueOnce(Response.json({ ...camera, usage_summary: [] }))
    .mockResolvedValueOnce(reason === 'conflict'
      ? Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 })
      : new Response('broken'))
    .mockResolvedValueOnce(Response.json(current))
    .mockResolvedValueOnce(Response.json({ ...list, items: [current] }))
  const wrapper = await render(transport)
  wrapper.getComponent(EquipmentTree).vm.$emit('open', camera.id, wrapper.get('input').element)
  await flushPromises()
  await wrapper.findAll('button').find(el => el.text() === 'Edit')!.trigger('click')
  await wrapper.get('#ap-name').setValue('Draft')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await wrapper.get('form header button').trigger('click')
  await flushPromises()
  expect(wrapper.get('header').text()).toContain('Updated')
  await wrapper.get('header button').trigger('click')
  await flushPromises()
  expect(transport.mock.calls.map(([, init]) => init.method)).toEqual(['GET', 'GET', 'GET', 'PATCH', 'GET', 'GET'])
  wrapper.unmount()
})

it('refreshes the list when an unconfirmed create is dismissed without verification', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json(status))
    .mockResolvedValueOnce(Response.json({ items: [], total: 0, next: null }))
    .mockResolvedValueOnce(new Response('not JSON', { status: 201 }))
    .mockResolvedValueOnce(Response.json(list))
  const wrapper = await render(transport)
  wrapper.getComponent(EquipmentTree).vm.$emit('create', 'camera', wrapper.get('input').element)
  await nextTick()
  await wrapper.get('#ap-product_name').setValue('ASI')
  await wrapper.get('#ap-name').setValue(camera.name)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await wrapper.get('form header button').trigger('click')
  await flushPromises()
  const root: EquipmentEntry = wrapper.getComponent({ name: 'TreeExplorerV2' }).props('root')
  expect(root.children?.find(group => group.key === 'camera')?.children?.[0].label).toBe(camera.name)
  expect(transport.mock.calls.map(([, init]) => init.method)).toEqual(['GET', 'GET', 'POST', 'GET'])
  wrapper.unmount()
})
