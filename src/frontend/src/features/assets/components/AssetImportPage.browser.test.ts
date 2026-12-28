import { checkFormWidths } from '../../../../tests/support/formLayout'
import { computed, nextTick, ref } from 'vue'
import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import { confirmKey } from '@/host/types'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import type { ImportInput } from '@/api/media/mediaTypes'
import type { Owner } from '../model/types'
import AssetImportPage from './AssetImportPage.vue'
import '@/styles/index.css'

const { preview, commit, submitted, pickImportSources, lookup, cancelPreview } = vi.hoisted(() => ({
  preview: vi.fn(),
  commit: vi.fn(),
  lookup: vi.fn(),
  cancelPreview: vi.fn(),
  pickImportSources: vi.fn(),
  submitted: [] as Record<string, unknown>[],
}))

vi.mock('@/api/media/mediaService', () => ({
  createMediaService: vi.fn().mockReturnValue({
    pickImportSources,
    getMediaCapabilities: async () => ({ items: ['image', 'sequence'].map(mediaType => ({ source_format: 'fits', media_type: mediaType, import: 'supported' })) }),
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

function mountImportPage(hasLibrarySource: boolean, instanceId = ref('store'), previousOwner?: Owner,
  pageOptions: { appendTarget?: ImportInput['append_to'] } = {}) {
  if (!previousOwner) commit.mockReset().mockResolvedValue({ operation_id: 21, kind: 'import', status: 'queued' })

  const storageTarget = computed(() => ({ scope: 'storage' as const, runtimeId: 'runtime', instanceId: instanceId.value }))
  const owner = {
    state: computed(() => ({ phase: 'ready', snapshot: {
      status: 'ready', runtime_id: 'runtime', storage: { status: 'ready', instance_id: instanceId.value },
      mcp: { status: 'stopped' }, capabilities: {  },
    } })),
    offline: computed(() => false),
    availableStorageTarget: (capability: string) => ['asset_library_copy', 'asset_import', 'asset_append', 'tasks'].includes(capability) ? storageTarget.value : undefined,
    storageTarget: () => storageTarget.value,
    client: { json: vi.fn(async (path: string) => {
      throw new Error('Unexpected request: ' + path)
    }) },
  } as unknown as Owner
  const sync = useRuntimeSync(undefined, previousOwner ?? owner)
  return mountWithTooltips(AssetImportPage, {
    attachTo: document.body,
    props: {
      owner: previousOwner ?? owner, sync, ...pageOptions, initialMediaType: 'sequence', sourceSummary: 'Combine selected images',
      sourceOverride: hasLibrarySource ? { kind: 'images', items: [{ asset_id: 12, expected_version: 4 }] } : undefined,
    },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: vi.fn() } },
  })
}

it('keeps the copy scope and checks edited metadata automatically before submitting', async () => {
  submitted.splice(0)
  preview.mockReset()
    .mockImplementation(async (importRequestFields: Record<string, unknown>) => {
      submitted.push(importRequestFields)
      return submitted.length === 1
        ? importPlan('preview-1', { frame_type: 'light', role: 'capture', is_calibrated: true, notes: 'Source note', capture_fields: { exposure_s: 300, offset: 20 } })
        : importPlan('preview-2', null)
    })
  const importPage = mountImportPage(true)

  try {
    await expect.element(page.getByText(/Asset #12 · version 4/)).toBeVisible()
    expect(importPage.findAll('header li')).toHaveLength(2)
    expect(importPage.get('[aria-current=step]').text()).toBe('1Review files')
    expect(importPage.text()).not.toContain('M42 · Copy')
    await page.getByRole('button', { name: 'Next' }).click()
    expect(importPage.get('[aria-current=step]').text()).toBe('2Enter details')
    expect(importPage.find('input[aria-label="Gain"]').exists()).toBe(false)
    await page.getByRole('button', { name: /Capture details/ }).click()
    await expect.element(page.getByRole('spinbutton', { name: 'Gain', exact: true })).toBeVisible()
    const importPanel = importPage.element as HTMLElement
    importPanel.classList.add('astrophoto-ui')
    const gain = importPage.get<HTMLInputElement>('input[aria-label="Gain"]').element
    gain.focus()
    checkFormWidths(importPanel)
    expect(document.activeElement).toBe(gain)
    await page.getByRole('spinbutton', { name: 'Gain', exact: true }).fill('0')
    await userEvent.keyboard('{Tab}')
    await page.getByRole('button', { name: 'Done', exact: true }).click()
    await expect.element(page.getByRole('combobox', { name: 'Calibration state' })).toBeVisible()
    await page.getByRole('button', { name: 'Help for Calibration state', exact: true }).hover()
    await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent('No pixels are changed.')
    await userEvent.keyboard('{Escape}')
    await page.getByRole('button', { name: /Capture details/ }).click()
    await expect.element(page.getByRole('spinbutton', { name: 'Gain', exact: true })).toHaveValue('0')
    expect(commit).not.toHaveBeenCalled()
    const offset = page.getByRole('spinbutton', { name: 'Offset', exact: true })
    await offset.fill('')
    await userEvent.keyboard('{Enter}')
    await expect.element(offset).toHaveValue('')
    await page.getByRole('button', { name: 'Done', exact: true }).click()
    await page.getByRole('button', { name: /Asset notes/ }).click()
    await page.getByRole('textbox', { name: 'Asset notes' }).fill('Updated note')
    await page.getByRole('button', { name: 'Done', exact: true }).click()
    await expect.element(page.getByText('Calibrated', { exact: true })).toBeVisible()
    await expect.element(page.getByText(/2\.0 KiB/)).toBeVisible()
    await page.getByRole('button', { name: 'Create sequence' }).click()
    await expect.poll(() => submitted.length).toBe(2)
    expect(submitted[1].notes).toBe('Updated note')
    expect(submitted[1].capture_fields).toMatchObject({ gain: 0, exposure_s: 300, offset: null })
    expect(submitted[1].source).toEqual({ kind: 'plan', preview_id: 'preview-1', indices: [0] })
    expect(commit).toHaveBeenCalledWith('preview-2', expect.any(String), expect.any(AbortSignal))
  } finally {
    importPage.unmount()
  }
})

it('adds files to a folder selection and confirms both with the edited sequence name', async () => {
  preview.mockReset()
  const plan = { ...importPlan('native', null), selected_bytes: 2048, ignored_count: 1, ignored_names: ['notes.txt'] }
  pickImportSources.mockResolvedValueOnce({ status: 'selected', label: 'Orion', plan })
    .mockResolvedValueOnce({
      status: 'selected', label: 'M43.fit',
      plan: {
        ...plan, preview_id: 'combined', input_file_count: 3, selected_bytes: 5120, total: 2,
        items: [...plan.items, { ...plan.items[0], source_index: 1, name: 'M43.fit' }],
      },
    })
  const importPage = mountImportPage(false)
  try {
    expect(importPage.find('input[type=file]').exists()).toBe(false)
    const confirm = page.getByRole('button', { name: 'Import sequence' })
    expect(confirm.query()).toBeNull()
    await page.getByRole('button', { name: 'Choose folder' }).click()
    await expect.element(page.getByText('M42.fit')).toBeVisible()
    await expect.element(page.getByText(/2\.0 KiB/)).toBeVisible()
    await page.getByText('Ignored', { exact: false }).click()
    await expect.element(page.getByText('notes.txt')).toBeVisible()
    const sequenceName = page.getByRole('textbox', { name: 'Sequence name' })
    await sequenceName.fill('Orion Red')
    await page.getByRole('button', { name: 'File actions' }).click()
    await expect.element(page.getByText('Add folder', { exact: true })).toBeVisible()
    await page.getByText('Add files', { exact: true }).click()
    expect(pickImportSources).toHaveBeenLastCalledWith('files', 'sequence', 'en', expect.any(AbortSignal), undefined, 'native')
    await expect.element(sequenceName).toHaveValue('Orion Red')
    await page.getByText(/2 selected · 5\.0 KiB/).click()
    await expect.element(page.getByText('M42.fit', { exact: true })).toBeVisible()
    await expect.element(page.getByText('M43.fit', { exact: true })).toBeVisible()
    await confirm.click()
    expect(preview).not.toHaveBeenCalled()
    expect(commit).toHaveBeenCalledExactlyOnceWith('combined', expect.any(String), expect.any(AbortSignal),
      expect.objectContaining({ name: 'Orion Red', media_type: 'sequence', source: { kind: 'plan', preview_id: 'combined', indices: [0, 1] } }))
  } finally {
    importPage.unmount()
  }
})

it('clears a native selection without submitting or leaving the import page', async () => {
  cancelPreview.mockReset()
  pickImportSources.mockResolvedValueOnce({ status: 'selected', label: 'Orion', plan: importPlan('original', null) })
  const importPage = mountImportPage(false)
  try {
    await page.getByRole('button', { name: 'Choose files' }).click()
    await page.getByRole('button', { name: 'File actions' }).click()
    await page.getByText('Clear selection', { exact: true }).click()
    await expect.element(page.getByRole('button', { name: 'Choose files' })).toBeEnabled()
    expect(page.getByRole('button', { name: 'Import sequence' }).query()).toBeNull()
    expect(cancelPreview).toHaveBeenCalledExactlyOnceWith('original', expect.any(AbortSignal))
    expect(commit).not.toHaveBeenCalled()
  } finally {
    importPage.unmount()
  }
})

it('shows a conflict in a retained draft until the other page verifies its own submission', async () => {
  preview.mockReset().mockResolvedValueOnce(importPlan('retained', { role: 'capture' }))
    .mockResolvedValueOnce(importPlan('other', { role: 'capture' }))
  lookup.mockReset().mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce({ kind: 'import', operation_id: 19 })
  const first = mountImportPage(true)
  try {
    const draft = page.elementLocator(first.element)
    await draft.getByRole('button', { name: 'Next' }).click()
    const submit = draft.getByRole('button', { name: 'Create sequence' })
    await expect.element(submit).toBeEnabled()
    const other = mountImportPage(true, ref('store'), first.props('owner'))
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
  const first = mountImportPage(true)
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
  const reopened = mountImportPage(true, ref('store'), owner)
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
  const importPage = mountImportPage(true, instance)
  try {
    await expect.element(page.getByText(/Asset #12 · version 4/)).toBeVisible()
    instance.value = 'second'
    await nextTick()
    expect(importPage.get('[role="alert"]').text()).toContain('The library changed')
    expect(importPage.text()).not.toContain('M42.fit')
    expect(page.getByRole('button', { name: 'Next' }).query()).toBeNull()
    expect(commit).not.toHaveBeenCalled()
  } finally {
    importPage.unmount()
  }
})
