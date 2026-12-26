import { mount } from '@vue/test-utils'
import { shallowRef } from 'vue'
import { expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import type { AssetDetail, AssetFile, Owner, StorageTarget, Sync } from '../model/types'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import AssetManagementActions from './AssetManagementActions.vue'
import AssetFrameActions from './AssetFrameActions.vue'
import '@/styles/index.css'

const { api, bind } = vi.hoisted(() => ({
  bind: vi.fn(),
  api: {
    getAssetDeletionImpact: vi.fn(), deleteAsset: vi.fn(),
    getFrameDeletionImpact: vi.fn(), deleteFrame: vi.fn(),
    previewRepair: vi.fn(), repairFile: vi.fn(), lookup: vi.fn(), getOperation: vi.fn(),
  },
}))

vi.mock('@/api/media/mediaService', () => {
  function bindMediaService(_apiClient: unknown, storageTarget: StorageTarget) {
    bind(storageTarget)
    return api
  }
  return { createMediaService: bindMediaService }
})

function createOperationResponse(operationKind: 'repair' | 'delete' | 'delete_frame', operationStatus: 'unconfirmed' | 'completed', operationId = 31) {
  return {
    operation_id: operationId, kind: operationKind, status: operationStatus, phase: 'finished',
    processed: 0, total: 1, cancel_requested: false, cancellable: false, cleanup_pending: false,
    created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z',
    error: null, retryable_units: [], result: null,
  }
}

const asset = { id: 9, name: 'M42', media_type: 'image', row_version: 2 } as AssetDetail
const missingFile = { file_id: 4, name: 'M42.fit', read_state: 'missing' } as AssetFile

function mountActions() {
  const storageTarget = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
  const owner = {
    availableStorageTarget: () => storageTarget,
    client: {},
  } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  return mount(AssetManagementActions, {
    attachTo: document.body,
    props: { asset, files: [missingFile], owner, sync },
    global: { plugins: [createFrontendI18n('en')] },
  })
}

function resetApi() {
  vi.resetAllMocks()
}

async function openActionDialog(name: string) {
  await page.getByRole('button', { name: 'More actions' }).click()
  await page.getByRole('menuitem', { name }).click()
  await expect.element(page.getByRole('dialog')).toBeVisible()
}

it('keeps low-frequency actions compact and discards cancelled and stale confirmations', async () => {
  resetApi()
  api.getAssetDeletionImpact.mockResolvedValue({
    asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
    blockers: [], affected_results: [15],
    references: [
      { relation: 'derived_result', id: 15, name: 'Stack' },
    ],
    missing_file_ids: [], confirmation: 'delete-token',
  })
  const actionsWrapper = mountActions()
  try {
    const root = actionsWrapper.get('.asset-management-actions').element as HTMLElement
    root.style.width = '180px'
    expect(root.scrollWidth).toBeLessThanOrEqual(root.clientWidth)
    expect(actionsWrapper.find('input').exists()).toBe(false)
    expect(actionsWrapper.find('dialog[open]').exists()).toBe(false)
    await openActionDialog('Delete asset')
    await expect.element(page.getByText('Stack · #15')).toBeVisible()
    await page.getByRole('button', { name: 'Cancel' }).click()
    await expect.element(page.getByRole('button', { name: 'More actions' })).toHaveFocus()
    await openActionDialog('Delete asset')
    await actionsWrapper.setProps({ asset: { ...asset, row_version: 3 } })
    await expect.element(page.getByRole('button', { name: 'Confirm permanent delete' })).toBeDisabled()
    expect(api.getAssetDeletionImpact).toHaveBeenCalledTimes(2)
    expect(api.deleteAsset).not.toHaveBeenCalled()
  } finally {
    actionsWrapper.unmount()
  }
})

it('looks up an uncertain delete before allowing another confirmation', async () => {
  resetApi()
  api.getAssetDeletionImpact.mockResolvedValue({
    asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
    blockers: [], affected_results: [], references: [], missing_file_ids: [], confirmation: 'delete-token',
  })
  api.deleteAsset.mockRejectedValue(new Error('lost response'))
  api.lookup.mockResolvedValue(createOperationResponse('delete', 'unconfirmed'))
  api.getOperation.mockResolvedValue(createOperationResponse('delete', 'completed'))
  const actionsWrapper = mountActions()

  try {
    await openActionDialog('Delete asset')
    await page.getByRole('button', { name: 'Confirm permanent delete' }).click()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeVisible()
    await expect.element(page.getByRole('button', { name: 'More actions' })).toBeDisabled()
    const key = api.deleteAsset.mock.calls[0][3]
    expect(api.lookup).toHaveBeenCalledWith('delete', key)
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(actionsWrapper.emitted('deleted')).toHaveLength(1)
  } finally {
    actionsWrapper.unmount()
  }
})

async function confirmRepair() {
  api.previewRepair.mockResolvedValue({ asset_id: 9, file_id: 4, expected_version: 2, filename: 'M42.fit',
    width: 640, height: 480, channels: 1, bit_depth: 16, sample_type: 'uint', confirmation: 'token' })
  await openActionDialog('Restore missing file')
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
  api.lookup.mockResolvedValue(createOperationResponse('repair', 'unconfirmed'))
  api.getOperation.mockResolvedValue(createOperationResponse('repair', 'completed'))
  const actionsWrapper = mountActions()

  try {
    await confirmRepair()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeVisible()
    const key = api.repairFile.mock.calls[0][4]
    expect(api.lookup).toHaveBeenCalledWith('repair', key)
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(actionsWrapper.emitted('operationAccepted')?.at(-1)).toEqual([31])
  } finally {
    actionsWrapper.unmount()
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
  api.lookup.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(createOperationResponse('repair', 'completed'))
  let actionsWrapper = mountDetail()
  try {
    await confirmRepair()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeEnabled()
    const key = api.repairFile.mock.calls[0][4]
    actionsWrapper.unmount()
    const pending = receipts.visibleRequests.value[0]
    expect(pending.key).toEqual(key)
    current.value = { scope: 'storage', runtimeId: 'r2', instanceId: 'another' }
    expect(receipts.visibleRequests.value).toHaveLength(0)
    await receipts.verify(pending)
    expect(api.lookup).toHaveBeenCalledTimes(1)
    current.value = { scope: 'storage', runtimeId: 'r3', instanceId: 'store' }
    actionsWrapper = mountDetail()
    await expect.element(page.getByRole('button', { name: 'More actions' })).toBeDisabled()
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(bind.mock.calls.at(-1)?.[0]).toBe(current.value)
    expect(api.lookup).toHaveBeenLastCalledWith('repair', key)
    expect(api.repairFile).toHaveBeenCalledTimes(1)
    expect(receipts.visibleRequests.value).toHaveLength(0)
    expect(sync.invalidateScope).toHaveBeenCalledWith('library')
  } finally {
    actionsWrapper.unmount()
  }
})

it('looks up an uncertain frame deletion with the original request key', async () => {
  resetApi()
  api.getFrameDeletionImpact.mockResolvedValue({
    asset_id: 9, file_id: 4, row_version: 2, remaining_count: 1, requires_asset_delete: false,
    missing: false, allowed: true, blockers: [], confirmation: 'frame-token',
  })
  api.deleteFrame.mockRejectedValue(new Error('lost response'))
  api.lookup.mockResolvedValue(createOperationResponse('delete_frame', 'unconfirmed'))
  api.getOperation.mockResolvedValue(createOperationResponse('delete_frame', 'completed'))
  const storageTarget = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
  const owner = { availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  const mountFrame = () => mount(AssetFrameActions, {
    attachTo: document.body,
    props: { asset, file: missingFile, owner, sync },
    global: { plugins: [createFrontendI18n('en')] },
  })
  let frameWrapper = mountFrame()

  try {
    await page.getByRole('button', { name: 'More actions · M42.fit' }).click()
    await page.getByRole('menuitem', { name: 'Delete frame' }).click()
    await page.getByRole('button', { name: 'Confirm frame deletion' }).click()
    await expect.element(page.getByRole('button', { name: 'Check operation status' })).toBeVisible()
    await expect.element(page.getByRole('button', { name: 'More actions · M42.fit' })).toBeDisabled()
    const key = api.deleteFrame.mock.calls[0][4]
    expect(api.lookup).toHaveBeenCalledWith('delete_frame', key)
    frameWrapper.unmount()
    frameWrapper = mountFrame()
    await expect.element(page.getByRole('button', { name: 'More actions · M42.fit' })).toBeDisabled()
    await page.getByRole('button', { name: 'Check operation status' }).click()
    expect(api.getOperation).toHaveBeenCalledWith(31)
    expect(api.deleteFrame).toHaveBeenCalledTimes(1)
    expect(sync.invalidateScope).toHaveBeenCalledWith('library')
    expect(frameWrapper.emitted('operationAccepted')?.at(-1)).toEqual([31])
  } finally {
    frameWrapper.unmount()
  }
})

it('keeps asset details open when delete receipt reports deletion is still pending', async () => {
  resetApi()
  api.getFrameDeletionImpact.mockResolvedValue({
    asset_id: 9, file_id: 4, row_version: 2, remaining_count: 0, requires_asset_delete: true,
    missing: false, allowed: false, blockers: [],
  })
  api.getAssetDeletionImpact.mockResolvedValue({
    asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
    blockers: [], affected_results: [], missing_file_ids: [], confirmation: 'delete-token',
    references: [],
  })
  api.deleteAsset.mockResolvedValue({ operation_id: 31, id: 9, deleted: false, managed_file_count: 1, cleanup_pending: false })
  const storageTarget = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
  const owner = { availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  const frameWrapper = mount(AssetFrameActions, {
    attachTo: document.body,
    props: { asset, file: missingFile, owner, sync },
    global: { plugins: [createFrontendI18n('en')] },
  })

  try {
    await page.getByRole('button', { name: 'More actions · M42.fit' }).click()
    await page.getByRole('menuitem', { name: 'Delete frame' }).click()
    await page.getByRole('button', { name: 'Review whole-asset deletion' }).click()
    await page.getByRole('button', { name: 'Confirm permanent delete' }).click()
    expect(frameWrapper.text()).not.toContain('Operation #31 was accepted')
    expect(frameWrapper.text()).not.toContain('Check operation status')
    expect(frameWrapper.emitted('deleted')).toBeUndefined()
    expect(frameWrapper.emitted('operationAccepted')?.at(-1)).toEqual([31])
    expect(sync.invalidateScope).not.toHaveBeenCalled()
  } finally {
    frameWrapper.unmount()
  }
})
