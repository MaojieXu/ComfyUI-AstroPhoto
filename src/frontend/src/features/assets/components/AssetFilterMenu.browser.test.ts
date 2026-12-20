import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { ref } from 'vue'
import { expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import AssetFilterMenu from './AssetFilterMenu.vue'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import type { Owner, Sync } from '../model/types'
import '@/styles/index.css'

const { visible } = vi.hoisted(() => ({ visible: vi.fn() }))
vi.mock('../composables/useAssetEquipmentOptions', async () => {
  const { ref, watch } = await import('vue')
  return { useAssetEquipmentOptions: (_owner: unknown, _sync: unknown, active: import('vue').Ref<boolean>) => {
    watch(active, enabled => { if (enabled) visible() })
    return {
      equipment: ref({ phase: 'ready', data: { cameras: [{ id: 201, name: 'Main', product_name: 'ASI', status: 'inactive' }], optics: [], filters: [] } }),
      setups: ref({ phase: 'ready', data: [] }),
    }
  } }
})

it('keeps multi-select open, loads equipment on demand and resets without losing search', async () => {
  const { innerWidth, innerHeight } = window
  await page.viewport(1000, 720)
  const library = {
    parameters: ref({}), query: ref('M31'), order: ref('original'), frameTypes: ref<string[]>([]), roles: ref([]), calibrationStates: ref([]),
    origin: ref(), cameraId: ref(), primaryOpticsId: ref(), setupId: ref(), filterIds: ref([]),
    capturedFrom: ref(), capturedBefore: ref(),
    clearFilters() { library.frameTypes.value = []; library.cameraId.value = undefined },
  }
  const wrapper = mountWithTooltips(AssetFilterMenu, { attachTo: document.body, props: {
    library: library as unknown as ReturnType<typeof useAssetLibrary>, media: [], open: false, disabled: false,
    owner: {} as Owner, sync: {} as Sync,
  }, global: { plugins: [createFrontendI18n('en')] } })
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const choose = (label: string) => page.getByText(label, { exact: true }).click()
  try {
    await button('Filter assets').click()
    expect(library.query.value).toBe('M31')
    await choose('Frame type')
    await expect.poll(() => [...document.querySelectorAll('.resource-menu')].map(el => getComputedStyle(el).scrollbarWidth))
      .toEqual(['thin', 'thin'])
    await choose('Light')
    await choose('Dark')
    expect(library.frameTypes.value).toEqual(['light', 'dark'])
    expect(visible).not.toHaveBeenCalled()
    await userEvent.keyboard('{Escape}')
    await choose('Equipment')
    await expect.poll(() => visible.mock.calls.length).toBe(1)
    await page.getByPlaceholder('Search equipment by name or model…').fill('ASI')
    await page.getByText(/Main · ASI/).click()
    expect(library.cameraId.value).toBe(201)
    await userEvent.keyboard('{Escape}')
    await choose('Clear filters')
    expect(library.frameTypes.value).toEqual([])
    expect(library.cameraId.value).toBeUndefined()
    expect(library.query.value).toBe('M31')
    await button('Filter assets').click()
    await choose('Capture settings')
    await button('Help for Gain').hover()
    await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent('The camera gain used during capture.')
    expect(library.parameters.value).toEqual({})
    await userEvent.keyboard('{Escape}')
    await choose('Capture time')
    await choose('Custom range')
    await wrapper.vm.$nextTick()
    const fields = document.querySelectorAll<HTMLInputElement>('input[type=datetime-local]')
    for (const [i, time] of ['2026-01-02T10:00', '2026-01-01T10:00'].entries()) {
      fields[i].value = time
      fields[i].dispatchEvent(new Event('input', { bubbles: true }))
    }
    await expect.element(button('Apply')).toBeDisabled()
    expect(library.capturedFrom.value).toBeUndefined()
    fields[1].value = '2026-01-03T10:00'
    fields[1].dispatchEvent(new Event('input', { bubbles: true }))
    await button('Apply').click()
    expect(library.capturedBefore.value).toBe(new Date('2026-01-03T10:00').toISOString())
  } finally {
    wrapper.unmount()
    await page.viewport(innerWidth, innerHeight)
  }
})
