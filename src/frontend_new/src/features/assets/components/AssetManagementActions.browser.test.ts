import { notifyKey } from '@/host/notifications'
import { mount } from '@vue/test-utils'
import { shallowRef } from 'vue'
import { expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { ApiError } from '@/api/errors'
import { createFrontendI18n } from '@/i18n'
import type { AssetDetail, AssetFile, Owner, StorageTarget, Sync } from '../model/types'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import AssetManagementActions from './AssetManagementActions.vue'
import AssetFrameActions from './AssetFrameActions.vue'
import '@/styles/index.css'

const { api, bind } = vi.hoisted(() => ({
  bind: vi.fn(),
  api: {
    exportDestination: vi.fn(), exportAsset: vi.fn(),
    deletionImpact: vi.fn(), deleteAsset: vi.fn(),
    frameDeletionImpact: vi.fn(), deleteFrame: vi.fn(),
    previewRepair: vi.fn(), repairFile: vi.fn(), lookup: vi.fn(), operation: vi.fn(), openFolder: vi.fn(),
  },
}))

vi.mock('@/api/media/mediaService', () => ({
  mediaService: (_client: unknown, target: StorageTarget) => {
    bind(target)
    return api
  },
}))

function operation(kind: 'export' | 'repair' | 'delete' | 'delete_frame', status: 'unconfirmed' | 'completed', operationId = 31) {
  return {
    operation_id: operationId, kind, status, phase: 'finished',
    processed: 0, total: 1, cancel_requested: false, cancellable: false, cleanup_pending: false,
    created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z',
    error: null, retryable_units: [], result: null,
  }
}

const asset = { id: 9, name: 'M42', media_type: 'image', row_version: 2 } as AssetDetail
const missingFile = { file_id: 4, name: 'M42.fit', read_state: 'missing' } as AssetFile

function mountActions(notify = vi.fn()) {
  const target = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
  const owner = {
    availableStorageTarget: () => target,
    client: {},
  } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  return mount(AssetManagementActions, {
    attachTo: document.body,
    props: { asset, files: [missingFile], owner, sync },
    global: { provide: { [notifyKey]: notify }, plugins: [createFrontendI18n('en')] },
  })
}

function resetApi() {
  vi.resetAllMocks()
}

async function chooseAction(name: string) {
  await page.getByRole('button', { name: 'More actions' }).click()
  await page.getByRole('menuitem', { name }).click()
  await expect.element(page.getByRole('dialog')).toBeVisible()
}

it('uses a single host error when opening a folder fails and stays silent on success', async () => {
  resetApi()
  const notify = vi.fn()
  const wrapper = mountActions(notify)
  try {
    api.openFolder.mockResolvedValueOnce({ asset_id: 9, opened: true }).mockRejectedValueOnce(new Error('private'))
    for (const expected of [0, 1]) {
      await page.getByRole('button', { name: 'More actions' }).click()
      await page.getByRole('menuitem', { name: 'Open containing folder' }).click()
      await expect.poll(() => notify.mock.calls.length).toBe(expected)
    }
    expect(notify).toHaveBeenCalledWith('error', 'Could not open the folder. Check that it still exists.')
    expect(wrapper.text()).not.toContain('Could not open')
  } finally {
    wrapper.unmount()
  }
})

it('keeps low-frequency actions compact and discards cancelled and stale confirmations', async () => {
  resetApi()
  api.deletionImpact.mockResolvedValue({
    asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
    blockers: [], affected_results: [15],
    references: [
      { relation: 'project', reference_id: 1, project_id: 5, folder_id: 12, name: 'Orion', folder_path: ['Raw', 'Ha'] },
      { relation: 'project', reference_id: 2, project_id: 5, folder_id: 13, name: 'Orion', folder_path: ['Alternate'] },
      { relation: 'derived_result', id: 15, name: 'Stack' },
    ],
    missing_file_ids: [], confirmation: 'delete-token',
  })
  const wrapper = mountActions()
  try {
    const root = wrapper.get('.asset-management-actions').element as HTMLElement
    root.style.width = '180px'
    expect(root.scrollWidth).toBeLessThanOrEqual(root.clientWidth)
    expect(wrapper.find('input').exists()).toBe(false)
    expect(page.getByRole('button', { name: 'Open containing folder' }).query()).toBeNull()
    api.openFolder.mockResolvedValue({ asset_id: asset.id, opened: true })
    await page.getByRole('button', { name: 'More actions' }).click()
    await page.getByRole('menuitem', { name: 'Open containing folder' }).click()
    expect(api.openFolder).toHaveBeenCalledWith(asset.id, expect.any(AbortSignal))
    expect(wrapper.text()).not.toContain('Opened the folder containing this asset.')
    expect(wrapper.find('dialog[open]').exists()).toBe(false)
    await chooseAction('Delete asset')
    await expect.element(page.getByText('Orion / Raw / Ha')).toBeVisible()
    await expect.element(page.getByText('Orion / Alternate')).toBeVisible()
    await expect.element(page.getByText('Stack · #15')).toBeVisible()
    await page.getByRole('button', { name: 'Cancel' }).click()
    await expect.element(page.getByRole('button', { name: 'More actions' })).toHaveFocus()
    await chooseAction('Delete asset')
    await wrapper.setProps({ asset: { ...asset, row_version: 3 } })
    await expect.element(page.getByRole('button', { name: 'Confirm permanent delete' })).toBeDisabled()
    expect(api.deletionImpact).toHaveBeenCalledTimes(2)
    expect(api.deleteAsset).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
  }
})

it('requires a new impact check when a project position changes after confirmation', async () => {
  resetApi()
  const impact = {
    asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512, blockers: [],
    affected_results: [], missing_file_ids: [], confirmation: 'first',
  }
  const project = { relation: 'project', project_id: 4, name: 'Orion' }
  api.deletionImpact.mockResolvedValueOnce({
    ...impact, references: [{ ...project, reference_id: 7, folder_id: 3, folder_path: ['Before'] }],
  }).mockResolvedValueOnce({
    ...impact, confirmation: 'second', references: [{ ...project, reference_id: 8, folder_id: 5, folder_path: ['After'] }],
  })
  api.deleteAsset.mockRejectedValue(new ApiError({ kind: 'http', status: 409, code: 'REVISION_CONFLICT', requestId: 'a1234567-0123-4567-89ab-1234567890ab' }))
  const wrapper = mountActions()
  try {
    await chooseAction('Delete asset')
    await expect.element(page.getByText('Orion / Before')).toBeVisible()
    await page.getByRole('button', { name: 'Confirm permanent delete' }).click()
    expect(page.getByRole('button', { name: 'Confirm permanent delete' }).query()).toBeNull()
    await expect.element(page.getByText(/This record changed/)).toBeVisible()
    expect(wrapper.text()).not.toContain('REVISION_CONFLICT')
    expect(wrapper.text()).not.toContain('a1234567')
    await page.getByRole('button', { name: 'Technical details' }).click()
    expect(wrapper.text()).toContain('REVISION_CONFLICT')
    expect(wrapper.text()).toContain('a1234567')
    await page.getByRole('button', { name: 'Review whole-asset deletion' }).click()
    await expect.element(page.getByText('Orion / After')).toBeVisible()
    expect(api.deleteAsset).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})

it('looks up an uncertain export with its original key and blocks a second submission', async () => {
  resetApi()
  api.exportDestination.mockResolvedValue({ destination: 'dest-token', display_name: 'Export folder', expires_at_utc: '2026-12-18T10:05:00Z' })
  api.exportAsset.mockRejectedValue(new Error('lost response'))
  api.lookup.mockResolvedValue(operation('export', 'unconfirmed'))
  api.operation.mockResolvedValue(operation('export', 'completed'))
  const wrapper = mountActions()

  try {
    await chooseAction('Export image')
    await page.getByRole('textbox', { name: 'Save to folder' }).fill('D:/Export')
    await page.getByRole('button', { name: 'Check folder' }).click()
    await page.getByRole('button', { name: 'Start export' }).click()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeVisible()
    await expect.element(page.getByRole('button', { name: 'More actions' })).toBeDisabled()
    const key = api.exportAsset.mock.calls[0][3]
    expect(api.lookup).toHaveBeenCalledWith('export', key)
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(api.operation).toHaveBeenCalledWith(31)
    expect(wrapper.emitted('operationAccepted')?.at(-1)).toEqual([31])
  } finally {
    wrapper.unmount()
  }
})

it('looks up an uncertain delete before allowing another confirmation', async () => {
  resetApi()
  api.deletionImpact.mockResolvedValue({
    asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
    blockers: [], affected_results: [], references: [], missing_file_ids: [], confirmation: 'delete-token',
  })
  api.deleteAsset.mockRejectedValue(new Error('lost response'))
  api.lookup.mockResolvedValue(operation('delete', 'unconfirmed'))
  api.operation.mockResolvedValue(operation('delete', 'completed'))
  const wrapper = mountActions()

  try {
    await chooseAction('Delete asset')
    await page.getByRole('button', { name: 'Confirm permanent delete' }).click()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeVisible()
    await expect.element(page.getByRole('button', { name: 'More actions' })).toBeDisabled()
    const key = api.deleteAsset.mock.calls[0][3]
    expect(api.lookup).toHaveBeenCalledWith('delete', key)
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(wrapper.emitted('deleted')).toHaveLength(1)
  } finally {
    wrapper.unmount()
  }
})

async function confirmRepair() {
  api.previewRepair.mockResolvedValue({ asset_id: 9, file_id: 4, expected_version: 2, filename: 'M42.fit',
    width: 640, height: 480, channels: 1, bit_depth: 16, sample_type: 'uint', confirmation: 'token' })
  await chooseAction('Restore missing file')
  const path = page.getByRole('textbox', { name: 'Repair missing file M42.fit' })
  await path.fill('D:/Backup/M42.fit')
  await page.getByRole('button', { name: 'Check replacement' }).click()
  await expect.element(page.getByText(/640 × 480/)).toBeVisible()
  await path.fill('D:/Backup/new.fit')
  expect(page.getByRole('button', { name: 'Confirm restoration' }).query()).toBeNull()
  await page.getByRole('button', { name: 'Check replacement' }).click()
  await expect.element(page.getByText(/Use D:\/Backup\/new.fit to restore M42.fit/)).toBeVisible()
  expect(api.repairFile).not.toHaveBeenCalled()
  await page.getByRole('button', { name: 'Confirm restoration' }).click()
  expect(api.repairFile).toHaveBeenCalledWith(9, 4, 2, 'D:/Backup/new.fit', api.previewRepair.mock.calls[1][4], 'token')
}

it('looks up an uncertain repair with the same operation key', async () => {
  resetApi()
  api.repairFile.mockRejectedValue(new Error('lost response'))
  api.lookup.mockResolvedValue(operation('repair', 'unconfirmed'))
  api.operation.mockResolvedValue(operation('repair', 'completed'))
  const wrapper = mountActions()

  try {
    await confirmRepair()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeVisible()
    const key = api.repairFile.mock.calls[0][4]
    expect(api.lookup).toHaveBeenCalledWith('repair', key)
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(wrapper.emitted('operationAccepted')?.at(-1)).toEqual([31])
  } finally {
    wrapper.unmount()
  }
})

it('retains the original key across detail remounts and only checks with a fresh same-store target', async () => {
  resetApi()
  const current = shallowRef<StorageTarget>({ scope: 'storage', runtimeId: 'r1', instanceId: 'store' })
  const owner = { availableStorageTarget: () => current.value, client: {} } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  const receipts = useAssetFileReceipts(owner, sync)
  const mountDetail = () => mount(AssetManagementActions, {
    attachTo: document.body,
    props: { asset, files: [missingFile], owner, sync },
    global: { plugins: [createFrontendI18n('en')] },
  })
  api.repairFile.mockRejectedValue(new Error('response lost'))
  api.lookup.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(operation('repair', 'completed'))
  let wrapper = mountDetail()
  try {
    await confirmRepair()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeEnabled()
    const key = api.repairFile.mock.calls[0][4]
    wrapper.unmount()
    const pending = receipts.visible.value[0]
    expect(pending.key).toEqual(key)
    current.value = { scope: 'storage', runtimeId: 'r2', instanceId: 'another' }
    expect(receipts.visible.value).toHaveLength(0)
    await receipts.verify(pending)
    expect(api.lookup).toHaveBeenCalledTimes(1)
    current.value = { scope: 'storage', runtimeId: 'r3', instanceId: 'store' }
    wrapper = mountDetail()
    await expect.element(page.getByRole('button', { name: 'More actions' })).toBeDisabled()
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(bind.mock.calls.at(-1)?.[0]).toBe(current.value)
    expect(api.lookup).toHaveBeenLastCalledWith('repair', key)
    expect(api.repairFile).toHaveBeenCalledTimes(1)
    expect(receipts.visible.value).toHaveLength(0)
    expect(sync.invalidateScope).toHaveBeenCalledWith('library')
  } finally {
    wrapper.unmount()
  }
})

it('looks up an uncertain frame deletion with the original request key', async () => {
  resetApi()
  api.frameDeletionImpact.mockResolvedValue({
    asset_id: 9, file_id: 4, row_version: 2, remaining_count: 1, requires_asset_delete: false,
    missing: false, allowed: true, blockers: [], confirmation: 'frame-token',
  })
  api.deleteFrame.mockRejectedValue(new Error('lost response'))
  api.lookup.mockResolvedValue(operation('delete_frame', 'unconfirmed'))
  api.operation.mockResolvedValue(operation('delete_frame', 'completed'))
  const target = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
  const owner = { availableStorageTarget: () => target, client: {} } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  const mountFrame = () => mount(AssetFrameActions, {
    attachTo: document.body,
    props: { asset, file: missingFile, owner, sync },
    global: { plugins: [createFrontendI18n('en')] },
  })
  let wrapper = mountFrame()

  try {
    await page.getByRole('button', { name: 'More actions · M42.fit' }).click()
    await page.getByRole('menuitem', { name: 'Delete frame' }).click()
    await page.getByRole('button', { name: 'Confirm frame deletion' }).click()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeVisible()
    await expect.element(page.getByRole('button', { name: 'More actions · M42.fit' })).toBeDisabled()
    const key = api.deleteFrame.mock.calls[0][4]
    expect(api.lookup).toHaveBeenCalledWith('delete_frame', key)
    wrapper.unmount()
    wrapper = mountFrame()
    await expect.element(page.getByRole('button', { name: 'More actions · M42.fit' })).toBeDisabled()
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(api.operation).toHaveBeenCalledWith(31)
    expect(api.deleteFrame).toHaveBeenCalledTimes(1)
    expect(sync.invalidateScope).toHaveBeenCalledWith('library')
    expect(wrapper.emitted('operationAccepted')?.at(-1)).toEqual([31])
  } finally {
    wrapper.unmount()
  }
})

it('keeps asset details open when delete receipt reports deletion is still pending', async () => {
  resetApi()
  api.frameDeletionImpact.mockResolvedValue({
    asset_id: 9, file_id: 4, row_version: 2, remaining_count: 0, requires_asset_delete: true,
    missing: false, allowed: false, blockers: [],
  })
  api.deletionImpact.mockResolvedValue({
    asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
    blockers: [], affected_results: [], missing_file_ids: [], confirmation: 'delete-token',
    references: [{ relation: 'project', reference_id: 1, project_id: 5, folder_id: 12, name: 'Orion', folder_path: ['Raw'] }],
  })
  api.deleteAsset.mockResolvedValue({ operation_id: 31, id: 9, deleted: false, managed_file_count: 1, cleanup_pending: false })
  const target = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
  const owner = { availableStorageTarget: () => target, client: {} } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  const wrapper = mount(AssetFrameActions, {
    attachTo: document.body,
    props: { asset, file: missingFile, owner, sync },
    global: { plugins: [createFrontendI18n('en')] },
  })

  try {
    await page.getByRole('button', { name: 'More actions · M42.fit' }).click()
    await page.getByRole('menuitem', { name: 'Delete frame' }).click()
    await page.getByRole('button', { name: 'Review whole-asset deletion' }).click()
    await expect.element(page.getByText('Orion / Raw')).toBeVisible()
    await page.getByRole('button', { name: 'Confirm permanent delete' }).click()
    expect(wrapper.text()).not.toContain('Operation #31 was accepted')
    expect(wrapper.text()).not.toContain('Check operation status')
    expect(wrapper.emitted('deleted')).toBeUndefined()
    expect(wrapper.emitted('operationAccepted')?.at(-1)).toEqual([31])
    expect(sync.invalidateScope).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
  }
})
