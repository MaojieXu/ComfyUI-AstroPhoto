import { checkFormWidths } from '../../../../tests/support/formLayout'
import { computed, nextTick, ref } from 'vue'
import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import { confirmKey } from '@/host/types'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import type { Owner } from '../model/types'
import AssetImportPage from './AssetImportPage.vue'
import '@/styles/index.css'

const { preview, commit, submitted, upload, lookup, cancelPreview } = vi.hoisted(() => ({
  preview: vi.fn(),
  commit: vi.fn(),
  lookup: vi.fn(),
  cancelPreview: vi.fn(),
  upload: vi.fn(async (_file: File, _signal: AbortSignal, id: string) => ({ upload_id: id })),
  submitted: [] as Record<string, unknown>[],
}))

vi.mock('@/api/media/mediaService', () => ({
  mediaService: () => ({
    upload,
    capabilities: async () => ({ items: ['image', 'sequence'].map(media_type => ({ source_format: 'fits', media_type, import: 'supported' })) }),
    preview,
    readPlan: vi.fn(),
    commit,
    lookup,
    cancelPreview,
    releaseUploads: vi.fn(),
  }),
}))

function importPlan(id: string, initialValues: Record<string, unknown> | null) {
  return {
    preview_id: id, state: 'ready', media_type: 'sequence', ignored_count: 0, input_file_count: 1,
    planned_asset_count: 1, allowed: true, blockers: [], warnings: [],
    initial_values: initialValues, prefill_sources: [{ asset_id: 12, row_version: 4 }],
    items: [{ source_index: 0, unit_index: 0, name: 'M42.fit', asset_name: 'M42', action: 'copy', estimated_output_bytes: 2048, warnings: [], blockers: [] }],
    total: 1, next_cursor: null,
  }
}

function openPage(librarySource: boolean, instanceId = ref('store'), previousOwner?: Owner,
  options: { appendTarget?: { asset_id: number; expected_version: number } } = {}) {
  if (!previousOwner) commit.mockReset().mockResolvedValue({ operation_id: 21, kind: 'import', status: 'queued' })

  const target = computed(() => ({ scope: 'storage' as const, runtimeId: 'runtime', instanceId: instanceId.value }))
  const owner = {
    state: computed(() => ({ phase: 'ready', snapshot: {
      status: 'ready', runtime_id: 'runtime', storage: { status: 'ready', instance_id: instanceId.value },
      mcp: { status: 'stopped' }, capabilities: {  },
    } })),
    offline: computed(() => false),
    availableStorageTarget: (capability: string) => ['asset_library_copy', 'asset_import', 'asset_append', 'tasks'].includes(capability) ? target.value : undefined,
    storageTarget: () => target.value,
    client: { json: vi.fn(async (path: string) => {
      throw new Error('Unexpected request: ' + path)
    }) },
  } as unknown as Owner
  const sync = useRuntimeSync(undefined, previousOwner ?? owner)
  return mountWithTooltips(AssetImportPage, {
    attachTo: document.body,
    props: {
      owner: previousOwner ?? owner, sync, ...options, initialMediaType: 'sequence', sourceSummary: 'Combine selected images',
      sourceOverride: librarySource ? { kind: 'images', items: [{ asset_id: 12, expected_version: 4 }] } : undefined,
    },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: vi.fn() } },
  })
}

it('keeps the copy scope and checks edited metadata automatically before submitting', async () => {
  submitted.splice(0)
  preview.mockReset()
    .mockImplementation(async (input: Record<string, unknown>) => {
      submitted.push(input)
      return submitted.length === 1
        ? importPlan('preview-1', { frame_type: 'light', role: 'capture', is_calibrated: true, notes: 'Source note', capture_fields: { exposure_s: 300, offset: 20 } })
        : importPlan('preview-2', null)
    })
  const wrapper = openPage(true)

  try {
    await expect.element(page.getByText(/Asset #12 · version 4/)).toBeVisible()
    expect(wrapper.findAll('header li')).toHaveLength(2)
    expect(wrapper.get('[aria-current=step]').text()).toBe('1Review files')
    expect(wrapper.text()).not.toContain('M42 · Copy')
    await page.getByRole('button', { name: 'Next' }).click()
    expect(wrapper.get('[aria-current=step]').text()).toBe('2Enter details')
    expect(wrapper.find('input[aria-label="Gain"]').exists()).toBe(false)
    await page.getByText('More capture settings', { exact: true }).click()
    await expect.element(page.getByRole('spinbutton', { name: 'Gain', exact: true })).toBeVisible()
    const panel = wrapper.element as HTMLElement
    panel.classList.add('astrophoto-ui')
    const gain = wrapper.get<HTMLInputElement>('input[aria-label="Gain"]').element
    gain.focus()
    checkFormWidths(panel)
    expect(document.activeElement).toBe(gain)
    await page.getByRole('spinbutton', { name: 'Gain', exact: true }).fill('0')
    await userEvent.keyboard('{Tab}')
    await page.getByText('More capture settings', { exact: true }).click()
    await page.getByText('More capture settings', { exact: true }).click()
    expect(wrapper.get('input[aria-label="Gain"]').element).toBe(gain)
    expect(wrapper.findAll('.calibration > div button')).toHaveLength(4)
    await page.getByRole('button', { name: 'Help for Gain', exact: true }).hover()
    await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent('The camera gain used during capture.')
    await userEvent.keyboard('{Escape}')
    expect(commit).not.toHaveBeenCalled()
    const offset = page.getByRole('spinbutton', { name: 'Offset', exact: true })
    await offset.fill('')
    await userEvent.keyboard('{Enter}')
    await expect.element(offset).toHaveValue('')
    await page.getByText('Advanced', { exact: true }).click()
    await page.getByRole('textbox', { name: 'Asset notes' }).fill('Updated note')
    await expect.element(page.getByText('Calibrated', { exact: true })).toBeVisible()
    await expect.element(page.getByText(/2\.0 KiB/)).toBeVisible()
    await page.getByRole('button', { name: 'Create sequence' }).click()
    await expect.poll(() => submitted.length).toBe(2)
    expect(submitted[1].notes).toBe('Updated note')
    expect(submitted[1].capture_fields).toMatchObject({ gain: 0, exposure_s: 300, offset: null })
    expect(submitted[1].source).toEqual({ kind: 'plan', preview_id: 'preview-1', indices: [0] })
    expect(commit).toHaveBeenCalledWith('preview-2', expect.any(String), expect.any(AbortSignal))
  } finally {
    wrapper.unmount()
  }
})

it('keeps a thousand browser selections editable before the first upload', async () => {
  upload.mockClear()
  const wrapper = openPage(false)
  try {
    const el = wrapper.element as HTMLElement
    Object.assign(el.style, { width: '332px', height: '650px' })
    const transfer = new DataTransfer()
    for (let i = 0; i < 1000; i++) transfer.items.add(new File(['x'], 'frame-' + i + '.fit'))
    await wrapper.get('.drop').trigger('drop', { dataTransfer: transfer })
    const search = wrapper.get<HTMLInputElement>('.file-tools input')
    await search.setValue('frame-999.fit')
    await page.getByRole('button', { name: 'Remove frame-999.fit' }).click()
    await expect.poll(() => wrapper.get('.filled').text()).toContain('999')
    expect(upload).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
  }
})

it('combines picker batches and drops, resolves duplicates, filters and clears before upload', async () => {
  const wrapper = openPage(false)
  const el = wrapper.element as HTMLElement
  const data = (...names: string[]) => {
    const transfer = new DataTransfer()
    for (const name of names) transfer.items.add(new File(['x'], name, { lastModified: 123 }))
    return transfer
  }
  const picker = wrapper.get<HTMLInputElement>('input[type=file]')
  const pick = async (...names: string[]) => {
    picker.element.files = data(...names).files
    await picker.trigger('change')
  }
  const names = () => wrapper.findAll('.file-name').map(row => row.text())
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  try {
    upload.mockClear()
    Object.assign(el.style, { width: '420px', height: '720px' })
    await pick('file10.fit', 'file2.fit')
    await pick('file1.fit', 'file2.fit')
    await expect.element(button('Add files')).toBeVisible()
    await expect.poll(names).toEqual(['file2.fit', 'file10.fit', 'file1.fit'])
    await button('Add anyway').click()
    await wrapper.get('.drop').trigger('drop', { dataTransfer: data('third.fit') })
    await pick()
    await expect.poll(names).toEqual(['file2.fit', 'file10.fit', 'file1.fit', 'file2.fit', 'third.fit'])
    await button('Remove file10.fit').click()
    await expect.poll(names).toEqual(['file2.fit', 'file1.fit', 'file2.fit', 'third.fit'])
    const rows = wrapper.findAll('[role=treeitem]')
    const transfer = data()
    await rows[3].get('[draggable=true]').trigger('dragstart', { dataTransfer: transfer })
    await rows[0].get('.file-name').trigger('drop', { dataTransfer: transfer })
    await expect.poll(() => names()[0]).toBe('third.fit')
    for (const width of [280, 360, 440, 760]) {
      el.style.width = width + 'px'
      for (const block of el.querySelectorAll<HTMLElement>('.drop, .source, .file-tools'))
        expect(block.scrollWidth).toBeLessThanOrEqual(block.clientWidth + 1)
    }
    const dialog = vi.spyOn(picker.element, 'click').mockImplementation(() => {})
    await button('More actions').click()
    await page.getByRole('menuitem', { name: 'Choose again' }).click()
    expect(dialog).toHaveBeenCalledOnce()
    await pick()
    expect(names()).toHaveLength(4)
    await button('More actions').click()
    await page.getByRole('menuitem', { name: 'Choose again' }).click()
    await pick('new.fit')
    await expect.poll(names).toEqual(['new.fit'])
    await button('Add files').click()
    await pick('another.fit')
    await expect.poll(names).toEqual(['new.fit', 'another.fit'])
    await button('More actions').click()
    await page.getByRole('menuitem', { name: 'Clear list' }).click()
    await expect.element(button('Choose files')).toBeVisible()
    expect(upload).not.toHaveBeenCalled()
    await expect.poll(names).toEqual([])
  } finally {
    wrapper.unmount()
  }
})

it('uploads only on request and retains ordered files when rechecking the final sequence name', async () => {
  const names = ['Light1.fit', 'Light2.fit', 'Light10.fit']
  const base = importPlan('first', null)
  const items = names.map((name, source_index) => ({ ...base.items[0], name, source_index }))
  const changed = { ...base, prefill_sources: [], preview_id: 'ordered', items: [items[2], items[0]], total: 2, input_file_count: 2 }
  preview.mockReset()
    .mockResolvedValueOnce({ ...base, prefill_sources: [], state: 'blocked', allowed: false, blockers: ['unsupported_format', 'image_structure_conflict'],
      items: [items[0], { ...items[1], action: 'blocked', blockers: ['unsupported_format'] }, items[2]], total: 3, input_file_count: 3 })
    .mockResolvedValueOnce(changed)
    .mockResolvedValueOnce({ ...changed, preview_id: 'renamed', items: changed.items.map(item => ({ ...item, asset_name: 'Lights' })) })
  const wrapper = openPage(false)
  try {
    await page.getByRole('button', { name: 'Help for Import as', exact: true }).click()
    await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent('A sequence groups images into one asset. Single images are registered separately.')
    await userEvent.keyboard('{Escape}')
    const files = new DataTransfer()
    for (const name of [...names].reverse()) files.items.add(new File(['1'], name))
    const picker = wrapper.get<HTMLInputElement>('input[type=file]')
    picker.element.files = files.files
    await picker.trigger('change')
    expect(upload).not.toHaveBeenCalled()
    await page.getByRole('button', { name: 'Check files' }).click()
    await expect.element(page.getByText(/1 affected file/)).toBeVisible()
    expect(wrapper.find('.file-tools .pi-info-circle').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('first TIFF page')
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
    await page.getByRole('button', { name: 'Remove Light2.fit' }).click()
    await page.getByRole('button', { name: 'More actions for Light10.fit' }).click()
    await page.getByRole('menuitem', { name: 'Move Light10.fit up' }).click()
    await page.getByRole('button', { name: 'Check updated selection' }).click()
    expect(preview.mock.calls[1][0].source).toEqual({ kind: 'plan', preview_id: 'first', indices: [2, 0] })
    await page.getByRole('button', { name: 'Enter details' }).click()
    await page.getByRole('textbox', { name: 'Sequence name' }).fill('Lights')
    await page.getByRole('button', { name: 'Import sequence' }).click()
    expect(upload.mock.calls.map(([file]) => file.name)).toEqual(names)
    expect(preview.mock.calls[2][0]).toMatchObject({
      name: 'Lights', source: { kind: 'plan', preview_id: 'ordered', indices: [2, 0] },
    })
    expect(commit).toHaveBeenCalledExactlyOnceWith('renamed', expect.any(String), expect.any(AbortSignal))
  } finally {
    wrapper.unmount()
  }
})

it('shows a conflict in a retained draft until the other page verifies its own submission', async () => {
  preview.mockReset().mockResolvedValueOnce(importPlan('retained', { role: 'capture' }))
    .mockResolvedValueOnce(importPlan('other', { role: 'capture' }))
  lookup.mockReset().mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce({ kind: 'import', operation_id: 19 })
  const first = openPage(true)
  try {
    const draft = page.elementLocator(first.element)
    await draft.getByRole('button', { name: 'Next' }).click()
    const submit = draft.getByRole('button', { name: 'Create sequence' })
    await expect.element(submit).toBeEnabled()
    const other = openPage(true, ref('store'), first.props('owner'))
    try {
      await expect.poll(() => other.text()).toContain('Review files')
      const origin = page.getByRole('region', { name: 'Create sequence' }).nth(1)
      commit.mockRejectedValueOnce(new Error('Offline'))
      await origin.getByRole('button', { name: 'Next' }).click()
      await origin.getByRole('button', { name: 'Create sequence' }).click()
      await expect.poll(() => first.get('[role="alert"]').text()).toContain('Another import is awaiting confirmation')
      await expect.element(submit).toBeDisabled()
      await page.getByRole('button', { name: 'Check operation status' }).click()
      await expect.poll(() => other.emitted('accepted')).toEqual([[19, true]])
    } finally {
      other.unmount()
    }
    expect(first.emitted('accepted')).toBeUndefined()
    expect(first.emitted('close')).toBeUndefined()
    await expect.element(submit).toBeEnabled()
    await submit.click()
    expect(commit).toHaveBeenLastCalledWith('retained', expect.any(String), expect.any(AbortSignal))
  } finally {
    first.unmount()
  }
})

it('reopens an uncertain import for lookup without starting another preview or submission', async () => {
  preview.mockReset().mockResolvedValue(importPlan('first', { role: 'capture' }))
  lookup.mockReset().mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce({ kind: 'import', operation_id: 22 })
  cancelPreview.mockReset()
  const first = openPage(true)
  const owner = first.props('owner')
  try {
    commit.mockRejectedValueOnce(new Error('Offline'))
    await page.getByRole('button', { name: 'Next' }).click()
    await page.getByRole('button', { name: 'Create sequence' }).click()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeEnabled()
    await first.get('header button').trigger('click')
    expect(first.emitted('close')).toHaveLength(1)
  } finally {
    first.unmount()
  }
  const reopened = openPage(true, ref('store'), owner)
  try {
    expect(reopened.text()).not.toContain('Combine selected images')
    await page.getByRole('button', { name: 'Check operation status' }).click()
    await expect.poll(() => reopened.emitted('accepted')).toEqual([[22, true]])
    expect(lookup).toHaveBeenLastCalledWith('import', commit.mock.calls[0][1], undefined, expect.any(AbortSignal))
    expect(preview).toHaveBeenCalledTimes(1)
    expect(commit).toHaveBeenCalledTimes(1)
    expect(cancelPreview).not.toHaveBeenCalled()
  } finally {
    reopened.unmount()
  }
})

it('hides the old draft and its actions when the active library changes', async () => {
  const instance = ref('first')
  preview.mockReset().mockResolvedValueOnce(importPlan('old', null))
  const wrapper = openPage(true, instance)
  try {
    await expect.element(page.getByText(/Asset #12 · version 4/)).toBeVisible()
    instance.value = 'second'
    await nextTick()
    expect(wrapper.get('[role="alert"]').text()).toContain('The library changed')
    expect(wrapper.text()).not.toContain('M42.fit')
    expect(page.getByRole('button', { name: 'Next' }).query()).toBeNull()
    expect(commit).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
  }
})

it('accepts dropped files and pauses on a server-adjusted destination without re-uploading', async () => {
  upload.mockClear()
  const plan = importPlan('first', null)
  preview.mockReset().mockResolvedValueOnce(plan).mockResolvedValueOnce({
    ...plan, preview_id: 'changed', items: [{ ...plan.items[0], asset_name: 'M42 (2)' }],
  })
  const wrapper = openPage(false)
  try {
    const transfer = new DataTransfer()
    transfer.items.add(new File(['pixels'], 'M42.fit'))
    await wrapper.get('.drop').trigger('drop', { dataTransfer: transfer })
    expect(upload).not.toHaveBeenCalled()
    await page.getByRole('button', { name: 'Check files' }).click()
    await page.getByRole('button', { name: 'Enter details' }).click()
    await page.getByRole('textbox', { name: 'Sequence name' }).fill('M42')
    await page.getByRole('button', { name: 'Import sequence' }).click()
    await expect.element(page.getByText('Save as M42 (2)')).toBeVisible()
    expect(commit).not.toHaveBeenCalled()
    await page.getByRole('button', { name: 'Enter details' }).click()
    await page.getByRole('button', { name: 'Import sequence' }).click()
    expect(upload).toHaveBeenCalledTimes(1)
    expect(commit).toHaveBeenCalledExactlyOnceWith('changed', expect.any(String), expect.any(AbortSignal))
  } finally {
    wrapper.unmount()
  }
})

it('displays upload progress without disabled fields and cancels the active upload', async () => {
  upload.mockClear()
  let finish!: (result: { upload_id: string }) => void
  upload.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  const wrapper = openPage(false)
  try {
    const data = new DataTransfer()
    data.items.add(new File(['a'], 'image.fit'))
    await wrapper.get('.drop').trigger('drop', { dataTransfer: data })
    await page.getByRole('button', { name: 'Check files' }).click()
    await expect.element(page.getByRole('progressbar', { name: 'Uploading · 0 / 1' })).toBeVisible()
    expect(wrapper.get<HTMLProgressElement>('progress').element.value).toBe(0)
    expect(wrapper.find('input[type=file]').exists()).toBe(false)
    await page.getByRole('button', { name: 'Cancel' }).click()
    expect(upload.mock.calls[0]![1].aborted).toBe(true)
    finish({ upload_id: upload.mock.calls[0]![2] })
    expect(commit).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
  }
})

it('keeps duplicate selection explicit when reading help and pressing Escape', async () => {
  const base = importPlan('duplicate', null)
  const duplicate = { ...base.items[0], source_index: 1, duplicate_of: 0, blockers: ['duplicate_requires_selection'] }
  preview.mockReset().mockResolvedValue({ ...base, allowed: false, state: 'blocked', prefill_sources: [],
    items: [base.items[0], duplicate], total: 2, input_file_count: 2, blockers: duplicate.blockers })
  const wrapper = openPage(false)
  try {
    const data = new DataTransfer()
    for (let index = 0; index < 2; index++) data.items.add(new File(['a'], 'M42.fit'))
    await wrapper.get('.drop').trigger('drop', { dataTransfer: data })
    await page.getByRole('button', { name: 'Check files' }).click()
    const toggle = page.getByRole('switch')
    await expect.element(toggle).not.toBeChecked()
    await page.getByRole('button', { name: /Help for Keep duplicate/ }).click()
    await expect.element(page.getByTestId('tooltip-text')).toBeVisible()
    await userEvent.keyboard('{Escape}')
    await expect.element(toggle).not.toBeChecked()
    await expect.element(page.getByRole('alert')).toBeVisible()
    await toggle.click()
    await expect.element(toggle).toBeChecked()
    expect(commit).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
  }
})

it('uses a single row per frame and drag order in the checked plan', async () => {
  const base = importPlan('drag', null)
  const items = Array.from({ length: 5 }, (_, source_index) => ({
    ...base.items[0], name: 'NA Nebula DSW - Bdrz23×300-' + source_index + '.fit', source_index, action: 'to_fits', source_format: 'fits',
  }))
  preview.mockReset().mockResolvedValue({ ...base, prefill_sources: [], items, total: 5, input_file_count: 5 })
  const wrapper = openPage(false)
  try {
    const el = wrapper.element as HTMLElement
    Object.assign(el.style, { width: '332px', height: '650px' })
    const data = new DataTransfer()
    for (const item of items) data.items.add(new File(['a'], item.name))
    await wrapper.get('.drop').trigger('drop', { dataTransfer: data })
    await page.getByRole('button', { name: 'Check files' }).click()
    await expect.poll(() => wrapper.findAll('[role=treeitem]').length).toBe(5)
    expect(wrapper.findAll('header li')).toHaveLength(3)
    expect(wrapper.get('[aria-current=step]').text()).toBe('2Review files')
    expect(wrapper.findAll('header li.done')).toHaveLength(1)
    expect(wrapper.get('header').element.scrollWidth).toBeLessThanOrEqual(el.clientWidth)
    const rows = wrapper.findAll('[role=treeitem]')
    const boxes = rows.map(row => row.element.getBoundingClientRect())
    expect(boxes.every((box, i) => box.height === 36 && (!i || box.top >= boxes[i - 1]!.bottom))).toBe(true)
    expect(boxes[4]!.bottom).toBeLessThanOrEqual(wrapper.get('footer').element.getBoundingClientRect().top)
    expect(wrapper.text()).not.toContain('Convert to FITS')
    expect(wrapper.find('[role=switch]').exists()).toBe(false)
    const transfer = new DataTransfer()
    await rows[0]!.get('[draggable=true]').trigger('dragstart', { dataTransfer: transfer })
    await rows[3]!.get('.file-name').trigger('drop', { dataTransfer: transfer })
    await page.getByRole('button', { name: 'Check updated selection' }).click()
    expect(preview.mock.calls[1][0].source.indices).toEqual([1, 2, 3, 0, 4])
  } finally {
    wrapper.unmount()
  }
})

it('keeps the footer visible with a thousand frames in a narrow sidebar', async () => {
  const base = importPlan('many', null)
  const items = Array.from({ length: 1000 }, (_, source_index) => ({
    ...base.items[0], name: 'long-file-name-' + source_index + '.fit', source_index,
  }))
  preview.mockReset().mockResolvedValueOnce({ ...base, items, total: items.length, input_file_count: items.length })
  const wrapper = openPage(true)
  try {
    const el = wrapper.element as HTMLElement
    Object.assign(el.style, { width: '310px', height: '540px' })
    await expect.poll(() => wrapper.findAll('[role=treeitem]').length).toBeGreaterThan(0)
    expect(wrapper.findAll('[role=treeitem]').length).toBeLessThan(80)
    const body = wrapper.get('.import-body').element
    expect(body.scrollWidth).toBeLessThanOrEqual(body.clientWidth + 1)
    body.scrollTop = body.scrollHeight
    await expect.element(page.getByText('long-file-name-999.fit')).toBeVisible()
    expect(wrapper.get('footer').element.getBoundingClientRect().bottom).toBeLessThanOrEqual(el.getBoundingClientRect().bottom + 1)
  } finally {
    wrapper.unmount()
  }
})
