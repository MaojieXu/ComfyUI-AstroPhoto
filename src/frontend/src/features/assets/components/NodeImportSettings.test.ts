import { shallowMount } from '@vue/test-utils'
import { ref } from 'vue'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import type { Owner, Sync } from '../model/types'
import AssetImportDetails from './AssetImportDetails.vue'
import NodeImportSettings from './NodeImportSettings.vue'

function mountSettings(value: string, folder = false) {
  const sync = {
    observe: () => ({ state: ref({ phase: 'ready', data: [] }), setVisible: vi.fn(), dispose: vi.fn() }),
  } as unknown as Sync
  return shallowMount(NodeImportSettings, {
    props: { owner: {} as Owner, sync, folder, value, disabled: false },
    global: { plugins: [createFrontendI18n('en')], renderStubDefaultSlot: true },
  })
}

it.each([
  [false, { name: 'Flat' }, 'result'],
  [false, { catalog: { name: 'Dark', asset_type: 'master_frame', master_type: 'dark' } }, 'result'],
  [false, { catalog: { name: 'Old', role: 'capture' } }, 'result'],
  [false, { catalog: { name: 'Old', role: 'unknown' } }, 'result'],
  [true, { catalog: { name: 'Old', role: 'capture' } }, 'intermediate'],
  [true, { catalog: { name: 'Old', role: 'master' } }, 'intermediate'],
  [true, { catalog: { name: 'Old', role: null } }, 'intermediate'],
] as const)('resets invalid settings before re-entry (folder=%s, value=%j)', async (folder, value, expected) => {
  const form = mountSettings(JSON.stringify(value), folder)
  expect(form.get('[role="alert"]').text()).toBeTruthy()
  expect(form.emitted('save')).toBeUndefined()
  const flow = form.getComponent(AssetImportDetails).props('flow')
  expect(flow.name).toBe('')
  flow.name = 'Reentered'
  await form.get('footer button-stub:last-child').trigger('click')
  const [saved] = form.emitted<[string]>('save')![0]
  expect(JSON.parse(saved).catalog).toMatchObject({ name: 'Reentered', role: expected })
})

it.each([
  [false, 'intermediate', ['result', 'intermediate', 'master']],
  [true, 'result', ['intermediate', 'result']],
] as const)('limits roles and preserves an explicit choice for folder=%s', async (folder, role, allowed) => {
  const form = mountSettings(JSON.stringify({ catalog: { name: 'Stage', role } }), folder)
  expect(form.getComponent(AssetImportDetails).props('nodeRoles')).toEqual(allowed)
  await form.get('footer button-stub:last-child').trigger('click')
  expect(JSON.parse(form.emitted<[string]>('save')![0][0]).catalog.role).toBe(role)
})

it.each(['', '{"catalog":{"name":"Sequence"}}'])('defaults a sequence to intermediate for %j', value => {
  const form = mountSettings(value, true)
  expect(form.getComponent(AssetImportDetails).props('flow').role).toBe('intermediate')
})

it.each(['', '{"catalog":{"name":"Result"}}'])('defaults an image to result for %j', value => {
  const form = mountSettings(value)
  expect(form.find('[role="alert"]').exists()).toBe(false)
  expect(form.getComponent(AssetImportDetails).props('flow')).toMatchObject({ role: 'result' })
})

it('round-trips a master frame and keeps the historical equipment choice', async () => {
  const form = mountSettings(JSON.stringify({ catalog: { role: 'master', frame_type: 'dark',
    name: 'Master Dark', camera_id: 7, historical: true } }))
  expect(form.getComponent(AssetImportDetails).props('flow')).toMatchObject({
    role: 'master', frameType: 'dark', name: 'Master Dark', cameraId: 7, historical: true,
  })
  await form.get('footer button-stub:last-child').trigger('click')
  const [saved] = form.emitted<[string]>('save')![0]
  expect(JSON.parse(saved)).toMatchObject({ catalog: { role: 'master', frame_type: 'dark', camera_id: 7, historical: true } })
})
