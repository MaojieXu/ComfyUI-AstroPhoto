import { flushPromises } from '@vue/test-utils'
import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { computed, effectScope, ref } from 'vue'
import { afterEach, expect, it } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { useAssetLibrary } from '../composables/useAssetLibrary'
import type { AssetDetail, Owner } from '../model/types'
import { parseAssetSetup } from '../schemas/assetSetupSchema'
import AssetEquipmentFields from './AssetEquipmentFields.vue'

const cleanup: (() => void)[] = []
afterEach(() => { for (const release of cleanup.splice(0)) release() })

function device(id: number, equipment_type: string, name: string, status = 'active') {
  return { id, equipment_type, name, row_version: id + 1, product_name: name, status }
}

async function edit(overrides: Partial<AssetDetail> = {}) {
  const asset: AssetDetail = {
    id: 37, name: 'M42', media_type: 'image', role: 'capture', is_calibrated: false, frame_type: 'light', origin: 'imported',
    row_version: 8, file_count: 1, excluded_count: 0, created_at_utc: '2026-01-01', updated_at_utc: '2026-01-01',
    target: null, captured_at: null, filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: null, filter_name: null, exposure_s: null,
    total_exposure_s: null, unexcluded_exposure_s: null, match: null, notes: null,
    camera_id: null, primary_optics_id: null, equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null,
    read_state: 'unchecked', size_bytes: 100, ...overrides,
  }
  const camera = device(1, 'camera', 'Main')
  const members = [camera, device(2, 'optical_accessory', 'Reducer'), device(3, 'filter', 'Ha'), device(4, 'filter', 'OIII')]
  const devices = [...members, device(5, 'camera', 'Retired', 'inactive'), device(6, 'filter', 'Ha')]
  const group = {
    id: 9, name: 'Rig', status: 'active', row_version: 12, summary: { camera: 'Main' },
    components: members.map(equipment => ({ role: equipment.equipment_type, equipment })),
  }
  const target = { scope: 'storage', runtimeId: 'run', instanceId: 'store' }
  const requests: string[] = []
  const writes: unknown[] = []
  const capabilities = Object.fromEntries(['assets', 'equipment', 'equipment_setups', 'asset_edit'].map(name => [name, { available: true }]))
  const owner = {
    availableStorageTarget: () => target, storageTarget: () => target, dispose() {},
    state: computed(() => ({ phase: 'ready', snapshot: { capabilities } })), offline: ref(false),
    client: {
      async json(path: string, options: { body?: unknown; parse?: (data: unknown) => unknown }) {
        requests.push(path)
        if (options.body) {
          writes.push(options.body)
          throw new Error('Version conflict')
        }
        if (path === '/assets/37') return options.parse?.(asset)
        if (path === '/equipment-setups/9') return options.parse?.(group)
        const type = new URL(path, 'http://localhost').searchParams.get('type')
        const items = path.startsWith('/equipment-setups?') ? [group] : devices.filter(item => item.equipment_type === type)
        return { items, total: items.length, next_cursor: null }
      },
    },
  } as unknown as Owner
  const scope = effectScope()
  const sync = useRuntimeSync(undefined, owner)
  const library = scope.run(() => useAssetLibrary(owner, sync, ref(true)))!
  cleanup.push(() => { scope.stop(); sync.dispose() })
  library.open(asset)
  await flushPromises()
  library.edit()
  const editor = library.equipment
  const wrapper = mountWithTooltips(AssetEquipmentFields, { props: { editor, disabled: false }, global: { plugins: [createFrontendI18n('en')] } })
  cleanup.push(() => wrapper.unmount())
  async function expand() {
    editor.opened = true
    await flushPromises()
  }
  return { wrapper, library, editor, requests, writes, expand, group, camera, sync, asset, target }
}

it('sends only a changed title using the version at edit start and keeps a rejected draft', async () => {
  const { library, writes, requests, asset, sync } = await edit({ camera_id: 5 })
  expect(library.draft.value.name).toBe('M42')
  library.draft.value.name = 'Orion'
  asset.row_version++
  sync.invalidateScope('library')
  await flushPromises()
  await library.save()
  expect(requests.some(path => path.startsWith('/equipment'))).toBe(false)
  expect(writes).toEqual([{ name: 'Orion', expected_version: 8 }])
  expect(library.editing.value).toBe(true)
  expect(library.draft.value.name).toBe('Orion')
})

it('retains a non-member filter with a matching name and binds only actual setup members after correction', async () => {
  const { wrapper, editor, writes, library, expand } = await edit({ filter_id: 6 })
  await expand()
  await wrapper.get('[value="setup"]').trigger('click')
  await wrapper.get('select[aria-label="Equipment group"]').setValue('9')
  await flushPromises()
  expect(wrapper.text()).toContain('Reducer')
  expect(editor.selection.filter_id).toBe(6)
  expect(editor.error).toBe('assetFilterOutsideSetup')
  await library.save()
  expect(writes).toEqual([])
  await wrapper.findAll('select')[1].setValue('3')
  await library.save()
  expect(writes).toEqual([{
    expected_version: 8, equipment_setup_id: 9, filter_id: 3,
    equipment_basis: { setup_version: 12, devices: [{ id: 1, row_version: 2 }, { id: 2, row_version: 3 }, { id: 3, row_version: 4 }] },
  }])
})

it('requires explicit history for a retired camera and clears the flag on another edit', async () => {
  const { wrapper, library, editor, expand, writes } = await edit()
  await expand()
  const select = wrapper.get('select[aria-label="Camera"]')
  expect(select.get('option[value="5"]').attributes('disabled')).toBeDefined()
  await wrapper.get('[aria-label="Help for Use historical equipment"]').trigger('click')
  expect(editor.historical).toBe(false)
  await wrapper.get('[role=switch]').trigger('click')
  await select.setValue('5')
  await wrapper.get('[role=switch]').trigger('click')
  await library.save()
  expect(writes).toEqual([])
  await wrapper.get('[role=switch]').trigger('click')
  await library.save()
  expect(writes).toEqual([{ expected_version: 8, historical: true, camera_id: 5, equipment_basis: { devices: [{ id: 5, row_version: 6 }] } }])
  library.edit()
  expect(editor.historical).toBe(false)
})

it('allows clearing a setup and every device without reusing a setup version or selecting a filter', async () => {
  const { editor, writes, library, expand } = await edit({ camera_id: 1, equipment_setup_id: 9 })
  await expand()
  expect(editor.selection.filter_id).toBeNull()
  editor.selection.equipment_setup_id = null
  expect(editor.selection.camera_id).toBe(1)
  editor.selection.camera_id = null
  await library.save()
  expect(writes).toEqual([{ expected_version: 8, equipment_setup_id: null, camera_id: null, equipment_basis: { devices: [] } }])
})

it('blocks silent version replacement after an equipment event and rejects another store', async () => {
  const { editor, library, camera, writes, expand, sync, target } = await edit()
  await expand()
  editor.selection.camera_id = 1
  camera.row_version++
  sync.invalidateScope('equipment')
  await flushPromises()
  expect(editor.changed).toBe(true)
  await library.save()
  expect(writes).toEqual([])
  editor.review()
  expect(editor.blocked).toBe(false)
  target.instanceId = 'other'
  await library.save()
  expect(writes).toEqual([])
})

it('rejects inconsistent role, duplicate identities and missing versions in a setup', async () => {
  const { group } = await edit()
  expect(() => parseAssetSetup(group, 8)).toThrow()
  expect(() => parseAssetSetup({ ...group, row_version: null }, 9)).toThrow()
  expect(() => parseAssetSetup({ ...group, components: [...group.components, group.components[1]] }, 9)).toThrow()
  group.components[1].role = 'filter'
  expect(() => parseAssetSetup(group, 9)).toThrow()
})
