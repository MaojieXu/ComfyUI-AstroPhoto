import { computed, shallowRef } from 'vue'
import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { ApiError } from '@/api/errors'
import { createFrontendI18n } from '@/i18n'
import type { ReadState } from '@/runtime/composables/useRuntimeSync'
import type { AssetDetail, AssetFilters, AssetSummary, Owner, Sync } from '../model/types'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import { deferred } from '../../../../tests/support/runtimeFixtures'
import AssetLibrary from './AssetLibrary.vue'
import AssetsPage from '../AssetsPage.vue'
import '@/styles/index.css'

vi.mock('../services/assetService', () => ({ assetService: vi.fn() }))

const buildAssetSummary = (id: number, name: string): AssetSummary => ({
  id, name, media_type: 'sequence', role: 'capture', is_calibrated: false, frame_type: 'light', origin: 'imported',
  row_version: 1, file_count: 2, excluded_count: 0, created_at_utc: '2026-12-18T00:00:00.000000Z',
  updated_at_utc: '2026-12-18T00:00:00.000000Z', target: 'NGC 7000', captured_at: '2026-12-18T00:00:00.000000Z',
  filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: 'Main Camera', filter_name: 'Ha', exposure_s: 300,
  total_exposure_s: 600, unexcluded_exposure_s: 600, match: null,
})

function runtime() {
  const json = vi.fn()
  const binding = { scope: 'storage', runtimeId: 'runtime', instanceId: 'store' } as const
  const owner = {
    state: computed(() => ({ phase: 'ready', snapshot: {
      status: 'ready', runtime_id: 'runtime', storage: { status: 'ready', instance_id: 'store' },
      mcp: { status: 'stopped' }, capabilities: { assets: { available: true } },
    } })),
    offline: computed(() => false),
    availableStorageTarget: (capability: string) => capability === 'asset_preview' ? undefined : binding,
    client: { json },
  } as unknown as Owner

  const sync = {
    checkIdentity() {}, invalidateScope() {},
    observe<T>(_scope: string, read: (target: { scope: 'storage'; runtimeId: string; instanceId: string }, signal: AbortSignal) => Promise<T>) {
      const state = shallowRef<ReadState<T>>({ phase: 'unavailable' })
      let visible = false
      async function refresh() {
        if (!visible) return
        const controller = new AbortController()
        const target = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
        state.value = { phase: 'loading' }
        try { state.value = { phase: 'ready', data: await read(target, controller.signal) } }
        catch (error) { state.value = { phase: 'failed', error } }
      }
      return {
        state: computed(() => state.value),
        setVisible(value: boolean) { visible = value; if (value) void refresh() },
        refresh,
        accept(data: T) { state.value = { phase: 'ready', data } },
        dispose() { visible = false },
      }
    },
  } as unknown as Sync
  return { owner, sync, binding, json }
}

it.each([
  { selected: 1, status: 'completed', returns: true, kind: 'delete' as const },
  { selected: 2, status: 'completed', returns: false, kind: 'delete' as const },
  { selected: 1, status: 'failed', returns: false, kind: 'delete' as const },
  { selected: 1, status: 'completed', returns: false, kind: 'delete_frame' as const },
  { selected: 1, status: 'completed', returns: false, kind: 'repair' as const },
])('reconciles a detached $status $kind after opening asset $selected', async ({ selected, status, returns, kind }) => {
  const { owner, sync, binding, json } = runtime()
  const buildAssetDetail = (id: number): AssetDetail => ({
    ...buildAssetSummary(id, 'Night ' + id), notes: null, camera_id: null, primary_optics_id: null,
    equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 32,
  })
  const receipts = useAssetFileReceipts(owner, sync)
  const invalidate = vi.spyOn(sync, 'invalidateScope')
  receipts.finish(receipts.begin(binding, buildAssetDetail(1), kind), 31)
  const response = deferred<unknown>()
  json.mockReturnValue(response.promise)
  const module = await import('../services/assetService')
  const service = vi.mocked(module.assetService).mockReturnValue({
    list: async query => query.media_type?.[0] === 'sequence'
      ? { items: [buildAssetDetail(1), buildAssetDetail(2)], total: 2, next_cursor: null }
      : { items: [], total: 0, next_cursor: null },
    detail: async id => buildAssetDetail(id),
    files: async id => ({ asset_id: id, row_version: 1, items: [], total: 0, excluded_count: 0, next_cursor: null }),
    references: async id => ({ asset_id: id, row_version: 1, counts: {}, items: [], total: 0, next_cursor: null }),
    provenance: async id => ({ asset_id: id, items: [], total: 0, next_cursor: null }),
    setup: vi.fn(), update: vi.fn(), setExcluded: vi.fn(),
  })
  const wrapper = mountWithTooltips(AssetLibrary, { attachTo: document.body, props: { owner, sync }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await expect.poll(() => json.mock.calls.length).toBe(1)
    expect(json).toHaveBeenCalledWith('/storage/operations/31', expect.anything())
    expect(page.getByRole('button', { name: 'Check operation status' }).elements()).toHaveLength(0)
    await page.getByRole('tree').getByText('Night ' + selected, { exact: true }).click()
    const heading = page.getByRole('heading', { name: 'Night ' + selected })
    await expect.element(heading).toBeVisible()
    response.resolve({ operation_id: 31, resource_id: 1, kind, status, cleanup_pending: status === 'completed' && kind === 'delete' })
    await expect.poll(() => wrapper.emitted('operationAccepted')).toEqual([[31]])
    if (returns) await expect.element(page.getByRole('tree')).toBeVisible()
    else await expect.element(heading).toBeVisible()
    if (status === 'failed') await expect.element(page.getByText(/Check task #31/)).toBeVisible()
    const hint = page.getByText(/Night 1 .*file cleanup is still pending/)
    expect(invalidate).toHaveBeenCalledTimes(status === 'completed' ? 1 : 0)
    if (status === 'completed' && kind === 'delete') await expect.element(hint).toBeVisible()
    else expect(hint.elements()).toHaveLength(0)
  } finally {
    wrapper.unmount()
    service.mockRestore()
  }
})

it('pages only expanded groups and temporarily reveals search hits', async () => {
  const { owner, sync } = runtime()
  const requests: AssetFilters[] = []
  const module = await import('../services/assetService')
  const service = vi.mocked(module.assetService).mockReturnValue({
    list: async (query: AssetFilters) => {
      requests.push(query)
      if (query.media_type?.[0] !== 'image') return { items: [], total: 0, next_cursor: null }
      const offset = Number(query.after ?? 0)
      const items = Array.from({ length: 50 }, (_, index) => ({
        ...buildAssetSummary(offset + index + 1, 'M42 light ' + (offset + index)), media_type: 'image' as const,
      }))
      return { items, total: 150, next_cursor: offset < 100 ? String(offset + 50) : null }
    },
    setup: vi.fn(), detail: vi.fn(), files: vi.fn(), references: vi.fn(), provenance: vi.fn(), update: vi.fn(), setExcluded: vi.fn(),
  })
  const wrapper = mountWithTooltips(AssetLibrary, { attachTo: document.body, props: { owner, sync }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    const panel = wrapper.element as HTMLElement
    panel.style.height = '420px'
    const search = page.getByPlaceholder('Search…')
    const hit = page.getByText('M42 light 0', { exact: true })
    await expect.element(page.getByRole('tree').getByText('Images')).toBeVisible()
    for (let i = 0; i < 6; i++) await new Promise<number>(resolve => requestAnimationFrame(resolve))
    await search.fill('M42')
    await expect.poll(() => requests.filter(query => query.q === 'M42').length).toBeGreaterThanOrEqual(3)
    await expect.element(page.getByRole('tree').getByText('Images')).toBeVisible()
    expect(requests.filter(query => !query.q && query.after)).toEqual([])
    await expect.element(hit).toBeVisible()
    await search.fill('')
    await expect.poll(() => requests.filter(query => !query.q && !query.after).length).toBe(6)
    await expect.poll(() => hit.elements().length).toBe(0)
  } finally {
    wrapper.unmount()
    service.mockRestore()
  }
})

it('auto-pages assets and exposes the same summary to pointer and keyboard users', async () => {
  const { owner, sync } = runtime()
  const first = buildAssetSummary(1, 'Ha first night')
  const second = buildAssetSummary(2, 'Ha second night')
  const video: AssetSummary = { ...first, id: 3, name: 'Jupiter', media_type: 'video', file_count: 1 }
  let pendingRequestSignal: AbortSignal | undefined
  let rejectFirst = true
  const module = await import('../services/assetService')
  type FrameQuery = NonNullable<Parameters<ReturnType<typeof module.assetService>['files']>[2]>
  const reads: FrameQuery[] = []
  const requests: AssetFilters[] = []
  const service = vi.mocked(module.assetService).mockReturnValue({
    list: async (query: AssetFilters) => {
      requests.push(query)
      if (query.media_type?.[0] === 'video') return { items: [video], total: 1, next_cursor: null }
      if (query.media_type?.[0] === 'image') return { items: [{ ...first, media_type: 'image', id: 55, name: 'Light A' }], total: 1, next_cursor: null }
      return query.after
        ? { items: [second], total: 2, next_cursor: null }
        : { items: [first], total: 2, next_cursor: 'next-page' }
    },
    detail: async (id: number) => ({ ...(id === 3 ? video : id === 55 ? { ...first, id, media_type: 'image', name: 'Light A', file_count: 1 } : first), notes: null, camera_id: null, primary_optics_id: null,
      equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 32 }),
    files: async (id: number, version: number, query: FrameQuery, signal: AbortSignal) => {
      if (id === 2) {
        pendingRequestSignal = signal
        return new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason), { once: true }))
      }
      reads.push(query)
      if (query.start_position === 0 && rejectFirst) {
        rejectFirst = false
        throw new ApiError({ kind: 'http', code: 'INVALID_REQUEST', requestId: 'frame-read' })
      }
      const second = query.after || query.start_position === 5
      const name = second ? 'second.fit' : 'first.fit'
      return { asset_id: id, row_version: version, total: 2, excluded_count: 1,
        items: [{ file_id: second ? 42 : 17, position: second ? 5 : 0, name, stored_filename: name.replace('.fit', '.zarr'), excluded: !!second,
          file_format: 'zarr', size_bytes: 16, read_state: 'unchecked' }], next_cursor: second ? null : 'later' }
    },
    references: async (id: number) => ({ asset_id: id, row_version: 1, counts: {}, items: id === 55 ? [{ name: 'Ha first night', relation: 'derived_result', id: 1 }] : [], total: id === 55 ? 1 : 0, next_cursor: null }),
    provenance: async (_id: number, _signal?: AbortSignal, cursor?: string) => ({
      asset_id: _id, items: [{ name: cursor ? 'Blue frame' : 'Red frame', source_asset_id: 55, source_deleted: !!cursor, position: cursor ? 1 : 0 }],
      total: 2, next_cursor: cursor ? null : 'next-source',
    }),
    update: async () => ({ ...first, notes: null, camera_id: null, primary_optics_id: null,
      equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 32 }),
    setExcluded: async () => ({ asset_id: 1, file_id: 1, row_version: 2, excluded: true, excluded_count: 1 }),
  } as never)

  const original = globalThis.IntersectionObserver
  class ImmediateIntersectionObserver {
    constructor(private readonly callback: IntersectionObserverCallback) {}
    observe(target: Element) { queueMicrotask(() => this.callback([{ isIntersecting: true, target } as IntersectionObserverEntry], this as unknown as IntersectionObserver)) }
    disconnect() {}
    unobserve() {}
    takeRecords() { return [] }
    root = null
    rootMargin = ''
    thresholds = [0]
  }
  vi.stubGlobal('IntersectionObserver', ImmediateIntersectionObserver)
  // Keep the narrow tree and allow room for the detached card outside its right edge.
  const viewport = [window.innerWidth, window.innerHeight] as const
  await page.viewport(800, 900)
  const wrapper = mountWithTooltips(AssetLibrary, { attachTo: document.body, props: { owner, sync }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    const panel = wrapper.element as HTMLElement
    panel.style.width = '224px'
    await expect.element(page.getByText('Ha first night', { exact: true })).toBeVisible()
    await expect.element(page.getByText('Ha second night', { exact: true })).toBeVisible()
    expect(requests.some(request => request.after === 'next-page')).toBe(true)
    const row = page.getByText('Ha first night', { exact: true }).element().closest('[role="treeitem"]') as HTMLElement
    expect(row.getBoundingClientRect().height).toBe(36)
    const nextRow = page.getByText('Ha second night', { exact: true }).element().closest('[role="treeitem"]') as HTMLElement
    expect(row.getBoundingClientRect().bottom).toBeLessThanOrEqual(nextRow.getBoundingClientRect().top)
    row.focus()
    await expect.element(page.getByText('NGC 7000', { exact: true })).toBeVisible()
    const tooltip = page.getByRole('tooltip')
    await expect.element(tooltip.getByText('Ha first night', { exact: true })).toBeVisible()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await expect.poll(() => tooltip.elements().length).toBe(0)
    nextRow.dispatchEvent(new PointerEvent('pointerenter', { pointerType: 'mouse' }))
    await expect.element(tooltip.getByText('Ha second night', { exact: true })).toBeVisible()
    wrapper.get('[data-tree-scroll]').element.dispatchEvent(new Event('scroll'))
    await expect.poll(() => tooltip.elements().length).toBe(0)
    row.dispatchEvent(new PointerEvent('pointerenter', { pointerType: 'touch' }))
    await wrapper.vm.$nextTick()
    expect(tooltip.elements()).toHaveLength(0)
    expect(reads).toHaveLength(0)
    const otherArrow = page.getByRole('button', { name: 'Ha second night', exact: true })
    await otherArrow.click()
    await expect.poll(() => pendingRequestSignal?.aborted).toBe(false)
    await otherArrow.click()
    await expect.poll(() => pendingRequestSignal?.aborted).toBe(true)
    const arrow = page.getByRole('button', { name: 'Ha first night', exact: true })
    await arrow.click()
    await expect.element(page.getByText('first.fit', { exact: true })).toBeVisible()
    await page.getByRole('tree').getByText('Load more').click()
    await expect.element(page.getByText('second.fit', { exact: true })).toBeVisible()
    expect(reads[1].after).toBe('later')
    const frameRow = page.getByRole('tree').getByText('second.fit', { exact: true })
    await page.getByRole('tree').getByText('first.fit', { exact: true }).hover()
    await frameRow.hover()
    await expect.element(tooltip.getByText('2 / 2')).toBeVisible()
    await expect.element(tooltip.getByText('Excluded', { exact: true })).toBeVisible()
    const firstFrame = page.getByRole('tree').getByText('first.fit', { exact: true })
    ;(firstFrame.element().closest('[role="treeitem"]') as HTMLElement).focus()
    await expect.element(tooltip.getByText('1 / 2')).toBeVisible()
    expect(reads).toHaveLength(2)
    await frameRow.click()
    await expect.element(page.getByText('Preview unavailable')).toBeVisible()
    await expect.poll(() => reads.at(-1)?.start_position).toBe(5)
    await page.getByRole('button', { name: 'Back', exact: true }).click()
    await firstFrame.click()
    await expect.element(page.getByText(/Could not load the files/)).toBeVisible()
    await expect.element(page.getByRole('heading', { name: 'Ha first night' })).toBeVisible()
    await page.getByRole('button', { name: 'Retry', exact: true }).click()
    await expect.element(page.getByText(/1.*first.fit|first.fit/).first()).toBeVisible()
    expect(reads.at(-1)?.start_position).toBe(0)
    await page.getByRole('button', { name: 'Back', exact: true }).click()
    await firstFrame.hover()
    await expect.element(tooltip.getByText('1 / 2')).toBeVisible()
    await arrow.click()
    await expect.poll(() => tooltip.elements().length).toBe(0)
    await expect.poll(() => page.getByText('first.fit', { exact: true }).elements().length).toBe(0)
    await page.getByRole('tree').getByText('Videos').click()
    await page.getByText('Jupiter', { exact: true }).click()
    await expect.element(page.getByText('Video preview coming soon')).toBeVisible()
    expect(wrapper.find('video, canvas').exists()).toBe(false)
    await page.getByRole('button', { name: 'Back', exact: true }).click()
    const findToolbarButton = (name: string) => page.getByRole('button', { name, exact: true })
    await findToolbarButton('Filter assets').click()
    await page.getByText('Capture settings', { exact: true }).click()
    await page.getByLabelText('Exposure (s)', { exact: true }).fill('300')
    await page.getByLabelText('Set temperature (°C)', { exact: true }).fill('-10')
    await findToolbarButton('Apply').click()
    await expect.poll(() => requests.some(query => 'exposure_s' in query && query.exposure_s === 300 && 'temperature_c' in query && query.temperature_c === -10)).toBe(true)
    await findToolbarButton('Filter assets').click()
    await page.getByText('Clear filters').click()
    await findToolbarButton('Sort').click()
    expect(page.getByText('Create sequence from images').query()).toBeNull()
    await page.getByText('Name', { exact: true }).click()
    await expect.poll(() => requests.some(request => 'sort' in request && request.sort === 'name' && 'direction' in request && request.direction === 'asc')).toBe(true)
    await findToolbarButton('Add assets').click()
    await page.getByText('Create sequence from images').click()
    await expect.element(findToolbarButton('Create sequence')).toBeDisabled()
    await page.getByText('Light A', { exact: true }).click()
    await expect.element(findToolbarButton('Create sequence')).toBeEnabled()
    await findToolbarButton('Cancel').click()
    await page.getByPlaceholder('Search…').fill('Ha')
    await page.getByRole('button', { name: 'Filter assets' }).click()
    await page.getByText('Frame type', { exact: true }).click()
    await page.getByText('Light', { exact: true }).click()
    await expect.element(page.getByRole('tree')).toBeVisible()
    expect(panel.scrollWidth).toBeLessThanOrEqual(panel.clientWidth + 1)
    await page.getByRole('button', { name: 'Filter assets' }).click()
    await expect.poll(() => requests.some(query => 'frame_type' in query && JSON.stringify(query.frame_type) === '["light"]')).toBe(true)
    await page.getByRole('tree').getByText('Ha first night', { exact: true }).click()
    await expect.element(page.getByText(/32 B/)).toBeVisible()
    const sources = page.getByRole('heading', { name: 'Direct sources' }).element().closest('section')!
    await page.elementLocator(sources).getByRole('button', { name: 'Load more' }).click()
    await expect.element(page.getByText(/Blue frame/)).toBeVisible()
    expect(page.getByRole('button', { name: /Blue frame/ }).query()).toBeNull()
    await findToolbarButton('Red frame').click()
    await expect.element(page.getByRole('heading', { name: 'Light A' })).toBeVisible()
    await expect.element(page.getByText('Preview unavailable')).toBeVisible()
    await findToolbarButton('Back').click()
    await expect.element(page.getByRole('heading', { name: 'Ha first night' })).toBeVisible()
    await expect.element(page.getByText('Red frame')).toBeVisible()
    await page.getByRole('button', { name: 'Back', exact: true }).click()
    await expect.element(page.getByPlaceholder('Search…')).toHaveValue('Ha')
    await page.getByRole('button', { name: 'Remove filter: Light' }).click()
    await expect.element(page.getByPlaceholder('Search…')).toHaveValue('Ha')
    expect(panel.scrollWidth).toBeLessThanOrEqual(panel.clientWidth + 1)
  } finally {
    wrapper.unmount()
    service.mockRestore()
    vi.unstubAllGlobals()
    if (original) vi.stubGlobal('IntersectionObserver', original)
    await page.viewport(...viewport)
  }
})

it.each(['local', 'external', 'offline'])('handles %s disappearance without replaying a write', async mode => {
  const { owner, sync, binding, json } = runtime()
  const record: AssetDetail = {
    ...buildAssetSummary(9, 'Orion'), notes: null, camera_id: null, primary_optics_id: null,
    equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 32,
  }
  const receipts = useAssetFileReceipts(owner, sync)
  const module = await import('../services/assetService')
  const service = vi.mocked(module.assetService).mockReturnValue({
    list: async query => ({ items: query.media_type?.[0] === 'sequence' ? [record] : [], total: 1, next_cursor: null }),
    detail: async () => { throw new ApiError({ kind: 'http', code: 'RESOURCE_NOT_FOUND', status: 404 }) },
    files: vi.fn(), references: vi.fn(), provenance: vi.fn(), setup: vi.fn(), update: vi.fn(), setExcluded: vi.fn(),
  })
  const done = { operation_id: 12, kind: 'delete', resource_id: 9, status: 'completed', cleanup_pending: false }
  if (mode === 'offline') json.mockRejectedValueOnce(new Error('offline'))
  else json.mockResolvedValueOnce({ ...done, status: 'running' })
  json.mockResolvedValue(done)
  if (mode !== 'external') receipts.finish(receipts.begin(binding, record, 'delete'), 12)
  const wrapper = mountWithTooltips(AssetLibrary, { attachTo: document.body, props: { owner, sync }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await page.getByRole('tree').getByText('Orion', { exact: true }).click()
    if (mode === 'offline') await page.getByRole('button', { name: 'Check operation status' }).click()
    await expect.element(page.getByRole('tree')).toBeVisible()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(json.mock.calls.map(call => call[0])).toEqual(mode === 'external' ? [] : ['/storage/operations/12', '/storage/operations/12'])
  } finally {
    wrapper.unmount()
    service.mockRestore()
  }
})

it.each([224, 388, 560])('keeps the asset scrollbar at the panel edge at %ipx', async width => {
  const { owner, sync } = runtime()
  const asset = buildAssetSummary(1, 'M31')
  const module = await import('../services/assetService')
  const service = vi.mocked(module.assetService).mockReturnValue({
    list: async query => query.media_type?.[0] === 'sequence'
      ? { items: [asset], total: 1, next_cursor: null } : { items: [], total: 0, next_cursor: null },
    detail: async () => ({ ...asset, notes: 'M31'.repeat(1200), camera_id: null, primary_optics_id: null,
      equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 32 }),
    files: async () => ({ asset_id: 1, row_version: 1, items: [], total: 0, excluded_count: 0, next_cursor: null }),
    references: async id => ({ asset_id: id, row_version: 1, counts: {}, items: [], total: 0, next_cursor: null }),
    provenance: async id => ({ asset_id: id, items: [], total: 0, next_cursor: null }),
    setup: vi.fn(), update: vi.fn(), setExcluded: vi.fn(),
  })
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.cssText = '--border: #444; --muted-foreground: #999;'
  const panel = document.createElement('div')
  panel.className = 'ap-panel'
  panel.style.cssText = 'height: 460px; padding-bottom: 0; box-sizing: border-box; width:' + width + 'px'
  document.body.append(root)
  root.append(panel)
  const wrapper = mountWithTooltips(AssetsPage, { attachTo: panel, props: { owner, sync }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    // Vue Test Utils inserts a mount element between the panel and the page.
    wrapper.element.parentElement!.style.height = '100%'
    await page.getByRole('tree').getByText('M31', { exact: true }).click()
    await expect.element(page.getByRole('heading', { name: 'M31' })).toBeVisible()
    const detail = wrapper.get('.detail-view').element as HTMLElement
    const heading = detail.querySelector('header')!
    const top = heading.getBoundingClientRect().top
    expect(getComputedStyle(detail).scrollbarWidth).toBe('thin')
    expect(getComputedStyle(detail).scrollbarGutter).toBe('auto')
    expect(detail.getBoundingClientRect().right).toBeCloseTo(panel.getBoundingClientRect().right)
    expect(detail.getBoundingClientRect().right - heading.getBoundingClientRect().right).toBeGreaterThanOrEqual(8)
    expect(detail.scrollWidth).toBe(detail.clientWidth)
    expect(panel.scrollWidth).toBe(panel.clientWidth)
    expect(panel.scrollHeight).toBe(panel.clientHeight)
    expect(getComputedStyle(detail.closest('.assets')!).overflowY).toBe('visible')
    detail.scrollTop = detail.scrollHeight
    expect(detail.scrollTop).toBeGreaterThan(0)
    expect(heading.getBoundingClientRect().top).toBeCloseTo(top)
  } finally {
    wrapper.unmount()
    root.remove()
    service.mockRestore()
  }
})
