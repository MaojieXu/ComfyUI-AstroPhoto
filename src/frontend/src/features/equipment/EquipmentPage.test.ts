import { h, KeepAlive, nextTick, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { TooltipProvider } from '@/shared/ui'
import { mountWithTooltips } from '../../../tests/support/mountWithTooltips'
import { afterEach, expect, it, vi } from 'vitest'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { confirmKey } from '@/host/types'
import type { Transport } from '@/api/types'
import { createFrontendI18n } from '@/i18n'
import { camera, connect, pageOf, setup, status } from '../../../tests/support/equipmentFixtures'
import { deferred } from '../../../tests/support/runtimeFixtures'
import EquipmentPage from './EquipmentPage.vue'
import EquipmentTree from './components/EquipmentTree.vue'
import DeviceForm from './components/DeviceForm.vue'
import { SingleSelect } from '@/shared/ui'

const cleanup: (() => void)[] = []
afterEach(() => cleanup.splice(0).forEach(stop => stop()))

async function render(transport: Transport) {
  const { owner, sync, events } = await connect(async (route, init) => {
    if (route.includes('?')) return Response.json(route.includes('type=camera') ? pageOf(camera) : pageOf())
    return transport(route, init)
  })
  const wrapper = mountWithTooltips(EquipmentPage, {
    props: { owner, sync },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: async () => true } },
    attachTo: document.body,
  })
  cleanup.push(() => { wrapper.unmount(); sync.dispose() })
  await flushPromises()
  const tree = wrapper.getComponent(EquipmentTree)
  async function edit() {
    tree.vm.$emit('open', camera.id, wrapper.get('input').element)
    await flushPromises()
    await wrapper.findAll('button').find(el => el.text() === 'Edit')!.trigger('click')
    await flushPromises()
  }
  return { wrapper, tree, owner, events, edit }
}

it('keeps drafts on name conflict and only publishes the confirmed creation', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({
      error: { code: 'EQUIPMENT_CONFLICT', details: { reason: 'name_taken' } },
      request_id: '11ca2cd5-31bc-4388-a4ad-5c3316b9d85c',
    }, { status: 409 }))
    .mockResolvedValueOnce(Response.json(camera, { status: 201 }))
  const { wrapper, tree } = await render(transport)
  tree.vm.$emit('create', 'camera', wrapper.get('input').element)
  await nextTick()
  await wrapper.get('#ap-product_name').setValue('ASI')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('#ap-name').attributes('aria-invalid')).toBe('true')
  await wrapper.get('.diagnostic button').trigger('click')
  expect(wrapper.text()).toContain('11ca2cd5-31bc-4388-a4ad-5c3316b9d85c')
  expect(wrapper.get<HTMLInputElement>('#ap-product_name').element.value).toBe('ASI')
  await wrapper.get('#ap-name').setValue('Main')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('header').text()).toContain('Main')
  expect(transport).toHaveBeenCalledTimes(2)
})

it('keeps a draft through external revision, failed reload and explicit recovery', async () => {
  let record = camera
  let fail = false
  const transport = vi.fn<Transport>(async () => {
    if (fail) throw new Error('Offline')
    return Response.json(record)
  })
  const { wrapper, events, edit } = await render(transport)
  await edit()
  await wrapper.get('#ap-name').setValue('Draft')
  record = { ...camera, name: 'Updated', row_version: 2 }
  events.change()
  await flushPromises()
  expect(wrapper.get('button[type=submit]').attributes('disabled')).toBeDefined()
  fail = true
  await wrapper.get('[role=alert] button').trigger('click')
  await flushPromises()
  expect(wrapper.get<HTMLInputElement>('#ap-name').element.value).toBe('Draft')
  fail = false
  await wrapper.get('[role=alert] button').trigger('click')
  await flushPromises()
  expect(wrapper.get<HTMLInputElement>('#ap-name').element.value).toBe('Updated')
  expect(transport.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true)
})

it('keeps the original identity, drops CFA on correction and sends only the difference', async () => {
  const transport = vi.fn<Transport>(async (_, init) => Response.json(init.method === 'PATCH'
    ? { ...camera, equipment_type: 'filter', row_version: 2 }
    : { ...camera, specifications: { cfa_pattern: 'Mono' } }))
  const { wrapper, edit } = await render(transport)
  await edit()
  wrapper.getComponent(DeviceForm).getComponent(SingleSelect).vm.$emit('update:modelValue', 'filter')
  await flushPromises()
  expect(wrapper.find('#ap-cfa').exists()).toBe(false)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  const writes = transport.mock.calls.filter(([, init]) => init.method === 'PATCH')
  expect(writes).toHaveLength(1)
  expect(writes[0][0]).toContain(camera.id)
  expect(JSON.parse(String(writes[0][1].body))).toEqual({ expected_version: 1, equipment_type: 'filter' })
})

it('blocks corrections on linked devices and follows the setup by ID', async () => {
  const { wrapper, edit } = await render(async route => Response.json(route.endsWith('/' + setup.id) ? setup
    : { ...camera, type_change_allowed: false, usage_summary: [{ name: setup.name, id: setup.id }] }))
  await edit()
  expect(wrapper.getComponent(DeviceForm).getComponent(SingleSelect).props('disabled')).toBe(true)
  expect(wrapper.get('form').text()).toContain('SHO')
  await wrapper.get('form header button').trigger('click')
  await flushPromises()
  await wrapper.findAll('button').find(el => el.text() === 'SHO')!.trigger('click')
  await flushPromises()
  expect(wrapper.get('header').text()).toContain('SHO')
})

it('keeps an uncertain edit through disconnect and only compares a fresh read', async () => {
  const transport = vi.fn<Transport>(async (_, init) => init.method === 'PATCH'
    ? new Response('broken') : Response.json(camera))
  const { wrapper, owner, edit } = await render(transport)
  await edit()
  await wrapper.get('#ap-name').setValue('Draft')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  owner.setOffline(true)
  await nextTick()
  expect(wrapper.get<HTMLInputElement>('#ap-name').element.value).toBe('Draft')
  owner.setOffline(false)
  await owner.refresh()
  await flushPromises()
  await wrapper.get('form [role=alert] > button').trigger('click')
  await flushPromises()
  expect(wrapper.get('form').text()).toContain('differs')
  await wrapper.get('form').trigger('submit')
  expect(transport.mock.calls.filter(([, init]) => init.method === 'PATCH')).toHaveLength(1)
})

it('does not interrupt the shared status request and reads only enabled groups after activation', async () => {
  const first = deferred<Response>()
  const transport = vi.fn<Transport>(async route => route.endsWith('/status') ? first.promise : Response.json(pageOf()))
  const owner = useRuntimeStatus(transport, ['GET /equipment-setups'])
  const sync = useRuntimeSync(undefined, owner)
  const visible = ref(true)
  const pending = owner.refresh()
  const wrapper = mount(() => h(TooltipProvider, () => h(KeepAlive, () => visible.value ? h(EquipmentPage, { owner, sync }) : null)),
    { global: { plugins: [createFrontendI18n('en')] } })
  cleanup.push(() => { wrapper.unmount(); sync.dispose() })
  visible.value = false
  await nextTick()
  expect(transport.mock.calls[0][1].signal?.aborted).toBe(false)
  first.resolve(Response.json({ ...status, capabilities: { equipment_setups: { available: true } } }))
  await pending
  expect(transport).toHaveBeenCalledOnce()
  visible.value = true
  await flushPromises()
  expect(transport).toHaveBeenCalledTimes(2)
  expect(transport.mock.calls[1][0]).toContain('/equipment-setups')
})

it.each(['00000000-0000-4000-8000-000000000001', 'private-text'])('shows only safe request references: %s', async id => {
  const { wrapper, tree } = await render(async () => Response.json({
    request_id: id, error: { code: 'PRIVATE_CODE' },
  }, { status: 500 }))
  tree.vm.$emit('open', camera.id, wrapper.get('input').element)
  await flushPromises()
  const message = wrapper.get('[role=alert]').text()
  expect(message).not.toContain('PRIVATE_CODE')
  expect(message).not.toContain(id)
  const toggle = wrapper.find('[role=alert] .diagnostic button')
  if (id === 'private-text') expect(toggle.exists()).toBe(false)
  else {
    await toggle.trigger('click')
    expect(wrapper.get('.diagnostic').text()).toContain(id)
  }
})

it.each([true, false])('requires explicit recovery and never submits to another library (same=%s)', async same => {
  let snapshot = status
  const transport = vi.fn<Transport>(async (route, init) => {
    if (route.endsWith('/status')) return Response.json(snapshot)
    if (route.includes('?')) return Response.json(pageOf())
    return Response.json(init.method === 'PATCH' ? { ...camera, row_version: 2, name: 'Draft' } : camera)
  })
  const owner = useRuntimeStatus(transport, ['GET /equipment', 'GET /equipment-setups', 'GET /equipment/:id', 'PATCH /equipment/:id'])
  const sync = useRuntimeSync(undefined, owner)
  await owner.refresh()
  const wrapper = mountWithTooltips(EquipmentPage, {
    props: { owner, sync },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: async () => true } },
  })
  cleanup.push(() => { wrapper.unmount(); sync.dispose() })
  wrapper.getComponent(EquipmentTree).vm.$emit('open', camera.id, wrapper.get('input').element)
  await flushPromises()
  await wrapper.findAll('button').find(el => el.text() === 'Edit')!.trigger('click')
  await wrapper.get('#ap-name').setValue('Draft')
  owner.setOffline(true)
  await nextTick()
  snapshot = { ...status, runtime_id: 'restart', storage: { ...status.storage,
    instance_id: same ? status.storage.instance_id : 'other' } }
  owner.setOffline(false)
  await owner.refresh()
  await flushPromises()
  const writes = () => transport.mock.calls.filter(([, init]) => init.method === 'PATCH')
  expect(wrapper.get<HTMLInputElement>('#ap-name').element.value).toBe('Draft')
  expect(wrapper.get('button[type=submit]').attributes('disabled')).toBeDefined()
  await wrapper.get('form').trigger('submit')
  expect(writes()).toHaveLength(0)
  if (same) {
    await wrapper.get('form [role=alert] button').trigger('click')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(writes()).toHaveLength(1)
    expect(new Headers(writes()[0][1].headers).get('X-AstroPhoto-Runtime-ID')).toBe('restart')
  } else {
    expect(wrapper.get('form [role=alert]').text()).toContain('data source changed')
    await wrapper.get('form header button').trigger('click')
    await flushPromises()
    expect(wrapper.find('form').exists()).toBe(false)
    expect(writes()).toHaveLength(0)
  }
})

it('withdraws a type correction if a new reference locks the device without a version bump', async () => {
  let linked = false
  const transport = vi.fn<Transport>(async () => Response.json(linked
    ? { ...camera, type_change_allowed: false, usage_summary: [{ id: setup.id, name: setup.name }] }
    : { ...camera, specifications: { cfa_pattern: 'RGGB' } }))
  const { wrapper, edit, events } = await render(transport)
  await edit()
  wrapper.getComponent(DeviceForm).getComponent(SingleSelect).vm.$emit('update:modelValue', 'filter')
  await flushPromises()
  linked = true
  events.change()
  await flushPromises()
  expect(wrapper.get('form').text()).toContain('SHO')
  expect(wrapper.get('button[type=submit]').attributes('disabled')).toBeDefined()
  await wrapper.get('form small button').trigger('click')
  expect(wrapper.getComponent(DeviceForm).findAllComponents(SingleSelect)[1].props('modelValue')).toBe('RGGB')
  expect(transport.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true)
})

it('clears an optional pattern using a nested null and never sends unchanged fields', async () => {
  const transport = vi.fn<Transport>(async (_, init) => Response.json(init.method === 'PATCH'
    ? { ...camera, row_version: 2 } : { ...camera, specifications: { cfa_pattern: 'Mono' } }))
  const { wrapper, edit } = await render(transport)
  await edit()
  wrapper.getComponent(DeviceForm).findAllComponents(SingleSelect)[1].vm.$emit('update:modelValue', 'unspecified')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  const writes = transport.mock.calls.filter(([, init]) => init.method === 'PATCH')
  expect(writes).toHaveLength(1)
  expect(JSON.parse(String(writes[0][1].body))).toEqual({ expected_version: 1, specifications: { cfa_pattern: null } })
})

it.each([false, true])('ignores a late reload after a newer notification (deleted=%s)', async deleted => {
  const late = deferred<Response>()
  const transport = vi.fn<Transport>(async () => Response.json(camera))
  const { wrapper, edit, events } = await render(transport)
  await edit()
  await wrapper.get('#ap-name').setValue('Draft')
  const old = { ...camera, name: 'Previous', row_version: 2 }
  transport.mockResolvedValueOnce(Response.json(old))
  events.change()
  await flushPromises()
  transport.mockReturnValueOnce(late.promise)
  await wrapper.get('[role=alert] button').trigger('click')
  await flushPromises()
  transport.mockResolvedValueOnce(deleted ? Response.json({ error: { code: 'RESOURCE_NOT_FOUND' } }, { status: 404 })
    : Response.json({ ...camera, name: 'Latest', row_version: 3 }))
  events.change()
  await flushPromises()
  late.resolve(Response.json(old))
  await flushPromises()
  expect(wrapper.get<HTMLInputElement>('#ap-name').element.value).toBe('Draft')
  expect(wrapper.get('button[type=submit]').attributes('disabled')).toBeDefined()
})

it('keeps both creation paths closed while revalidating the previous snapshot', async () => {
  const { owner, tree, wrapper } = await render(async () => Response.json(pageOf()))
  owner.setOffline(true)
  owner.setOffline(false)
  const pending = owner.refresh()
  expect(owner.availableStorageTarget('equipment')).toBeUndefined()
  await nextTick()
  expect(tree.props('devicesAvailable')).toBe(false)
  expect(tree.props('setupsAvailable')).toBe(false)
  tree.vm.$emit('create', 'camera', wrapper.get('input').element)
  tree.vm.$emit('createEquipmentSetup', wrapper.get('input').element)
  await pending
  await flushPromises()
  expect(wrapper.find('form').exists()).toBe(false)
  expect(tree.props('devicesAvailable')).toBe(true)
})
