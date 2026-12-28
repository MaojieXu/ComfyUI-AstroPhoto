import { computed, effectScope, nextTick, shallowRef } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/errors'
import type { ImportInput } from '@/api/media/mediaTypes'
import { useAssetImport } from './useAssetImport'
import type { Owner, StorageTarget, Sync } from '../model/types'

const { api, getMediaServiceMock } = vi.hoisted(() => ({
  getMediaServiceMock: vi.fn(),
  api: {
    preview: vi.fn(),
    pickImportSources: vi.fn(),
    readPlan: vi.fn(),
    cancelPreview: vi.fn(),
    commit: vi.fn(),
    lookup: vi.fn(),
    releaseUploads: vi.fn(),
  },
}))

vi.mock('@/api/media/mediaService', () => ({ createMediaService: getMediaServiceMock }))

const libraryTarget: StorageTarget = { scope: 'storage', runtimeId: 'runtime', instanceId: 'instance' }
const imageCopySource = { kind: 'images' as const, items: [{ asset_id: 12, expected_version: 4 }] }
const importPlanItem = {
  source_index: 0, unit_index: 0, name: 'M42.fit', asset_name: 'M42', action: 'copy' as const,
  warnings: [], blockers: [],
}

function createImportPlan(previewId: string, initialValues: Record<string, unknown> | null = null) {
  return {
    preview_id: previewId, state: 'ready' as const, media_type: 'sequence' as const, ignored_count: 0,
    input_file_count: 1, planned_asset_count: 1, allowed: true, blockers: [], warnings: [],
    initial_values: initialValues, prefill_sources: [{ asset_id: 12, row_version: 4 }],
    items: [importPlanItem], total: 1, next_cursor: null,
  }
}

function createImportDependencies(tasksAvailable = true) {
  const current = shallowRef<StorageTarget>(libraryTarget)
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
    getMediaServiceMock.mockReturnValue(api)
    api.preview.mockResolvedValue(createImportPlan('preview-2'))
    api.readPlan.mockResolvedValue(createImportPlan('preview-1'))
    api.commit.mockResolvedValue({ operation_id: 7, kind: 'import', status: 'queued' })
    api.lookup.mockRejectedValue(new Error('not found'))
    api.cancelPreview.mockResolvedValue(undefined)
    api.pickImportSources.mockResolvedValue({ status: 'selected', label: 'M42', plan: createImportPlan('preview-2') })
  })

  it('submits edited metadata and original positions without a second preview', async () => {
    const { owner, sync } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    await flow.pickImportSources('folder', 'zh')
    expect(flow.name.value).toBe('M42')
    flow.name.value = 'Orion'
    flow.targetName.value = 'M42'
    api.pickImportSources.mockResolvedValueOnce({ status: 'cancelled' })
    await flow.pickImportSources('files', 'zh')
    expect(api.cancelPreview).not.toHaveBeenCalled()
    await Promise.all([flow.confirmImport(), flow.confirmImport()])
    expect(api.preview).not.toHaveBeenCalled()
    expect(api.commit).toHaveBeenCalledExactlyOnceWith('preview-2', expect.any(String), expect.any(AbortSignal),
      expect.objectContaining({ name: 'Orion', capture_fields: { target: 'M42' },
        source: { kind: 'plan', preview_id: 'preview-2', indices: [0] } }))
  })

  it('keeps edited image names until every page of an extended selection arrives', async () => {
    const { owner, sync } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, undefined, 'image')
    const initialPlan = { ...createImportPlan('initial'), media_type: 'image' }
    const combinedPlan = {
      ...initialPlan, preview_id: 'combined', input_file_count: 2, total: 2, planned_asset_count: 2, next_cursor: 'second',
    }
    api.pickImportSources.mockResolvedValueOnce({ status: 'selected', label: 'M42.fit', plan: initialPlan })
      .mockResolvedValueOnce({ status: 'selected', label: 'Night', plan: { ...combinedPlan, preview_id: 'interrupted' } })
      .mockResolvedValueOnce({ status: 'selected', label: 'Night', plan: combinedPlan })
    await flow.pickImportSources('files', 'en')
    flow.setItemName(0, 'Orion')
    api.readPlan.mockRejectedValueOnce(new Error('Offline'))
    await flow.pickImportSources('folder', 'en')
    expect(flow.plan.value?.preview_id).toBe('initial')
    expect(flow.itemNames.value).toEqual({ 0: 'Orion' })
    expect(api.cancelPreview).not.toHaveBeenCalled()
    api.readPlan.mockResolvedValueOnce({
      ...combinedPlan, next_cursor: null,
      items: [{ ...importPlanItem, source_index: 1, unit_index: 1, name: 'M43.fit', asset_name: 'M43' }],
    })
    await flow.pickImportSources('folder', 'en')
    expect(api.pickImportSources).toHaveBeenLastCalledWith('folder', 'image', 'en', expect.any(AbortSignal), undefined, 'initial')
    expect(api.cancelPreview).toHaveBeenCalledExactlyOnceWith('initial', expect.any(AbortSignal))
    await flow.confirmImport()
    expect(api.commit).toHaveBeenCalledExactlyOnceWith('combined', expect.any(String), expect.any(AbortSignal),
      expect.objectContaining({
        source: { kind: 'plan', preview_id: 'combined', indices: [0, 1] },
        names: [{ source_index: 0, name: 'Orion' }, { source_index: 1, name: 'M43' }],
      }))
  })

  it('revokes the previous selection on a media type change and starts a fresh list', async () => {
    const { owner, sync } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    await flow.pickImportSources('files', 'en')
    flow.mediaType.value = 'image'
    expect(flow.canCommit.value).toBe(false)
    await flow.pickImportSources('folder', 'en')
    expect(api.pickImportSources).toHaveBeenLastCalledWith('folder', 'image', 'en', expect.any(AbortSignal), undefined, undefined)
    expect(api.cancelPreview).toHaveBeenCalledTimes(1)
    flow.setItemName(0, 'M42-light')
    await flow.confirmImport()
    expect(api.commit.mock.calls[0][3].names).toEqual([{ source_index: 0, name: 'M42-light' }])
  })

  it('rechecks once without committing a stale plan after an error or target change', async () => {
    const { owner, sync, current } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource)
    await flow.inspect()
    flow.editPlanDetails()
    flow.notes.value = 'keep this draft'
    api.preview.mockRejectedValueOnce(new Error('offline'))
    await flow.confirmImport()
    expect(flow.notes.value).toBe('keep this draft')
    expect(flow.canCommit.value).toBe(false)
    api.preview.mockImplementationOnce(async () => {
      current.value = { ...libraryTarget, instanceId: 'other' }
      return createImportPlan('late')
    })
    await flow.confirmImport()
    expect(api.commit).not.toHaveBeenCalled()
  })

  it('keeps stable source indices when sorting and moving multiple places', async () => {
    const { owner, sync } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource)
    const planItems = [12, 5, 8, 3].map(sourceIndex => ({ ...importPlanItem, source_index: sourceIndex, name: 'frame' + sourceIndex }))
    api.preview.mockResolvedValueOnce({ ...createImportPlan('order'), items: planItems })
    await flow.inspect()
    flow.removeImportFile(8)
    flow.sortImportFiles('ascending')
    expect(flow.activeItems.value.map(i => i.source_index)).toEqual([3, 5, 12])
    flow.moveImportFile(12, -2)
    await flow.refreshEditedPlan()
    expect(api.preview.mock.calls[1][0].source.indices).toEqual([12, 3, 5])
  })

  it('uses server-projected values, requires a recheck after editing, and keeps user edits', async () => {
    api.preview.mockResolvedValueOnce(createImportPlan('preview-1', {
      frame_type: 'light', role: 'capture', is_calibrated: true, notes: 'Original note',
      capture_fields: { target: 'M42', captured_at: '2026-12-18T11:22:33Z', exposure_s: 300, gain: null },
      camera_id: 3,
    }))
    const { owner, sync } = createImportDependencies()
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource, 'sequence')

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
    await workflow.commitImportPlan()
    expect(api.commit).not.toHaveBeenCalled()

    await workflow.refreshEditedPlan()
    const [submitted] = api.preview.mock.calls.at(-1) as [ImportInput]
    expect(submitted.source).toEqual({ kind: 'plan', preview_id: 'preview-1', indices: [0] })
    expect(submitted.notes).toBe('Updated note')
    expect(workflow.canCommit.value).toBe(true)
  })

  it.each(['2026-12-18T11:22:33.123456Z', '2026-11-01T01:30:00.654321-05:00'])(
    'keeps the exact copied timestamp %s until the user changes or clears it',
    async original => {
      api.preview.mockResolvedValueOnce(createImportPlan('first', { capture_fields: { captured_at: original } }))
      const { owner, sync } = createImportDependencies()
      const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource, 'sequence')
      await workflow.inspect()
      workflow.editPlanDetails()
      expect(workflow.capturedAt.value).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/)
      workflow.notes.value = 'Only the notes changed'
      await workflow.refreshEditedPlan()
      expect(api.preview.mock.calls[1][0].capture_fields.captured_at).toBe(original)

      const edited = '2026-12-19T15:22:11'
      workflow.capturedAt.value = edited
      await workflow.refreshEditedPlan()
      expect(api.preview.mock.calls[2][0].capture_fields.captured_at).toBe(new Date(edited).toISOString())

      workflow.capturedAt.value = ''
      await workflow.refreshEditedPlan()
      expect(api.preview.mock.calls[3][0].capture_fields.captured_at).toBeNull()
    },
  )

  it('does not inspect or commit media plans while task operations are unavailable', async () => {
    const { owner, sync } = createImportDependencies(false)
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource, 'sequence')

    expect(workflow.canInspect.value).toBe(false)
    await workflow.inspect()
    await workflow.commitImportPlan()
    expect(api.preview).not.toHaveBeenCalled()
    expect(api.commit).not.toHaveBeenCalled()
  })

  it('retains the reviewed source order across metadata edits and prevents duplicate commits', async () => {
    const { owner, sync } = createImportDependencies()
    const accepted = vi.fn()
    const workflow = useAssetImport(owner, sync, vi.fn(), accepted, undefined, imageCopySource)
    const planItems = [5, 7, 9].map(sourceIndex => ({ ...importPlanItem, source_index: sourceIndex }))
    const orderedPlanItems = [planItems[2], planItems[0]]
    api.preview.mockResolvedValueOnce({ ...createImportPlan('first'), items: planItems })
      .mockResolvedValueOnce({ ...createImportPlan('sorted'), items: orderedPlanItems })
      .mockResolvedValueOnce({ ...createImportPlan('final'), items: orderedPlanItems })
    await workflow.inspect()
    expect(workflow.phase.value).toBe('review')
    await workflow.commitImportPlan()
    expect(api.commit).not.toHaveBeenCalled()
    workflow.removeImportFile(7)
    workflow.moveImportFile(9, -1)
    workflow.editPlanDetails()
    expect(workflow.phase.value).toBe('review')
    await workflow.refreshEditedPlan()
    expect(api.preview.mock.calls[1][0]).toMatchObject({
      source: { kind: 'plan', preview_id: 'first', indices: [9, 5] }, order: 'explicit',
    })
    workflow.editPlanDetails()
    workflow.name.value = 'M42'
    expect(workflow.canCommit.value).toBe(false)
    await workflow.refreshEditedPlan()
    expect(api.preview.mock.calls[2][0]).toMatchObject({
      source: { kind: 'plan', preview_id: 'sorted', indices: [9, 5] }, name: 'M42', order: 'explicit',
    })
    await Promise.all([workflow.commitImportPlan(), workflow.commitImportPlan()])
    await workflow.commitImportPlan()
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.commit).toHaveBeenCalledWith('final', expect.any(String), expect.any(AbortSignal))
    expect(accepted).toHaveBeenCalledExactlyOnceWith(7)
  })

  it('keeps the replacement preview for cancellation if a later page fails', async () => {
    const { owner, sync } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource)
    api.preview.mockResolvedValueOnce(createImportPlan('first'))
      .mockResolvedValueOnce({ ...createImportPlan('replacement'), next_cursor: 'next' })
    api.readPlan.mockRejectedValueOnce(new Error('Offline'))
    await flow.inspect()
    flow.editPlanDetails()
    flow.name.value = 'Lights'
    await flow.refreshEditedPlan()
    expect(flow.canCommit.value).toBe(false)
    expect(flow.importError.value).toBeInstanceOf(Error)
    expect(api.releaseUploads).not.toHaveBeenCalled()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledExactlyOnceWith('replacement', undefined)
  })

  it('rechecks changed import settings without automatically resubmitting', async () => {
    const { owner, sync } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource)
    api.preview.mockResolvedValueOnce(createImportPlan('settings', { role: 'capture' }))
    await flow.inspect()
    flow.editPlanDetails()
    api.commit.mockRejectedValueOnce(new ApiError({
      kind: 'http', status: 409, code: 'REVISION_CONFLICT', details: { reason: 'import_settings_changed' },
    }))
    await flow.commitImportPlan()
    expect(flow.phase.value).toBe('review')
    expect(api.preview).toHaveBeenCalledTimes(2)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(flow.activeItems.value[0]?.name).toBe('M42.fit')
    await flow.cancel()
  })

  it('clears a rejected submission without looking up a receipt or losing draft ownership', async () => {
    const { owner, sync } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    await flow.pickImportSources('files', 'en')
    const rejection = new ApiError({ kind: 'http', status: 409, code: 'REVISION_CONFLICT' })
    api.commit.mockRejectedValueOnce(rejection)
    await flow.commitImportPlan()
    expect(flow.importError.value).toBe(rejection)
    expect(flow.pendingCommit.value).toBe(false)
    expect(api.lookup).not.toHaveBeenCalled()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledExactlyOnceWith('preview-2', undefined)
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
  })

  it('recovers an uncertain append by its original key without submitting again', async () => {
    const { owner, sync } = createImportDependencies()
    const append = { asset_id: 44, expected_version: 8 }
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), append)
    await workflow.pickImportSources('files', 'en')
    expect(api.pickImportSources).toHaveBeenCalledWith('files', 'sequence', 'en', expect.any(AbortSignal), append, undefined)
    api.commit.mockRejectedValueOnce(new Error('Disconnected'))
    await workflow.commitImportPlan()
    expect(workflow.pendingCommit.value).toBe(true)
    await workflow.commitImportPlan()
    await workflow.refreshEditedPlan()
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.pickImportSources).toHaveBeenCalledTimes(1)
    api.lookup.mockResolvedValueOnce({ operation_id: 7, kind: 'import' })
    await workflow.refreshImportReceipt()
    expect(api.lookup).toHaveBeenLastCalledWith('import', api.commit.mock.calls[0][1], undefined, expect.any(AbortSignal))
    expect(workflow.phase.value).toBe('accepted')
  })

  it('uses the original source index for a renamed frame and preserves the draft after failed recheck', async () => {
    const { owner, sync } = createImportDependencies()
    const frame = { kind: 'sequence_frame' as const, asset_id: 11, file_id: 7, expected_version: 2 }
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, frame)
    await workflow.inspect()
    workflow.editPlanDetails()
    workflow.setItemName(0, 'Frame 1')
    api.preview.mockRejectedValueOnce(new Error('Interrupted'))
    await workflow.refreshEditedPlan()
    expect(workflow.canCommit.value).toBe(false)
    expect(workflow.itemNames.value[0]).toBe('Frame 1')
    await workflow.refreshEditedPlan()
    expect(api.preview.mock.calls[2][0]).toMatchObject({
      media_type: 'image', names: [{ source_index: 0, name: 'Frame 1' }],
      source: { kind: 'plan', preview_id: 'preview-2', indices: [0] },
    })
    expect(workflow.canCommit.value).toBe(true)
  })

  it('aborts the picker and ignores late results after a library switch', async () => {
    const { owner, sync, current } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn())
    let finishSelection!: (value: unknown) => void
    api.pickImportSources.mockReturnValueOnce(new Promise(resolve => { finishSelection = resolve }))
    const pending = flow.pickImportSources('files', 'en')
    current.value = { ...libraryTarget, instanceId: 'other' }
    expect(api.pickImportSources.mock.calls[0][3].aborted).toBe(true)
    finishSelection({ status: 'selected', label: 'old', plan: createImportPlan('old') })
    await pending
    expect(flow.plan.value).toBeUndefined()
    await flow.pickImportSources('folder', 'en')
    expect(api.pickImportSources).toHaveBeenCalledTimes(1)
    expect(api.cancelPreview).not.toHaveBeenCalled()
  })

  it('invalidates a ready plan when the library changes and does not resume it on return', async () => {
    const { owner, sync, current } = createImportDependencies()
    const flow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource)
    await flow.inspect()
    flow.editPlanDetails()
    await flow.refreshEditedPlan()
    expect(flow.canCommit.value).toBe(true)
    current.value = { ...libraryTarget, instanceId: 'other' }
    await flow.commitImportPlan()
    await flow.refreshEditedPlan()
    await flow.refreshPlan()
    current.value = libraryTarget
    await flow.commitImportPlan()
    expect(api.commit).not.toHaveBeenCalled()
    expect(api.readPlan).not.toHaveBeenCalled()
    expect(api.preview).toHaveBeenCalledTimes(2)
  })

  it('aborts stale submissions and lookups, then verifies only against the original library after restart', async () => {
    const { owner, sync, current } = createImportDependencies()
    const accepted = vi.fn()
    const flow = useAssetImport(owner, sync, vi.fn(), accepted, undefined, imageCopySource)
    await flow.inspect()
    flow.editPlanDetails()
    await flow.refreshEditedPlan()
    const submitted = flow.commitImportPlan()
    current.value = { ...libraryTarget, instanceId: 'other' }
    await submitted
    expect(api.commit.mock.calls[0][2].aborted).toBe(true)
    expect(flow.pendingCommit.value).toBe(true)
    await flow.refreshImportReceipt()
    expect(api.lookup).not.toHaveBeenCalled()
    current.value = { ...libraryTarget, runtimeId: 'restarted' }
    api.lookup.mockResolvedValue({ operation_id: 15, kind: 'import' })
    const receiptLookup = flow.refreshImportReceipt()
    current.value = { ...libraryTarget, instanceId: 'other' }
    await receiptLookup
    expect(api.lookup.mock.calls[0][3].aborted).toBe(true)
    expect(accepted).not.toHaveBeenCalled()
    current.value = { ...libraryTarget, runtimeId: 'again' }
    await flow.refreshImportReceipt()
    expect(api.lookup).toHaveBeenLastCalledWith('import', api.commit.mock.calls[0][1], undefined, expect.any(AbortSignal))
    expect(accepted).toHaveBeenCalledExactlyOnceWith(15)
    expect(api.commit).toHaveBeenCalledTimes(1)
  })

  it('retains a draft for another cancellation attempt if revocation failed', async () => {
    const { owner, sync } = createImportDependencies()
    const close = vi.fn()
    const flow = useAssetImport(owner, sync, close, vi.fn())
    await flow.pickImportSources('files', 'en')
    api.cancelPreview.mockRejectedValueOnce(new Error('Offline'))
    await flow.cancel()
    expect(flow.busy.value).toBe(false)
    expect(api.releaseUploads).not.toHaveBeenCalled()
    expect(close).not.toHaveBeenCalled()
    await flow.cancel()
    expect(api.cancelPreview).toHaveBeenCalledTimes(2)
    expect(close).toHaveBeenCalledTimes(1)
  })

  it('keeps a second draft intact while only the submitting dialog reconciles an uncertain import', async () => {
    const { owner, sync } = createImportDependencies()
    const acceptedDraft = vi.fn()
    const acceptedOther = vi.fn()
    const draft = useAssetImport(owner, sync, vi.fn(), acceptedDraft)
    const other = useAssetImport(owner, sync, vi.fn(), acceptedOther, undefined, imageCopySource)
    api.pickImportSources.mockResolvedValueOnce({ status: 'selected', label: 'Lights', plan: createImportPlan('lights') })
    api.preview.mockResolvedValueOnce(createImportPlan('other', { role: 'capture' }))
    await draft.pickImportSources('files', 'en')
    draft.editPlanDetails()
    await other.inspect()
    other.editPlanDetails()
    expect(draft.canCommit.value).toBe(true)

    api.commit.mockRejectedValueOnce(new Error('Disconnected'))
    await other.commitImportPlan()
    expect(other.pendingCommit.value).toBe(true)
    expect(draft.otherImportPending.value).toBe(true)
    expect(draft.pendingCommit.value).toBe(false)
    expect(draft.canCommit.value).toBe(false)
    await draft.commitImportPlan()
    await draft.refreshImportReceipt()
    const third = useAssetImport(owner, sync, vi.fn(), vi.fn())
    expect(third.otherImportPending.value).toBe(true)
    expect(third.canLookupImportReceipt.value).toBe(false)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.lookup).toHaveBeenCalledTimes(1)

    api.lookup.mockResolvedValueOnce({ operation_id: 19, kind: 'import' })
    await other.refreshImportReceipt()
    expect(acceptedOther).toHaveBeenCalledExactlyOnceWith(19)
    expect(acceptedDraft).not.toHaveBeenCalled()
    expect(draft.phase.value).toBe('details')
    expect(draft.otherImportPending.value).toBe(false)
    expect(draft.canCommit.value).toBe(true)
    await draft.commitImportPlan()
    expect(api.commit).toHaveBeenLastCalledWith('lights', expect.any(String), expect.any(AbortSignal), expect.any(Object))
    expect(acceptedDraft).toHaveBeenCalledExactlyOnceWith(7)
    expect(api.pickImportSources).toHaveBeenCalledTimes(1)
  })

  it.each(['close', 'dispose'])('keeps only the original import key across %s and a same-library restart', async disposalMode => {
    const { owner, sync, current } = createImportDependencies()
    const scope = effectScope()
    const flow = scope.run(() => useAssetImport(owner, sync, vi.fn(), vi.fn()))!
    await flow.pickImportSources('files', 'en')
    flow.editPlanDetails()
    const submitted = flow.commitImportPlan()
    if (disposalMode === 'close') await flow.cancel()
    scope.stop()
    await submitted
    const [, key, signal] = api.commit.mock.calls[0]
    expect(signal.aborted).toBe(true)
    expect(api.releaseUploads).not.toHaveBeenCalled()
    expect(api.cancelPreview).not.toHaveBeenCalled()
    current.value = { ...libraryTarget, instanceId: 'other' }
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
    expect(useAssetImport(createImportDependencies().owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
    current.value = { ...libraryTarget, runtimeId: 'new-runtime' }
    const accepted = vi.fn()
    const reopened = useAssetImport(owner, sync, vi.fn(), accepted, undefined, imageCopySource)
    expect(reopened.pendingCommit.value).toBe(true)
    expect(reopened.plan.value).toBeUndefined()
    await reopened.inspect()
    await reopened.commitImportPlan()
    api.lookup.mockResolvedValueOnce({ operation_id: 17, kind: 'export' })
    await reopened.refreshImportReceipt()
    expect(accepted).not.toHaveBeenCalled()
    api.lookup.mockResolvedValueOnce({ operation_id: 18, kind: 'import' })
    await reopened.refreshImportReceipt()
    expect(api.lookup).toHaveBeenLastCalledWith('import', key, undefined, expect.any(AbortSignal))
    expect(accepted).toHaveBeenCalledExactlyOnceWith(18)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.pickImportSources).toHaveBeenCalledTimes(1)
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
  })

  it('allows an explicit dismissal after a lookup miss without replaying or releasing a possibly accepted plan', async () => {
    const { owner, sync } = createImportDependencies()
    const close = vi.fn()
    const flow = useAssetImport(owner, sync, close, vi.fn())
    await flow.pickImportSources('files', 'en')
    flow.editPlanDetails()
    api.commit.mockRejectedValueOnce(new Error('Disconnected'))
    await flow.commitImportPlan()
    flow.dismissImportLookup()
    expect(close).not.toHaveBeenCalled()
    api.lookup.mockRejectedValueOnce(new ApiError({ kind: 'http', status: 404, code: 'RESOURCE_NOT_FOUND' }))
    await flow.refreshImportReceipt()
    expect(flow.pendingCommit.value).toBe(true)
    flow.dismissImportLookup()
    expect(close).toHaveBeenCalledTimes(1)
    expect(api.commit).toHaveBeenCalledTimes(1)
    expect(api.cancelPreview).not.toHaveBeenCalled()
    expect(api.releaseUploads).not.toHaveBeenCalled()
    expect(useAssetImport(owner, sync, vi.fn(), vi.fn()).pendingCommit.value).toBe(false)
  })

  it('omits independent optics and camera fields when keeping the copied setup', async () => {
    api.preview.mockResolvedValueOnce(createImportPlan('with-setup', { equipment_setup_id: 9, camera_id: 3, primary_optics_id: 4 }))
    const { owner, sync } = createImportDependencies()
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource, 'sequence')
    await workflow.inspect()
    workflow.editPlanDetails()
    await workflow.refreshEditedPlan()
    const body = api.preview.mock.calls.at(-1)?.[0]
    expect(body.equipment_setup_id).toBe(9)
    expect(body).not.toHaveProperty('camera_id')
    expect(body).not.toHaveProperty('primary_optics_id')
  })

  it('sends explicit nulls when a user clears copied values', async () => {
    api.preview.mockResolvedValueOnce(createImportPlan('preview-1', {
      frame_type: 'light', role: 'capture', notes: 'Source note',
      is_calibrated: false, capture_fields: { exposure_s: 300 }, camera_id: 3,
    }))
    const { owner, sync } = createImportDependencies()
    const workflow = useAssetImport(owner, sync, vi.fn(), vi.fn(), undefined, imageCopySource, 'sequence')
    await workflow.inspect()

    workflow.frameType.value = ''
    workflow.notes.value = ''
    workflow.exposure.value = ''
    workflow.cameraId.value = undefined
    workflow.isCalibrated.value = undefined
    await nextTick()
    await workflow.refreshEditedPlan()

    const [submitted] = api.preview.mock.calls.at(-1) as [ImportInput]
    expect(submitted.frame_type).toBeNull()
    expect(submitted.notes).toBeNull()
    expect(submitted.capture_fields?.exposure_s).toBeNull()
    expect(submitted.camera_id).toBeNull()
    expect(submitted.is_calibrated).toBeNull()
  })
})
