import { flushPromises } from '@vue/test-utils'
import { mountWithTooltips } from '../support/mountWithTooltips'
import { afterEach, expect, it, vi } from 'vitest'
import { confirmKey } from '@/host/types'
import { createFrontendI18n } from '@/i18n'
import type { Transport } from '@/api/types'
import EquipmentPage from '@/features/equipment/EquipmentPage.vue'
import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import EquipmentTree from '@/features/equipment/components/EquipmentTree.vue'
import EquipmentMemberPicker from '@/features/equipment/components/EquipmentMemberPicker.vue'
import { camera, connect, pageOf, setup } from '../support/equipmentFixtures'
import { deferred } from '../support/runtimeFixtures'

const cleanup: (() => void)[] = []
afterEach(() => cleanup.splice(0).forEach(stop => stop()))

async function render(transport: Transport) {
  const { owner, sync, events } = await connect(transport)
  const page = mountWithTooltips(EquipmentPage, {
    props: { owner, sync }, attachTo: document.body,
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: async () => true } },
  })
  cleanup.push(() => { page.unmount(); sync.dispose() })
  await flushPromises()
  const tree = page.getComponent(EquipmentTree)
  async function edit() {
    await page.findAll('button').find(button => button.text() === 'Edit')!.trigger('click')
    await flushPromises()
  }
  return { page, tree, events, edit }
}

it('suspends six hidden queries and reconciles the catalog once on return after a burst', async () => {
  const transport = vi.fn<Transport>(async route => Response.json(route.endsWith('/' + camera.id) ? camera : pageOf()))
  const { page, tree, events } = await render(transport)
  const lists = () => transport.mock.calls.filter(([route]) => route.includes('?'))
  expect(lists()).toHaveLength(6)
  tree.vm.$emit('open', camera.id, page.get('input').element)
  await flushPromises()
  expect(page.get('header').text()).toContain(camera.name)
  events.change()
  events.change()
  events.change()
  await flushPromises()
  expect(lists()).toHaveLength(6)
  expect(transport.mock.calls.filter(([route]) => route.endsWith('/' + camera.id))).toHaveLength(2)
  await page.get('header button').trigger('click')
  await flushPromises()
  expect(lists()).toHaveLength(12)
})

it('does not publish a late save over a newer external change during the view transition', async () => {
  const write = deferred<Response>()
  let current = camera
  const transport = vi.fn<Transport>(async (route, init) => {
    if (init.method === 'PATCH') return write.promise
    return Response.json(route.endsWith('/' + camera.id) ? current : pageOf())
  })
  const { page, tree, events, edit } = await render(transport)
  tree.vm.$emit('open', camera.id, page.get('input').element)
  await flushPromises()
  await edit()
  await page.get('#ap-name').setValue('Local')
  await page.get('form').trigger('submit')
  current = { ...camera, row_version: 3, name: 'Remote' }
  events.change()
  await flushPromises()
  expect(page.get<HTMLInputElement>('#ap-name').element.value).toBe('Local')
  write.resolve(Response.json({ ...camera, row_version: 2, name: 'Local' }))
  await flushPromises()
  expect(page.get('header').text()).toContain('Remote')
  expect(transport.mock.calls.filter(([, init]) => init.method === 'PATCH')).toHaveLength(1)
})

it('requeries an open picker with the same filter and discards an obsolete result', async () => {
  const previous = deferred<Response>()
  let searches = 0
  const { page, tree, events } = await render(async route => {
    if (route.includes('q=ASI')) {
      searches++
      return searches === 1 ? previous.promise : Response.json(pageOf({ ...camera, name: 'New camera' }))
    }
    return Response.json(pageOf())
  })
  tree.vm.$emit('createEquipmentSetup', page.get('input').element)
  await flushPromises()
  await page.get('#pick-camera').trigger('click')
  await flushPromises()
  const picker = page.getComponent(EquipmentMemberPicker)
  picker.getComponent({ name: 'SearchInput' }).vm.$emit('search', 'ASI')
  await flushPromises()
  expect(searches).toBe(1)
  events.change()
  previous.resolve(Response.json(pageOf(camera)))
  await flushPromises()
  expect(searches).toBe(2)
  expect(picker.text()).toContain('New camera')
  expect(picker.text()).not.toContain('Main')
})

it.each(['inactive', 'missing', 'role', 'failed'])('retains unsaved member identity after %s and blocks submission', async mode => {
  const transport = vi.fn<Transport>(async route => {
    if (route.endsWith('/' + camera.id)) {
      if (mode === 'failed') throw new Error('Offline')
      if (mode === 'missing') return Response.json({ error: { code: 'RESOURCE_NOT_FOUND' } }, { status: 404 })
      return Response.json(mode === 'role' ? { ...camera, equipment_type: 'filter', row_version: 2 }
        : { ...camera, status: 'inactive', row_version: 2 })
    }
    return Response.json(pageOf(camera))
  })
  const { page, tree, events } = await render(transport)
  tree.vm.$emit('createEquipmentSetup', page.get('input').element)
  await flushPromises()
  await page.get('#setup-name').setValue('Pending')
  await page.get('#pick-camera').trigger('click')
  await flushPromises()
  await page.get('.options button').trigger('click')
  await flushPromises()
  expect(page.get('button[type=submit]').attributes('disabled')).toBeUndefined()
  events.change()
  await flushPromises()
  expect(page.get('#pick-camera').text()).toContain('Main')
  expect(page.get<HTMLInputElement>('#setup-name').element.value).toBe('Pending')
  expect(page.get('form [role=alert]').text()).toContain({
    inactive: 'inactive', role: 'type changed', missing: 'no longer exists', failed: 'Could not verify',
  }[mode])
  expect(page.get('button[type=submit]').attributes('disabled')).toBeDefined()
  await page.get('form').trigger('submit')
  expect(transport.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true)
})

it('refreshes current members without changing the draft or requiring a setup version bump', async () => {
  let current = setup
  const transport = vi.fn<Transport>(async route => Response.json(route.endsWith('/' + setup.id) ? current : pageOf()))
  const { page, tree, events, edit } = await render(transport)
  tree.vm.$emit('setup', setup.id, page.get('input').element)
  await flushPromises()
  await edit()
  await page.get('#setup-name').setValue('Draft')
  current = { ...setup, summary: { ...setup.summary, camera: 'Renamed' },
    components: [{ role: 'camera', position: 0, equipment: { ...camera, name: 'Renamed', status: 'inactive', row_version: 2 } }] }
  events.change()
  await flushPromises()
  expect(page.get('#pick-camera').text()).toContain('Renamed')
  expect(page.get('form').text()).toContain('Inactive')
  expect(page.get<HTMLInputElement>('#setup-name').element.value).toBe('Draft')
  expect(page.get('button[type=submit]').attributes('disabled')).toBeUndefined()
  expect(transport.mock.calls.some(([route]) => route.endsWith('/' + camera.id))).toBe(false)
})

it('keeps stale setup details read-only on a failed refresh and removes deleted data', async () => {
  let response = 200
  const { page, tree, events } = await render(async route => {
    if (!route.endsWith('/' + setup.id)) return Response.json(pageOf())
    return response === 200 ? Response.json(setup) : Response.json({ error: { code: 'RESOURCE_NOT_FOUND' } }, { status: response })
  })
  tree.vm.$emit('setup', setup.id, page.get('input').element)
  await flushPromises()
  response = 503
  events.change()
  await flushPromises()
  expect(page.text()).toContain('Showing the last available data')
  expect(page.get('header').text()).toContain('SHO')
  expect(page.findAll('button').find(button => button.text() === 'Edit')!.attributes('disabled')).toBeDefined()
  response = 404
  events.change()
  await flushPromises()
  expect(page.text()).toContain('no longer available')
  expect(page.find('header').exists()).toBe(false)
})

it('isolates an external group edit and offers a copy without overwriting the name or current selection', async () => {
  let current = setup
  const transport = vi.fn<Transport>(async route => Response.json(route.endsWith('/' + setup.id) ? current : pageOf()))
  const { page, tree, events, edit } = await render(transport)
  tree.vm.$emit('setup', setup.id, page.get('input').element)
  await flushPromises()
  await edit()
  await page.get('#setup-name').setValue('My draft')
  current = { ...setup, name: 'Remote change', row_version: 2 }
  events.change()
  await flushPromises()
  expect(page.get('#pick-camera').text()).toContain(camera.name)
  expect(page.get<HTMLInputElement>('#setup-name').element.value).toBe('My draft')
  expect(page.get('form [role=alert]').text()).toContain('Save as')
  await page.get('form').trigger('submit')
  expect(transport.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true)
})

it('retains the second page and cursor when returning from a clean detail', async () => {
  const second = { ...camera, id: 2, name: 'Second' }
  const transport = vi.fn<Transport>(async route => {
    if (route.endsWith('/' + second.id)) return Response.json(second)
    if (!route.includes('type=camera') || route.includes('after=third')) return Response.json(pageOf())
    const later = route.includes('after=second')
    return Response.json({ ...pageOf(later ? second : camera), total: 3, next_cursor: later ? 'third' : 'second' })
  })
  const { page, tree } = await render(transport)
  const list = tree.props('list')
  list.load('camera', true)
  await flushPromises()
  tree.vm.$emit('open', second.id, page.get('input').element)
  await flushPromises()
  await page.get('header button').trigger('click')
  await flushPromises()
  expect(list.sections.value.find(row => row.group === 'camera')?.page?.items.map(row => row.id)).toEqual([camera.id, second.id])
  expect(transport.mock.calls.filter(([route]) => route.includes('type=camera'))).toHaveLength(2)
  list.load('camera', true)
  await flushPromises()
  expect(transport.mock.calls.at(-1)![0]).toContain('after=third')
})

it.each([true, false])('retains the saved setup or rechecks its unknown write without notification (unknown=%s)', async unknown => {
  const saved = { ...setup, name: 'Updated rig', row_version: 2 }
  let written = false
  const transport = vi.fn<Transport>(async (route, init) => {
    if (init.method === 'PATCH') {
      written = true
      return unknown ? Response.json({ error: { code: 'WRITE_UNCONFIRMED' } }, { status: 409 }) : Response.json(saved)
    }
    if (!route.endsWith('/' + setup.id)) return Response.json(pageOf())
    if (written && !unknown) return new Response(null, { status: 503 })
    return Response.json(written ? saved : setup)
  })
  const { page, tree, edit } = await render(transport)
  tree.vm.$emit('setup', setup.id, page.get('input').element)
  await flushPromises()
  await edit()
  await page.get('#setup-name').setValue(saved.name)
  await page.get('form').trigger('submit')
  await flushPromises()
  if (unknown) {
    await page.get('form [role=alert] button').trigger('click')
    await flushPromises()
    await page.get('form header button').trigger('click')
    await flushPromises()
  }
  expect(page.get('header').text()).toContain(saved.name)
  expect(transport.mock.calls.filter(([, init]) => init.method === 'PATCH')).toHaveLength(1)
  if (!unknown) expect(transport.mock.calls.filter(([url]) => url.endsWith('/' + setup.id))).toHaveLength(2)
})

it('shows retry instead of stale members in a refreshed tree', async () => {
  let failed = false
  const { tree, events } = await render(async route => {
    if (route.endsWith('/' + setup.id)) return failed ? new Response(null, { status: 503 }) : Response.json(setup)
    return Response.json(route.includes('equipment-setups') ? pageOf(setup) : pageOf())
  })
  tree.props('list').expanded.value = ['combinations', 'combinations/' + setup.id]
  await flushPromises()
  const member = () => (tree.getComponent(TreeExplorerV2).props() as { root: TreeEntry }).root.children?.[0].children?.[0].children?.[0]
  expect(member()?.label).toBe(camera.name)
  failed = true
  events.change()
  await flushPromises()
  expect(member()?.label).toBe('Retry')
  expect(member()?.data).not.toHaveProperty('deviceId')
  failed = false
  tree.props('details').retry(setup.id)
  await flushPromises()
  expect(member()?.label).toBe(camera.name)
})
