import { flushPromises } from '@vue/test-utils'
import { mountWithTooltips } from '../support/mountWithTooltips'
import { afterEach, expect, it, vi } from 'vitest'
import type { Transport } from '@/api/types'
import { createFrontendI18n } from '@/i18n'
import { confirmKey } from '@/host/types'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import EquipmentPage from '@/features/equipment/EquipmentPage.vue'
import EquipmentTree from '@/features/equipment/components/EquipmentTree.vue'
import EquipmentActions from '@/features/equipment/components/EquipmentActions.vue'
import DeviceForm from '@/features/equipment/components/DeviceForm.vue'
import EquipmentMemberPicker from '@/features/equipment/components/EquipmentMemberPicker.vue'
import { Menu } from '@/shared/ui'
import { camera, setup, status, pageOf } from '../support/equipmentFixtures'
import { deferred, RuntimeEventApi } from '../support/runtimeFixtures'

const cleanup: (() => void)[] = []
afterEach(() => cleanup.splice(0).forEach(stop => stop()))

async function mountPage(request: Transport, confirm = async () => true) {
  const events = new RuntimeEventApi()
  let snapshot = status
  const transport = vi.fn<Transport>(async (url, init) => {
    if (url.endsWith('/status')) return Response.json(snapshot)
    if (url.includes('?')) return Response.json(pageOf())
    return request(url, init)
  })
  const owner = useRuntimeStatus(transport, [
    'GET /equipment', 'GET /equipment/:id', 'GET /equipment/:id/deletion-impact', 'DELETE /equipment/:id',
    'GET /equipment-setups', 'GET /equipment-setups/:id', 'PATCH /equipment-setups/:id',
    'POST /equipment', 'POST /equipment-setups', 'GET /equipment-setups/:id/deletion-impact', 'DELETE /equipment-setups/:id',
  ])
  const sync = useRuntimeSync(events, owner)
  await owner.refresh()
  const page = mountWithTooltips(EquipmentPage, {
    props: { owner, sync }, global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: confirm } },
  })
  cleanup.push(() => { page.unmount(); sync.dispose() })
  await flushPromises()
  const tree = page.getComponent(EquipmentTree)
  const writes = () => transport.mock.calls.filter(([, init]) => init.method !== 'GET')
  async function reconnect(instance_id: string) {
    events.dispatchEvent(new Event('reconnecting'))
    await flushPromises()
    snapshot = { ...status, runtime_id: 'restarted', storage: { ...status.storage, instance_id } }
    events.dispatchEvent(new Event('reconnected'))
    await flushPromises()
  }
  function deleteDevice() {
    const items = page.getComponent(EquipmentActions).getComponent(Menu).props('items')!
    const item = items.find(entry => 'label' in entry && entry.label === 'Delete permanently')
    if (!item || !('command' in item) || !item.command) throw new Error('Missing delete action')
    return item.command({ item, originalEvent: new MouseEvent('click') })
  }
  return { page, tree, events, reconnect, writes, deleteDevice, transport }
}

it('isolates a group across same-ID libraries and requires confirmation on returning home', async () => {
  const { page, tree, writes, reconnect } = await mountPage(async (_, init) =>
    Response.json(init.method === 'PATCH' ? { ...setup, name: 'Revised', row_version: 2 } : setup))
  tree.vm.$emit('setup', setup.id, page.get('input').element)
  await flushPromises()
  await page.findAll('button').find(button => button.text() === 'Edit')!.trigger('click')
  await page.get('#setup-name').setValue('Revised')
  await reconnect('another-library')
  expect(page.get('form').text()).toContain('data source changed')
  await page.get('form').trigger('submit')
  await reconnect(status.storage.instance_id)
  expect(page.get<HTMLInputElement>('#setup-name').element.value).toBe('Revised')
  expect(writes()).toHaveLength(0)
  expect(page.get('[type=submit]').attributes('disabled')).toBeDefined()
  await page.findAll('button').find(button => button.text() === 'Resume editing')!.trigger('click')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(writes()).toHaveLength(1)
  expect(new Headers(writes()[0][1].headers).get('X-AstroPhoto-Runtime-ID')).toBe('restarted')
})

it('keeps parent and quick-create inputs separate across disconnection', async () => {
  const { page, tree, reconnect, writes } = await mountPage(async () => Response.json(camera))
  tree.vm.$emit('createEquipmentSetup', page.get('input').element)
  await flushPromises()
  await page.get('#setup-name').setValue('Parent')
  await page.get('#pick-camera').trigger('click')
  await flushPromises()
  page.getComponent(EquipmentMemberPicker).vm.$emit('create')
  await flushPromises()
  await page.get('#ap-product_name').setValue('Unsent')
  await reconnect(status.storage.instance_id)
  expect(page.get<HTMLInputElement>('#ap-name').element.value).toBe('Unsent')
  expect(page.getComponent(DeviceForm).get('[type=submit]').attributes('disabled')).toBeDefined()
  await page.getComponent(DeviceForm).get('header button').trigger('click')
  await flushPromises()
  expect(page.get<HTMLInputElement>('#setup-name').element.value).toBe('Parent')
  expect(writes()).toHaveLength(0)
})

it('invalidates an outstanding deletion prompt on a new reference without changing the record version', async () => {
  const decision = deferred<boolean>()
  const ask = vi.fn(() => decision.promise)
  const { page, tree, events, writes, deleteDevice } = await mountPage(async url =>
    Response.json(url.endsWith('/deletion-impact')
      ? { id: camera.id, row_version: 1, allowed: true, counts: {}, blockers: [], confirmation: 'opaque' }
      : camera), ask)
  tree.vm.$emit('open', camera.id, page.get('input').element)
  await flushPromises()
  const pending = deleteDevice()
  await flushPromises()
  expect(ask).toHaveBeenCalledOnce()
  events.change()
  await flushPromises()
  decision.resolve(true)
  await pending
  await flushPromises()
  expect(writes()).toHaveLength(0)
  expect(page.text()).toContain('Confirmation expired')
})

it('keeps a lost delete receipt after leaving the detail and checks only in the original library', async () => {
  let removed = false
  const lost = deferred<Response>()
  const { page, tree, reconnect, writes, deleteDevice } = await mountPage(async (url, init) => {
    if (url.endsWith('/deletion-impact')) return Response.json({
      id: camera.id, row_version: 1, allowed: true, counts: {}, blockers: [], confirmation: 'never-display',
    })
    if (init.method === 'DELETE') {
      removed = true
      return lost.promise
    }
    return removed ? Response.json({ error: { code: 'RESOURCE_NOT_FOUND' } }, { status: 404 }) : Response.json(camera)
  })
  tree.vm.$emit('open', camera.id, page.get('input').element)
  await flushPromises()
  const pending = deleteDevice()
  await flushPromises()
  expect(writes()).toHaveLength(1)
  await page.get('header button').trigger('click')
  lost.reject(new Error('Lost reply'))
  await pending
  await flushPromises()
  expect(page.text()).toContain('Operation unconfirmed')
  expect(page.text()).not.toContain('never-display')
  await reconnect('different-library')
  expect(page.text()).not.toContain('Operation unconfirmed')
  await reconnect(status.storage.instance_id)
  await page.get('.receipt button').trigger('click')
  await flushPromises()
  expect(page.text()).toContain('does not confirm')
  expect(writes()).toHaveLength(1)
})

it('rejects a mismatched recovery reference without reading or resubmitting another device', async () => {
  const { page, tree, writes, transport } = await mountPage(async (route, init) => {
    if (init.method === 'POST') return Response.json({
      error: { code: 'WRITE_UNCONFIRMED', details: { resource_id: 'not-a-canonical-id' } },
    }, { status: 409 })
    throw new Error('Unexpected request ' + route)
  })
  tree.vm.$emit('create', 'camera', page.get('input').element)
  await flushPromises()
  await page.get('#ap-product_name').setValue('Camera')
  await page.get('form').trigger('submit')
  await flushPromises()
  const before = transport.mock.calls.length
  const verify = page.findAll('form [role=alert] button').find(button => button.text() === 'Check save result')
  expect(verify).toBeDefined()
  await verify!.trigger('click')
  await flushPromises()
  expect(page.text()).toContain('Could not check')
  expect(transport.mock.calls).toHaveLength(before)
  await page.get('form').trigger('submit')
  expect(writes()).toHaveLength(1)
})

it.each([false, true])('finishes a delete even if a notification removed its action first (setup=%s)', async group => {
  const record = group ? setup : camera
  const reply = deferred<Response>()
  let removed = false
  const { page, tree, events, writes, deleteDevice } = await mountPage(async (url, init) => {
    if (url.endsWith('/deletion-impact')) return Response.json({
      id: record.id, row_version: 1, allowed: true, counts: {}, blockers: [], confirmation: 'opaque',
    })
    if (init.method === 'DELETE') {
      removed = true
      return reply.promise
    }
    return removed ? Response.json({ error: { code: 'RESOURCE_NOT_FOUND' } }, { status: 404 }) : Response.json(record)
  })
  tree.vm.$emit(group ? 'setup' : 'open', record.id, page.get('input').element)
  await flushPromises()
  const pending = deleteDevice()
  await flushPromises()
  events.change()
  await flushPromises()
  expect(page.findComponent(EquipmentActions).exists()).toBe(false)
  reply.resolve(new Response(null, { status: 204 }))
  await pending
  await flushPromises()
  expect(tree.isVisible()).toBe(true)
  expect(writes()).toHaveLength(1)
})
