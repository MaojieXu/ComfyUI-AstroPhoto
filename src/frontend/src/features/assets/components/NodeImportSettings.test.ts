import { shallowMount } from '@vue/test-utils'
import { ref } from 'vue'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import type { Owner, Sync } from '../model/types'
import AssetImportDetails from './AssetImportDetails.vue'
import NodeImportSettings from './NodeImportSettings.vue'

it('round-trips a legacy master frame and keeps the historical equipment choice', async () => {
  const sync = {
    observe: () => ({ state: ref({ phase: 'ready', data: [] }), setVisible: vi.fn(), dispose: vi.fn() }),
  } as unknown as Sync
  const value = JSON.stringify({ catalog: { kind: 'image_result', asset_type: 'master_frame', master_type: 'dark',
    name: 'Master Dark', camera_id: 7, historical: true } })
  const form = shallowMount(NodeImportSettings, {
    props: { owner: {} as Owner, sync, folder: false, value, disabled: false },
    global: { plugins: [createFrontendI18n('en')], renderStubDefaultSlot: true },
  })
  expect(form.getComponent(AssetImportDetails).props('flow')).toMatchObject({
    role: 'master', frameType: 'dark', name: 'Master Dark', cameraId: 7, historical: true,
  })
  await form.get('footer button-stub:last-child').trigger('click')
  const [saved] = form.emitted<[string]>('save')![0]
  expect(JSON.parse(saved)).toMatchObject({ catalog: { role: 'master', frame_type: 'dark', camera_id: 7, historical: true } })
})
