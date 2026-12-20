import { flushPromises } from '@vue/test-utils'
import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { h } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { confirmKey } from '@/host/types'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { readyStatus } from '../../../../tests/support/runtimeFixtures'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import type { AssetDetail } from '../model/types'
import AssetLibrary from './AssetLibrary.vue'

const cleanup: (() => void)[] = []
afterEach(() => { for (const release of cleanup.splice(0)) release() })

async function openAsset() {
  const asset: AssetDetail = {
    id: 11, name: 'M31', media_type: 'image', role: 'master', is_calibrated: null, frame_type: 'dark',
    origin: 'imported', row_version: 2, file_count: 1, excluded_count: 0, created_at_utc: '2026-12-01', updated_at_utc: '2026-12-01',
    target: null, captured_at: null, filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: null, filter_name: null, exposure_s: null,
    total_exposure_s: null, unexcluded_exposure_s: null, match: null, notes: null, camera_id: null, primary_optics_id: null,
    equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 80,
  }
  const read = vi.fn(async () => Response.json(asset))
  const navigate = vi.fn()
  const owner = useRuntimeStatus(async (route) => {
    const { pathname, searchParams } = new URL(route, 'http://localhost')
    if (pathname.endsWith('/status')) return Response.json({
      ...readyStatus(), capabilities: Object.fromEntries(['assets', 'asset_relations'].map(key => [key, { available: true }])),
    })
    if (pathname.endsWith('/assets/11')) return read()
    if (pathname.endsWith('/assets/42')) {
      navigate(42)
      return Response.json({ ...asset, id: 42, name: 'Stack' })
    }
    const base = { asset_id: 11, row_version: asset.row_version, items: [], total: 0, next_cursor: null }
    if (pathname.endsWith('/files')) return Response.json({ ...base, excluded_count: 0 })
    if (pathname.endsWith('/provenance')) return Response.json(base)
    if (pathname.endsWith('/references')) {
      if (searchParams.get('relation') === 'derived_result') return Response.json({
        ...base, total: 1, counts: { derived_result: 1 }, items: [{ relation: 'derived_result', id: 42, name: 'Stack' }],
      })
      const more = searchParams.get('after') === 'p+2'
      return Response.json({
        ...base, total: 2, counts: { project: 2 }, next_cursor: more ? null : 'p+2',
        items: [{ relation: 'project', project_id: 5, name: 'Orion', reference_id: more ? 43 : 42,
          folder_id: more ? 2 : 1, folder_path: more ? ['Raw', 'Dark'] : [] }],
      })
    }
    throw new Error('Unexpected route')
  }, ['GET /assets/:id', 'GET /assets/:id/files', 'GET /assets/:id/references', 'GET /assets/:id/provenance'])
  await owner.refresh()
  const sync = useRuntimeSync(undefined, owner)
  const wrapper = mountWithTooltips(AssetLibrary, {
    props: { owner, sync },
    slots: {
      browser: ({ library }: { library: ReturnType<typeof useAssetLibrary> }) =>
        h('button', { onClick: () => library.open(asset) }, 'Open asset'),
    },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: async () => false } },
  })
  cleanup.push(() => { wrapper.unmount(); sync.dispose() })
  await flushPromises()
  async function click(text: string) {
    const button = wrapper.findAll('button').find(item => item.text() === text)
    if (!button) throw new Error('Missing button ' + text + ' in ' + wrapper.text())
    await button.trigger('click')
    await flushPromises()
  }
  await click('Open asset')
  return { wrapper, click, navigate }
}

it('pages project locations separately and navigates only to derived assets', async () => {
  const { wrapper, click, navigate } = await openAsset()
  expect(wrapper.text()).toContain('Project locations (2)')
  await click('Load more')
  expect(wrapper.findAll('.usage p').map(item => item.text())).toEqual(['Orion', 'Orion / Raw / Dark'])
  expect(wrapper.findAll('.usage button')).toHaveLength(1)
  await click('Stack')
  expect(navigate).toHaveBeenCalledExactlyOnceWith(42)
})
