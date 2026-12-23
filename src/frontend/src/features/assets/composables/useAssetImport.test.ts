import { computed, effectScope, nextTick, shallowRef } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import { useAssetImport } from './useAssetImport'
import type { Owner, StorageTarget, Sync } from '../model/types'

const { api } = vi.hoisted(() => ({
  api: {
    preview: vi.fn(),
    upload: vi.fn(),
    readPlan: vi.fn(),
    cancelPreview: vi.fn(),
    commit: vi.fn(),
    lookup: vi.fn(),
    releaseUploads: vi.fn(),
  },
}))

vi.mock('@/api/media/mediaService', () => ({ mediaService: () => api }))

const target: StorageTarget = { scope: 'storage', runtimeId: 'runtime', instanceId: 'instance' }
const source = { kind: 'images' as const, items: [{ asset_id: 12, expected_version: 4 }] }
const item = {
  source_index: 0, unit_index: 0, name: 'M42.fit', asset_name: 'M42', action: 'copy' as const,
  warnings: [], blockers: [],
}

function plan(previewId: string, initialValues: Record<string, unknown> | null = null) {
  return {
    preview_id: previewId, state: 'ready' as const, media_type: 'sequence' as const, ignored_count: 0,
    input_file_count: 1, planned_asset_count: 1, allowed: true, blockers: [], warnings: [],
    initial_values: initialValues, prefill_sources: [{ asset_id: 12, row_version: 4 }],
    items: [item], total: 1, next_cursor: null,
  }
}

function dependencies(tasksAvailable = true) {
  const current = shallowRef<StorageTarget>(target)
  const owner = {
    client: {},
    state: computed(() => ({ phase: 'ready', snapshot: {
      runtime_id: current.value.runtimeId, storage: { instance_id: current.value.instanceId },
    } })),
    availableStorageTarget: vi.fn((capability: string) => capability === 'tasks' && !tasksAvailable ? undefined : current.value),
  } as unknown as Owner
  const sync = { invalidateScope: vi.fn() } as unknown as Sync
  return { owner, sync, current }
}

describe('useAssetImport library prefill', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    api.preview.mockResolvedValue(plan('preview-2'))
    api.readPlan.mockResolvedValue(plan('preview-1'))
    api.commit.mockResolvedValue({ operation_id: 7, kind: 'import', status: 'queued' })
    api.lookup.mockRejectedValue(new Error('not found'))
    api.cancelPreview.mockResolvedValue(undefined)
    api.upload.mockImplementation(async (_file: File, _signal: AbortSignal, id: string) => ({ upload_id: id, expires_at_utc: new Date(Date.now() + 60000).toISOString() }))
    api.releaseUploads.mockResolvedValue(undefined)
  })

  it.each(['image', 'sequence', 'video'] as const)('appends sorted batches without changing earlier %s selections', async type => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    flow.mediaType.value = type
    const files = ['10.fit', '2.fit', '1.fit'].map(name => new File(['a'], name, { lastModified: 1 }))
    flow.addFiles(files.slice(0, 2))
    expect(flow.files.value.map(f => f.name)).toEqual(['2.fit', '10.fit'])
    flow.moveItem(1, -1)
    flow.addFiles([files[2], new File(['b'], '2.fit', { lastModified: 1 })])
    expect(flow.files.value.map(f => f.name)).toEqual(['10.fit', '2.fit', '1.fit'])
    expect(flow.duplicateCount.value).toBe(1)
    flow.resolveDuplicates(true)
    expect(flow.files.value).toHaveLength(4)
    flow.sortItems('ascending')
    expect(flow.files.value.map(f => f.name)).toEqual(['1.fit', '2.fit', '2.fit', '10.fit'])
    flow.addFiles([], true)
    expect(flow.files.value).toHaveLength(4)
    flow.addFiles(files.slice(0, 1), true)
    expect(flow.files.value).toHaveLength(1)
    flow.removeItem(0)
    expect(flow.canInspect.value).toBe(false)
    expect(api.upload).not.toHaveBeenCalled()
  })

  it('uploads only five new files after checking a 200 frame sequence', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    const batch = Array.from({ length: 200 }, (_, i) => new File(['x'], i + '.fit'))
    api.preview.mockResolvedValueOnce({ ...plan('first'), total: 200,
      items: batch.map((file, source_index) => ({ ...item, name: file.name, source_index })) })
    flow.addFiles(batch)
    await flow.inspect()
    flow.returnToSelection()
    flow.addFiles(Array.from({ length: 5 }, (_, i) => new File(['y'], 'extra' + i + '.fit')))
    await flow.inspect()
    expect(api.upload).toHaveBeenCalledTimes(205)
    expect(api.preview.mock.calls[1][0].source.items).toHaveLength(205)
    expect(api.releaseUploads).not.toHaveBeenCalled()
  })

  it('retains review order and uploads only added files after returning', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    const files = ['a.fit', 'b.fit', 'c.fit'].map(name => new File(['a'], name))
    api.preview.mockResolvedValueOnce({ ...plan('first'), total: 3,
      items: files.map((file, source_index) => ({ ...item, name: file.name, source_index })) })
    flow.addFiles(files)
    await flow.inspect()
    flow.removeItem(1)
    flow.moveItem(2, -1)
    flow.returnToSelection()
    flow.addFiles([new File(['d'], '0.fit')])
    await flow.inspect()
    expect(api.cancelPreview).toHaveBeenCalledOnce()
    expect(api.upload).toHaveBeenCalledTimes(4)
    expect(api.releaseUploads.mock.calls[0][0]).toEqual([api.upload.mock.calls[1][2]])
    expect(api.preview.mock.calls[1][0]).toMatchObject({ order: 'explicit', source: {
      items: [2, 0, 3].map(i => ({ upload_id: api.upload.mock.calls[i][2] })),
    } })
  })

  it('keeps custom image names with their files and never reuses a receipt for a lookalike', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    flow.mediaType.value = 'image'
    const file = new File(['x'], 'night.fit', { lastModified: 100 })
    flow.addFiles([file])
    await flow.inspect()
    flow.editPlanDetails()
    flow.setItemName(0, 'Orion')
    flow.returnToPlan()
    flow.returnToSelection()
    flow.addFiles([new File(['y'], file.name, { lastModified: 100 })])
    flow.resolveDuplicates(true)
    flow.moveItem(0, 1)
    await flow.inspect()
    expect(api.upload).toHaveBeenCalledTimes(2)
    expect(api.preview.mock.calls[1][0].names).toBeUndefined()
    expect(flow.itemNames.value).toEqual({ 1: 'Orion' })
    expect(api.preview.mock.calls[1][0].source.items.map((row: { upload_id: string }) => row.upload_id))
      .toEqual([api.upload.mock.calls[1][2], api.upload.mock.calls[0][2]])
  })

  it.each(['Orion', 'M31:Light'])('rechecks a retained name in editable details: %s', async name => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    flow.mediaType.value = 'image'
    const first = { ...plan('first'), media_type: 'image' }
    const second = { ...first, preview_id: 'second', planned_asset_count: 2, total: 2, items: [
      item, { ...item, source_index: 1, unit_index: 1, name: 'extra.fit', asset_name: 'extra' },
    ] }
    api.preview.mockResolvedValueOnce(first).mockImplementationOnce(async input => {
      if (input.names && name.includes(':')) throw new Error('Invalid name')
      return second
    })
    flow.addFiles([new File(['x'], item.name)])
    await flow.inspect()
    flow.editPlanDetails()
    flow.setItemName(0, name)
    flow.returnToPlan()
    flow.returnToSelection()
    flow.addFiles([new File(['y'], 'extra.fit')])
    await flow.inspect()
    flow.editPlanDetails()
    expect(flow.phase.value).toBe('details')
    expect(flow.itemNames.value[0]).toBe(name)
    if (name.includes(':')) {
      api.preview.mockRejectedValueOnce(new Error('Invalid name'))
      await flow.confirmImport()
      expect(flow.phase.value).toBe('details')
      expect(api.commit).not.toHaveBeenCalled()
      flow.setItemName(0, 'M31')
    }
    const finalName = name === 'Orion' ? 'Orion (2)' : 'M31'
    api.preview.mockResolvedValueOnce({ ...second, preview_id: 'final',
      items: [{ ...item, asset_name: finalName }, second.items[1]] })
    await flow.confirmImport()
    expect(api.preview.mock.calls.at(-1)![0].names).toEqual([{ source_index: 0, name: name === 'Orion' ? name : 'M31' }])
    if (name === 'Orion') {
      expect(api.commit).not.toHaveBeenCalled()
      expect(flow.changedPlan.value).toBe(true)
      expect(flow.activeItems.value[0]?.asset_name).toBe(finalName)
      flow.editPlanDetails()
      await flow.confirmImport()
    }
    expect(api.commit).toHaveBeenCalledOnce()
    expect(api.upload).toHaveBeenCalledTimes(2)
  })

  it('retains successful transfers after failure and drops expired receipts', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    const files = ['a.fit', 'b.fit', 'c.fit'].map(name => new File(['a'], name))
    api.upload.mockImplementationOnce(async (_file, _signal, id) => ({ upload_id: id, expires_at_utc: '2000-01-01T00:00:00Z' }))
      .mockImplementationOnce(async (_file, _signal, id) => ({ upload_id: id, expires_at_utc: '2099-01-01T00:00:00Z' }))
      .mockRejectedValueOnce(new Error('offline'))
    flow.addFiles(files)
    await flow.inspect()
    expect(api.preview).not.toHaveBeenCalled()
    await flow.inspect()
    expect(api.upload.mock.calls.map(([file]) => file.name)).toEqual(['a.fit', 'b.fit', 'c.fit', 'a.fit', 'c.fit'])
    expect(api.preview.mock.calls[0][0].source.items[1].upload_id).toBe(api.upload.mock.calls[1][2])
    await flow.cancel()
    expect(api.releaseUploads.mock.calls.flatMap(([ids]) => ids).sort()).toEqual(api.upload.mock.calls.map(call => call[2]).sort())
  })

  it('rechecks once without committing a stale plan after an error or target change', async () => {
    const { owner, sync, current } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source)
    await flow.inspect()
    flow.editPlanDetails()
    flow.notes.value = 'keep this draft'
    api.preview.mockRejectedValueOnce(new Error('offline'))
    await flow.confirmImport()
    expect(flow.notes.value).toBe('keep this draft')
    expect(flow.canCommit.value).toBe(false)
    api.preview.mockImplementationOnce(async () => {
      current.value = { ...target, instanceId: 'other' }
      return plan('late')
    })
    await flow.confirmImport()
    expect(api.commit).not.toHaveBeenCalled()
  })

  it('keeps stable source indices when sorting and moving multiple places', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source)
    const items = [12, 5, 8, 3].map(source_index => ({ ...item, source_index, name: 'frame' + source_index }))
    api.preview.mockResolvedValueOnce({ ...plan('order'), items })
    await flow.inspect()
    flow.removeItem(8)
    flow.sortItems('ascending')
    expect(flow.activeItems.value.map(i => i.source_index)).toEqual([3, 5, 12])
    flow.moveItem(12, -2)
    await flow.rerecheck()
    expect(api.preview.mock.calls[1][0].source.indices).toEqual([12, 3, 5])
  })

  it('uses server-projected values, requires a recheck after editing, and keeps user edits', async () => {
    api.preview.mockResolvedValueOnce(plan('preview-1', {
      frame_type: 'light', role: 'capture', is_calibrated: true, notes: 'Original note',
      capture_fields: { target: 'M42', captured_at: '2026-12-18T11:22:33Z', exposure_s: 300, gain: null },
      camera_id: 3,
    }))
    const { owner, sync } = dependencies()
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source, 'sequence')

    await workflow.inspect()

    expect(workflow.targetName.value).toBe('M42')
    expect(workflow.exposure.value).toBe('300')
    expect(workflow.gain.value).toBe('')
    expect(workflow.cameraId.value).toBe(3)
    expect(workflow.isCalibrated.value).toBe(true)
    expect(workflow.canCommit.value).toBe(false)
    workflow.editPlanDetails()
    expect(workflow.canCommit.value).toBe(false)

    workflow.notes.value = 'Updated note'
    await nextTick()
    expect(workflow.canCommit.value).toBe(false)
    await workflow.commit()
    expect(api.commit).not.toHaveBeenCalled()

    await workflow.rerecheck()
    const [submitted] = api.preview.mock.calls.at(-1) as [{ source: { kind: string; preview_id?: string }; notes?: string }]
    expect(submitted.source).toEqual({ kind: 'plan', preview_id: 'preview-1', indices: [0] })
    expect(submitted.notes).toBe('Updated note')
    expect(workflow.canCommit.value).toBe(true)
  })

  it.each(['2026-12-18T11:22:33.123456Z', '2026-11-01T01:30:00.654321-05:00'])(
    'keeps the exact copied timestamp %s until the user changes or clears it',
    async original => {
      api.preview.mockResolvedValueOnce(plan('first', { capture_fields: { captured_at: original } }))
      const { owner, sync } = dependencies()
      const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source, 'sequence')
      await workflow.inspect()
      workflow.editPlanDetails()
      expect(workflow.capturedAt.value).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/)
      workflow.notes.value = 'Only the notes changed'
      await workflow.rerecheck()
      expect(api.preview.mock.calls[1][0].capture_fields.captured_at).toBe(original)

      const edited = '2026-12-19T15:22:11'
      workflow.capturedAt.value = edited
      await workflow.rerecheck()
      expect(api.preview.mock.calls[2][0].capture_fields.captured_at).toBe(new Date(edited).toISOString())

      workflow.capturedAt.value = ''
      await workflow.rerecheck()
      expect(api.preview.mock.calls[3][0].capture_fields.captured_at).toBeNull()
    },
  )

  it('does not inspect or commit media plans while task operations are unavailable', async () => {
    const { owner, sync } = dependencies(false)
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source, 'sequence')

    expect(workflow.canInspect.value).toBe(false)
    await workflow.inspect()
    expect(api.preview).not.toHaveBeenCalled()
  })

  it('retains the reviewed source order across metadata edits and prevents duplicate commits', async () => {
    const { owner, sync } = dependencies()
    const accepted = vi.fn()
    const workflow = useAssetImport(owner, sync, vi.fn(), accepted)
    workflow.sourceKind.value = 'host_directory'
    workflow.hostDirectory.value = 'C:/images'
    const items = [5, 7, 9].map(source_index => ({ ...item, source_index }))
    const ordered = [items[2], items[0]]
    api.preview.mockResolvedValueOnce({ ...plan('first'), items })
      .mockResolvedValueOnce({ ...plan('sorted'), items: ordered })
      .mockResolvedValueOnce({ ...plan('final'), items: ordered })
    await workflow.inspect()
    expect(workflow.phase.value).toBe('review')
    await workflow.commit()
    expect(api.commit).not.toHaveBeenCalled()
    workflow.removeItem(7)
    workflow.moveItem(9, -1)
    workflow.editPlanDetails()
    expect(workflow.phase.value).toBe('review')
    await workflow.rerecheck()
    expect(api.preview.mock.calls[1][0]).toMatchObject({
      source: { kind: 'plan', preview_id: 'first', indices: [9, 5] }, order: 'explicit',
    })
    workflow.editPlanDetails()
    workflow.name.value = 'M42'
    expect(workflow.canCommit.value).toBe(false)
    await workflow.rerecheck()
    expect(api.preview.mock.calls[2][0]).toMatchObject({
      source: { kind: 'plan', preview_id: 'sorted', indices: [9, 5] }, name: 'M42', order: 'explicit',
    })
    await Promise.all([workflow.commit(), workflow.commit()])
    await workflow.commit()
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.commit).toHaveBeenCalledWith('final', expect.any(String), expect.any(AbortSignal))
    expect(accepted).toHaveBeenCalledExactlyOnceWith(7)
  })

  it('keeps the replacement preview for cancellation if a later page fails', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit')]
    api.preview.mockResolvedValueOnce(plan('first'))
      .mockResolvedValueOnce({ ...plan('replacement'), next_cursor: 'next' })
    api.readPlan.mockRejectedValueOnce(new Error('Offline'))
    await flow.inspect()
    flow.editPlanDetails()
    flow.name.value = 'Lights'
    await flow.rerecheck()
    expect(flow.canCommit.value).toBe(false)
    expect(flow.error.value).toBeInstanceOf(Error)
    expect(api.releaseUploads).not.toHaveBeenCalled()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledExactlyOnceWith('replacement', undefined)
    expect(api.releaseUploads).toHaveBeenCalledTimes(1)
  })

  it('rechecks changed import settings without automatically resubmitting', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit')]
    await flow.inspect()
    flow.editPlanDetails()
    api.commit.mockRejectedValueOnce(new ApiError({
      kind: 'http', status: 409, code: 'REVISION_CONFLICT', details: { reason: 'import_settings_changed' },
    }))
    await flow.commit()
    expect(flow.phase.value).toBe('review')
    expect(api.preview).toHaveBeenCalledTimes(2)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(flow.files.value[0]?.name).toBe('M42.fit')
    await flow.cancel()
  })

  it('clears a rejected submission without looking up a receipt or losing draft ownership', async () => {
    const { owner, sync } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit')]
    await flow.inspect()
    flow.editPlanDetails()
    const rejection = new ApiError({ kind: 'http', status: 409, code: 'REVISION_CONFLICT' })
    api.commit.mockRejectedValueOnce(rejection)
    await flow.commit()
    expect(flow.error.value).toBe(rejection)
    expect(flow.pendingCommit.value).toBe(false)
    expect(api.lookup).not.toHaveBeenCalled()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledExactlyOnceWith('preview-2', undefined)
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
  })

  it('reads quoted host paths in order without uploading browser files', async () => {
    const { owner, sync } = dependencies()
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    workflow.mediaType.value = 'image'
    workflow.sourceKind.value = 'host_paths'
    workflow.hostPaths.value = ' "D:\\NGC 7000\\light.fit"\r\n\r\nD:/dark.fit '
    await workflow.inspect()
    expect(api.upload).not.toHaveBeenCalled()
    expect(api.preview.mock.calls[0][0].source).toEqual({ kind: 'host_paths', paths: ['D:\\NGC 7000\\light.fit', 'D:/dark.fit'] })
  })

  it('recovers an uncertain append by its original key without submitting again', async () => {
    const { owner, sync } = dependencies()
    const append = { asset_id: 44, expected_version: 8 }
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), append)
    workflow.sourceKind.value = 'host_paths'
    workflow.hostPaths.value = 'C:/M42.fit'
    await workflow.inspect()
    expect(api.preview.mock.calls[0][0]).toEqual({
      media_type: 'sequence', append_to: append, keep_duplicates: false, order: 'natural',
      source: { kind: 'host_paths', paths: ['C:/M42.fit'] },
    })
    workflow.editPlanDetails()
    api.commit.mockRejectedValueOnce(new Error('Disconnected'))
    await workflow.commit()
    expect(workflow.pendingCommit.value).toBe(true)
    await workflow.commit()
    await workflow.rerecheck()
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.preview).toHaveBeenCalledTimes(1)
    api.lookup.mockResolvedValueOnce({ operation_id: 7, kind: 'import' })
    await workflow.verifyCommit()
    expect(api.lookup).toHaveBeenLastCalledWith('import', api.commit.mock.calls[0][1], undefined, expect.any(AbortSignal))
    expect(workflow.phase.value).toBe('accepted')
  })

  it('uses the original source index for a renamed frame and preserves the draft after failed recheck', async () => {
    const { owner, sync } = dependencies()
    const frame = { kind: 'sequence_frame' as const, asset_id: 11, file_id: 7, expected_version: 2 }
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, frame)
    await workflow.inspect()
    workflow.editPlanDetails()
    workflow.setItemName(0, 'Frame 1')
    api.preview.mockRejectedValueOnce(new Error('Interrupted'))
    await workflow.rerecheck()
    expect(workflow.canCommit.value).toBe(false)
    expect(workflow.itemNames.value[0]).toBe('Frame 1')
    await workflow.rerecheck()
    expect(api.preview.mock.calls[2][0]).toMatchObject({
      media_type: 'image', names: [{ source_index: 0, name: 'Frame 1' }],
      source: { kind: 'plan', preview_id: 'preview-2', indices: [0] },
    })
    expect(workflow.canCommit.value).toBe(true)
  })

  it('never uploads or previews an existing selection against a different library with matching IDs', async () => {
    const { owner, sync, current } = dependencies()
    const browser = useAssetImport(owner, sync, vi.fn(), vi.fn())
    browser.files.value = [new File(['1'], 'M42.fit')]
    const copy = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source)
    const append = useAssetImport(owner, sync, vi.fn(), vi.fn(), { asset_id: 12, expected_version: 4 })
    append.hostPaths.value = 'C:/M42.fit'
    append.sourceKind.value = 'host_paths'
    current.value = { ...target, instanceId: 'other' }
    for (const flow of [browser, copy, append]) {
      expect(flow.canInspect.value).toBe(false)
      await flow.inspect()
    }
    expect(api.upload).not.toHaveBeenCalled()
    expect(api.preview).not.toHaveBeenCalled()
  })

  it('aborts the current upload, ignores its late result and never releases the handle in the other library', async () => {
    const { owner, sync, current } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit'), new File(['2'], 'M42b.fit')]
    let finishUpload!: (receipt: { upload_id: string }) => void
    api.upload.mockReturnValueOnce(new Promise(resolve => { finishUpload = resolve }))
    const inspecting = flow.inspect()
    await vi.waitFor(() => expect(api.upload).toHaveBeenCalledTimes(1))
    current.value = { ...target, instanceId: 'other' }
    expect(api.upload.mock.calls[0][1].aborted).toBe(true)
    expect(flow.busy.value).toBe(false)
    finishUpload({ upload_id: 'first' })
    await inspecting
    await flow.cancel()
    expect(api.upload).toHaveBeenCalledTimes(1)
    expect(api.preview).not.toHaveBeenCalled()
    expect(api.releaseUploads).not.toHaveBeenCalled()
  })

  it('invalidates a ready plan when the library changes and does not resume it on return', async () => {
    const { owner, sync, current } = dependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source)
    await flow.inspect()
    flow.editPlanDetails()
    await flow.rerecheck()
    expect(flow.canCommit.value).toBe(true)
    current.value = { ...target, instanceId: 'other' }
    await flow.commit()
    await flow.rerecheck()
    await flow.refreshPlan()
    current.value = target
    await flow.commit()
    expect(api.commit).not.toHaveBeenCalled()
    expect(api.readPlan).not.toHaveBeenCalled()
    expect(api.preview).toHaveBeenCalledTimes(2)
  })

  it('aborts stale submissions and lookups, then verifies only against the original library after restart', async () => {
    const { owner, sync, current } = dependencies()
    const accepted = vi.fn()
    const flow = useAssetImport(owner, sync, vi.fn(), accepted, undefined, source)
    await flow.inspect()
    flow.editPlanDetails()
    await flow.rerecheck()
    const submitted = flow.commit()
    current.value = { ...target, instanceId: 'other' }
    await submitted
    expect(api.commit.mock.calls[0][2].aborted).toBe(true)
    expect(flow.pendingCommit.value).toBe(true)
    await flow.verifyCommit()
    expect(api.lookup).not.toHaveBeenCalled()
    current.value = { ...target, runtimeId: 'restarted' }
    api.lookup.mockResolvedValue({ operation_id: 15, kind: 'import' })
    const lookup = flow.verifyCommit()
    current.value = { ...target, instanceId: 'other' }
    await lookup
    expect(api.lookup.mock.calls[0][3].aborted).toBe(true)
    expect(accepted).not.toHaveBeenCalled()
    current.value = { ...target, runtimeId: 'again' }
    await flow.verifyCommit()
    expect(api.lookup).toHaveBeenLastCalledWith('import', api.commit.mock.calls[0][1], undefined, expect.any(AbortSignal))
    expect(accepted).toHaveBeenCalledExactlyOnceWith(15)
    expect(api.commit).toHaveBeenCalledTimes(1)
  })

  it('revokes the last preview before releasing uploads, even after the displayed selection changed', async () => {
    const { owner, sync } = dependencies()
    const close = vi.fn()
    const flow = useAssetImport(owner, sync, close, vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit')]
    api.preview.mockResolvedValueOnce(plan('first')).mockResolvedValueOnce(plan('rechecked'))
    await flow.inspect()
    flow.keepDuplicates.value = true
    await flow.rerecheck()
    flow.returnToSelection()
    flow.files.value = [new File(['2'], 'M43.fit')]
    expect(flow.plan.value).toBeUndefined()
    let revoked!: () => void
    api.cancelPreview.mockReturnValueOnce(new Promise<void>(resolve => { revoked = resolve }))
    const cancelling = flow.cancel()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledExactlyOnceWith('rechecked', undefined)
    expect(api.releaseUploads).not.toHaveBeenCalled()
    expect(close).not.toHaveBeenCalled()
    revoked()
    await cancelling
    expect(api.releaseUploads).toHaveBeenCalledExactlyOnceWith([api.upload.mock.calls[0][2]], undefined)
    expect(close).toHaveBeenCalledTimes(1)
  })

  it('retries only the upload release after the preview was revoked', async () => {
    const { owner, sync } = dependencies()
    const close = vi.fn()
    const flow = useAssetImport(owner, sync, close, vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit'), new File(['2'], 'M43.fit')]
    await flow.inspect()
    flow.editPlanDetails()
    expect(flow.canCommit.value).toBe(true)
    api.releaseUploads.mockRejectedValueOnce(new Error('Offline'))
    await flow.cancel()
    expect(close).not.toHaveBeenCalled()
    expect(flow.phase.value).toBe('selecting')
    expect(flow.plan.value).toBeUndefined()
    expect(flow.activeItems.value).toEqual([])
    expect(flow.canCommit.value).toBe(false)
    await flow.commit()
    expect(api.commit).not.toHaveBeenCalled()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledTimes(1)
    expect(api.releaseUploads).toHaveBeenCalledTimes(2)
    expect(api.releaseUploads).toHaveBeenLastCalledWith(api.upload.mock.calls.map(call => call[2]), undefined)
    expect(close).toHaveBeenCalledTimes(1)
  })

  it('retains a draft for another cancellation attempt if revocation failed', async () => {
    const { owner, sync } = dependencies()
    const close = vi.fn()
    const flow = useAssetImport(owner, sync, close, vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit')]
    await flow.inspect()
    api.cancelPreview.mockRejectedValueOnce(new Error('Offline'))
    await flow.cancel()
    expect(flow.busy.value).toBe(false)
    expect(api.releaseUploads).not.toHaveBeenCalled()
    expect(close).not.toHaveBeenCalled()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledTimes(2)
    expect(api.releaseUploads).toHaveBeenCalledTimes(1)
    expect(close).toHaveBeenCalledTimes(1)
  })

  it('keeps a second draft intact while only the submitting dialog reconciles an uncertain import', async () => {
    const { owner, sync } = dependencies()
    const acceptedDraft = vi.fn()
    const acceptedOther = vi.fn()
    const draft = useAssetImport(owner, sync, vi.fn(), acceptedDraft)
    const other = useAssetImport(owner, sync, vi.fn(), acceptedOther, undefined, source)
    draft.files.value = [new File(['1'], 'Lights.fit')]
    api.preview.mockResolvedValueOnce(plan('lights')).mockResolvedValueOnce(plan('other', { role: 'capture' }))
    await draft.inspect()
    draft.editPlanDetails()
    await other.inspect()
    other.editPlanDetails()
    expect(draft.canCommit.value).toBe(true)

    api.commit.mockRejectedValueOnce(new Error('Disconnected'))
    await other.commit()
    expect(other.pendingCommit.value).toBe(true)
    expect(draft.otherImportPending.value).toBe(true)
    expect(draft.pendingCommit.value).toBe(false)
    expect(draft.canCommit.value).toBe(false)
    await draft.commit()
    await draft.verifyCommit()
    const third = useAssetImport(owner, sync, vi.fn(), vi.fn())
    expect(third.otherImportPending.value).toBe(true)
    expect(third.canVerify.value).toBe(false)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.lookup).toHaveBeenCalledTimes(1)

    api.lookup.mockResolvedValueOnce({ operation_id: 19, kind: 'import' })
    await other.verifyCommit()
    expect(acceptedOther).toHaveBeenCalledExactlyOnceWith(19)
    expect(acceptedDraft).not.toHaveBeenCalled()
    expect(draft.phase.value).toBe('details')
    expect(draft.otherImportPending.value).toBe(false)
    expect(draft.canCommit.value).toBe(true)
    await draft.commit()
    expect(api.commit).toHaveBeenLastCalledWith('lights', expect.any(String), expect.any(AbortSignal))
    expect(acceptedDraft).toHaveBeenCalledExactlyOnceWith(7)
    expect(api.upload).toHaveBeenCalledTimes(1)
  })

  it.each(['close', 'dispose'])('keeps only the original import key across %s and a same-library restart', async mode => {
    const { owner, sync, current } = dependencies()
    const scope = effectScope()
    const flow = scope.run(() => useAssetImport(owner, sync, vi.fn(), vi.fn()))!
    flow.files.value = [new File(['1'], 'M42.fit')]
    await flow.inspect()
    flow.editPlanDetails()
    const submitted = flow.commit()
    if (mode === 'close') await flow.cancel()
    scope.stop()
    await submitted
    const [, key, signal] = api.commit.mock.calls[0]
    expect(signal.aborted).toBe(true)
    expect(api.releaseUploads).not.toHaveBeenCalled()
    expect(api.cancelPreview).not.toHaveBeenCalled()
    current.value = { ...target, instanceId: 'other' }
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
    expect(useAssetImport(dependencies().owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
    current.value = { ...target, runtimeId: 'new-runtime' }
    const accepted = vi.fn()
    const reopened = useAssetImport(owner, sync, vi.fn(), accepted, undefined, source)
    expect(reopened.pendingCommit.value).toBe(true)
    expect(reopened.files.value).toEqual([])
    expect(reopened.plan.value).toBeUndefined()
    await reopened.inspect()
    await reopened.commit()
    api.lookup.mockResolvedValueOnce({ operation_id: 17, kind: 'export' })
    await reopened.verifyCommit()
    expect(accepted).not.toHaveBeenCalled()
    api.lookup.mockResolvedValueOnce({ operation_id: 18, kind: 'import' })
    await reopened.verifyCommit()
    expect(api.lookup).toHaveBeenLastCalledWith('import', key, undefined, expect.any(AbortSignal))
    expect(accepted).toHaveBeenCalledExactlyOnceWith(18)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.preview).toHaveBeenCalledTimes(1)
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
  })

  it('allows an explicit dismissal after a lookup miss without replaying or releasing a possibly accepted plan', async () => {
    const { owner, sync } = dependencies()
    const close = vi.fn()
    const flow = useAssetImport(owner, sync, close, vi.fn())
    flow.files.value = [new File(['1'], 'M42.fit')]
    await flow.inspect()
    flow.editPlanDetails()
    api.commit.mockRejectedValueOnce(new Error('Disconnected'))
    await flow.commit()
    flow.dismissCheck()
    expect(close).not.toHaveBeenCalled()
    api.lookup.mockRejectedValueOnce(new ApiError({ kind: 'http', status: 404, code: 'RESOURCE_NOT_FOUND' }))
    await flow.verifyCommit()
    expect(flow.pendingCommit.value).toBe(true)
    flow.dismissCheck()
    expect(close).toHaveBeenCalledTimes(1)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.cancelPreview).not.toHaveBeenCalled()
    expect(api.releaseUploads).not.toHaveBeenCalled()
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
  })

  it('omits independent optics and camera fields when keeping the copied setup', async () => {
    api.preview.mockResolvedValueOnce(plan('with-setup', { equipment_setup_id: 9, camera_id: 3, primary_optics_id: 4 }))
    const { owner, sync } = dependencies()
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source, 'sequence')
    await workflow.inspect()
    workflow.editPlanDetails()
    await workflow.rerecheck()
    const body = api.preview.mock.calls.at(-1)?.[0]
    expect(body.equipment_setup_id).toBe(9)
    expect(body).not.toHaveProperty('camera_id')
    expect(body).not.toHaveProperty('primary_optics_id')
  })

  it('sends explicit nulls when a user clears copied values', async () => {
    api.preview.mockResolvedValueOnce(plan('preview-1', {
      frame_type: 'light', role: 'capture', notes: 'Source note',
      is_calibrated: false, capture_fields: { exposure_s: 300 }, camera_id: 3,
    }))
    const { owner, sync } = dependencies()
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, source, 'sequence')
    await workflow.inspect()

    workflow.frameType.value = ''
    workflow.notes.value = ''
    workflow.exposure.value = ''
    workflow.cameraId.value = undefined
    workflow.isCalibrated.value = undefined
    await nextTick()
    await workflow.rerecheck()

    const [submitted] = api.preview.mock.calls.at(-1) as [{ frame_type?: unknown; notes?: unknown; capture_fields?: Record<string, unknown>; camera_id?: unknown; is_calibrated?: unknown }]
    expect(submitted.frame_type).toBeNull()
    expect(submitted.notes).toBeNull()
    expect(submitted.capture_fields?.exposure_s).toBeNull()
    expect(submitted.camera_id).toBeNull()
    expect(submitted.is_calibrated).toBeNull()
  })
})
