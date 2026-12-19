import { computed, nextTick, ref } from 'vue'
import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import type { Owner, Sync } from '../model/types'
import AssetImportDialog from './AssetImportDialog.vue'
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
    capabilities: async () => ({ items: [{ media_type: 'sequence', import: 'supported' }] }),
    preview,
    readPlan: vi.fn(),
    commit,
    lookup,
    cancelPreview,
    releaseUpload: vi.fn(),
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

function openDialog(librarySource: boolean, instanceId = ref('store'), previousOwner?: Owner) {
  if (!previousOwner) commit.mockReset().mockResolvedValue({ operation_id: 21, kind: 'import', status: 'queued' })

  const target = computed(() => ({ scope: 'storage' as const, runtimeId: 'runtime', instanceId: instanceId.value }))
  const owner = {
    state: computed(() => ({ phase: 'ready', snapshot: {
      status: 'ready', runtime_id: 'runtime', storage: { status: 'ready', instance_id: instanceId.value },
      mcp: { status: 'stopped' }, capabilities: {},
    } })),
    offline: computed(() => false),
    availableStorageTarget: (capability: string) => ['asset_library_copy', 'asset_import', 'tasks'].includes(capability) ? target.value : undefined,
    client: {},
  } as unknown as Owner
  const sync = {
    invalidateScope() {}, checkIdentity() {},
    observe() {
      const state = computed(() => ({ phase: 'unavailable' }))
      return { state, setVisible() {}, refresh() {}, accept() {}, dispose() {} }
    },
  } as unknown as Sync
  return mount(AssetImportDialog, {
    attachTo: document.body,
    props: {
      owner: previousOwner ?? owner, sync, initialMediaType: 'sequence', sourceSummary: 'Combine selected images',
      sourceOverride: librarySource ? { kind: 'images', items: [{ asset_id: 12, expected_version: 4 }] } : undefined,
    },
    global: { plugins: [createFrontendI18n('en')] },
  })
}

it('shows source versions, lets users edit copied metadata, and requires another check before confirmation', async () => {
  submitted.splice(0)
  preview.mockReset()
    .mockImplementation(async (input: Record<string, unknown>) => {
      submitted.push(input)
      return submitted.length === 1
        ? importPlan('preview-1', { frame_type: 'light', role: 'capture', is_calibrated: true, notes: 'Source note', capture_fields: { exposure_s: 300 } })
        : importPlan('preview-2', null)
    })
  const wrapper = openDialog(true)

  try {
    await expect.element(page.getByText(/Asset #12 · version 4/)).toBeVisible()
    await expect.element(page.getByText('M42 · Copy')).toBeVisible()
    await page.getByRole('button', { name: 'Next' }).click()
    await page.getByText('Capture details and equipment (optional)').click()
    await page.getByRole('textbox', { name: 'Asset notes' }).fill('Updated note')
    await expect.element(page.getByRole('combobox', { name: 'Calibration state' })).toHaveTextContent('Calibrated')
    await expect.element(page.getByRole('button', { name: 'Create sequence' })).toBeDisabled()
    await page.getByRole('button', { name: 'Back to import plan' }).click()
    await expect.element(page.getByRole('button', { name: 'Check updated selection' })).toBeVisible()
    expect(page.getByRole('button', { name: 'Create sequence' }).query()).toBeNull()
    await page.getByRole('button', { name: 'Check updated selection' }).click()
    await expect.poll(() => submitted.length).toBe(2)
    expect(submitted[1].notes).toBe('Updated note')
    expect(submitted[1].source).toEqual({ kind: 'plan', preview_id: 'preview-1', indices: [0] })
    await page.getByRole('button', { name: 'Next' }).click()
    await expect.element(page.getByText(/2\.0 KiB/)).toBeVisible()
    await page.getByRole('button', { name: 'Create sequence' }).click()
    expect(commit).toHaveBeenCalledWith('preview-2', expect.any(String), expect.any(AbortSignal))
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
    .mockResolvedValueOnce({ ...base, prefill_sources: [], items, total: 3, input_file_count: 3 })
    .mockResolvedValueOnce(changed)
    .mockResolvedValueOnce({ ...changed, preview_id: 'renamed' })
  const wrapper = openDialog(false)
  try {
    const files = new DataTransfer()
    for (const name of [...names].reverse()) files.items.add(new File(['1'], name))
    const picker = wrapper.get<HTMLInputElement>('input[type=file]')
    picker.element.files = files.files
    await picker.trigger('change')
    expect(upload).not.toHaveBeenCalled()
    await page.getByRole('button', { name: 'Start check' }).click()
    await page.getByRole('button', { name: 'Remove' }).nth(1).click()
    await page.getByRole('button', { name: 'Move Light10.fit up' }).click()
    await page.getByRole('button', { name: 'Check updated selection' }).click()
    await page.getByRole('button', { name: 'Confirm details' }).click()
    await page.getByRole('textbox', { name: 'Asset name' }).fill('Lights')
    await expect.element(page.getByRole('button', { name: 'Confirm import' })).toBeDisabled()
    await page.getByRole('button', { name: 'Check updated selection' }).click()
    await page.getByRole('button', { name: 'Confirm import' }).click()
    expect(upload.mock.calls.map(([file]) => file.name)).toEqual(names)
    expect(preview.mock.calls[2][0]).toMatchObject({
      name: 'Lights', source: { kind: 'plan', preview_id: 'ordered', indices: [2, 0] },
    })
    expect(commit).toHaveBeenCalledExactlyOnceWith('renamed', expect.any(String), expect.any(AbortSignal))
  } finally {
    wrapper.unmount()
  }
})

it('reopens an uncertain import for lookup without starting another preview or submission', async () => {
  preview.mockReset().mockResolvedValue(importPlan('first', { role: 'capture' }))
  lookup.mockReset().mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce({ kind: 'import', operation_id: 22 })
  cancelPreview.mockReset()
  const first = openDialog(true)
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
  const reopened = openDialog(true, ref('store'), owner)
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
  const wrapper = openDialog(true, instance)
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
