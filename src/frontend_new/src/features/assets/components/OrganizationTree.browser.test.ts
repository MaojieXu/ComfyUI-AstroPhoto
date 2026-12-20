import { effectScope, ref } from 'vue'
import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { deferred, readyStatus } from '../../../../tests/support/runtimeFixtures'
import { useAssetLibrary } from '../composables/useAssetLibrary'
import type { AssetSummary } from '../model/types'
import OrganizationTree, { type OrganizationGroup } from './OrganizationTree.vue'
import AssetPicker from './AssetPicker.vue'
import '@/styles/index.css'

const cleanup: (() => void)[] = []
afterEach(() => { for (const release of cleanup.splice(0).reverse()) release() })

function summary(id: number, name: string, media_type: AssetSummary['media_type'] = 'image'): AssetSummary {
  return {
    id, name, media_type, role: 'capture', is_calibrated: null, frame_type: null, origin: 'imported',
    row_version: id, file_count: 1, excluded_count: 0, created_at_utc: '2026-01-01', updated_at_utc: '2026-01-01',
    target: null, captured_at: null, filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: null, filter_name: null, exposure_s: null,
    total_exposure_s: null, unexcluded_exposure_s: null, match: null,
  }
}

function assets(items: AssetSummary[], next_cursor: string | null = null) {
  return Response.json({ items, total: 2, next_cursor })
}

async function setup(read: (url: URL) => Response | Promise<Response>) {
  const status = { ...readyStatus(), capabilities: { assets: { available: true } } }
  const owner = useRuntimeStatus(async route => route.endsWith('/status') ? Response.json(status) : read(new URL(route, location.origin)),
    ['GET /assets', 'GET /assets/:id/files'])
  await owner.refresh()
  const sync = useRuntimeSync(undefined, owner)
  const scope = effectScope()
  const library = scope.run(() => useAssetLibrary(owner, sync, ref(false), false))!
  const global = { plugins: [createFrontendI18n('en')] }
  cleanup.push(() => { scope.stop(); sync.dispose() })
  function tree(groups: OrganizationGroup[]) {
    const wrapper = mount(OrganizationTree, {
      attachTo: document.body, global, props: { groups, owner, sync, library, active: true },
    })
    cleanup.push(() => wrapper.unmount())
    const list = wrapper.get('[data-tree-scroll]').element as HTMLElement
    list.style.height = '280px'
    list.style.width = '260px'
    return { wrapper, list }
  }
  return { owner, sync, global, library, tree, status }
}

it('pages nested folders on demand and expands identical sequences independently at each position', async () => {
  const requests: URL[] = []
  const series = summary(7, 'M31 sequence', 'sequence')
  const { tree, library } = await setup(url => {
    requests.push(url)
    if (url.pathname.endsWith('/files')) return Response.json({
      asset_id: 7, row_version: 7, total: 1, excluded_count: 0, next_cursor: null,
      items: [{ file_id: 4, position: 0, name: 'M31.fit', stored_filename: 'frame.fit', file_format: 'fits',
        size_bytes: 20, read_state: 'unchecked', media_properties: {}, conversion: {} }],
    })
    if (url.searchParams.get('project_folder_id') === '2' && !url.searchParams.has('after'))
      return assets([summary(5, 'Ha')], 'cursor+1')
    return assets([series])
  })
  const { wrapper, list } = tree([{ key: 'root', label: 'Project', filters: { project_folder_id: 1 },
    children: [{ key: 'folder', label: 'Child', filters: { project_folder_id: 2 } }] }])
  const rows = page.getByRole('tree')
  await expect.element(rows.getByText('Project')).toBeVisible()
  expect(requests).toHaveLength(0)
  await rows.getByText('Project').click()
  await expect.element(rows.getByText('M31 sequence')).toBeVisible()
  expect(requests).toHaveLength(1)
  await rows.getByText('Child').click()
  await rows.getByText('Load more').click()
  const toggles = rows.getByRole('button', { name: 'M31 sequence' })
  await expect.poll(() => toggles.elements().length).toBe(2)
  expect(requests[2].searchParams.get('after')).toBe('cursor+1')
  await toggles.nth(0).click()
  await expect.element(rows.getByText('M31.fit')).toBeVisible()
  await toggles.nth(1).click()
  await expect.poll(() => rows.getByText('M31.fit').elements().length).toBe(2)
  await toggles.nth(0).click()
  await expect.poll(() => rows.getByText('M31.fit').elements().length).toBe(1)
  await rows.getByText('M31.fit').hover()
  await expect.element(page.getByRole('tooltip').getByText('1 / 1')).toBeVisible()
  list.style.height = '120px'
  list.scrollTop = list.scrollHeight
  await rows.getByText('M31.fit').click()
  const offset = list.scrollTop
  expect(offset).toBeGreaterThan(0)
  expect(library.selectedMatch.value).toMatchObject({ file_id: 4, position: 0 })
  await wrapper.setProps({ active: false })
  if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
  list.scrollTop = 0
  library.back()
  await wrapper.setProps({ active: true })
  await expect.poll(() => list.scrollTop).toBe(offset)
  await expect.poll(() => document.activeElement?.querySelector('[data-asset-key]')?.textContent).toBe('M31.fit')
  expect(requests).toHaveLength(5)
})

it('discards a late continuation after the same group switches folder', async () => {
  const pending = deferred<Response>()
  const { tree } = await setup(url => {
    if (url.searchParams.get('project_folder_id') === '2') return assets([summary(3, 'Current')])
    return url.searchParams.has('after') ? pending.promise : assets([summary(1, 'Original')], 'next')
  })
  const groups = (project_folder_id: number) => [{ key: 'night', label: 'Night', filters: { project_folder_id } }]
  const { wrapper } = tree(groups(1))
  await page.getByText('Night').click()
  await page.getByText('Load more').click()
  await wrapper.setProps({ groups: groups(2) })
  await expect.element(page.getByText('Current')).toBeVisible()
  pending.resolve(assets([summary(2, 'Late')]))
  await new Promise(resolve => requestAnimationFrame(resolve))
  expect(wrapper.text()).not.toMatch(/Late|Original/)
})

it('selects whole assets across pages, keeps versions and clears the selection after a storage change', async () => {
  const first = summary(1, 'Orion', 'video')
  const second = summary(2, 'Orion', 'sequence')
  const { owner, sync, global, status } = await setup(url =>
    url.searchParams.has('after') ? assets([second]) : assets([first], 'next'))
  const wrapper = mount(AssetPicker, { attachTo: document.body, props: { owner, sync }, global })
  cleanup.push(() => wrapper.unmount())
  await page.getByRole('checkbox', { name: /#1/ }).click()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByRole('checkbox', { name: /#2/ }).click()
  await page.getByRole('button', { name: 'Previous' }).click()
  await expect.element(page.getByRole('checkbox', { name: /#1/ })).toBeChecked()
  const select = page.getByRole('button', { name: 'Select assets' })
  await select.click()
  expect(wrapper.emitted('select')).toEqual([[[first, second]]])
  status.storage.instance_id = crypto.randomUUID()
  await owner.refresh()
  await expect.element(select).toBeDisabled()
  await page.getByRole('button', { name: 'Cancel' }).click()
  expect(wrapper.emitted('cancel')).toHaveLength(1)
})

it('keeps subfolders accessible without fetching known empty branches and retries unknown membership', async () => {
  const reads: string[] = []
  const { tree } = await setup(url => {
    reads.push(url.search)
    return reads.length === 1 ? new Response(null, { status: 503 }) : Response.json({ items: [], total: 0, next_cursor: null })
  })
  const { list } = tree([
    { key: 'project', label: 'Project', count: 2, directCount: 0, filters: { project_folder_id: 1 },
      children: [{ key: 'sub', label: 'Subfolder', count: 0, filters: { project_folder_id: 2 } }] },
    { key: 'empty', label: 'Empty night', count: 0, filters: { project_folder_id: 3 } },
    { key: 'unknown', label: 'Project root', filters: { project_id: 1 } },
  ])
  const arrow = (key: string) => list.querySelector('[data-asset-key="' + key + '"]')?.closest('[role=treeitem]')?.querySelector('.tree-expander i')
  await page.getByText('Project', { exact: true }).click()
  await expect.element(page.getByText('Subfolder')).toBeVisible()
  expect(arrow('project')).toBeTruthy()
  expect(arrow('sub')).toBeNull()
  expect(arrow('empty')).toBeNull()
  await page.getByText('Empty night').click()
  expect(reads).toHaveLength(0)
  await page.getByText('Project root').click()
  await page.getByText('Retry', { exact: true }).click()
  await expect.poll(() => arrow('unknown')).toBeNull()
  expect(reads).toHaveLength(2)
  expect(reads.every(query => query.includes('project_id=1'))).toBe(true)
})
