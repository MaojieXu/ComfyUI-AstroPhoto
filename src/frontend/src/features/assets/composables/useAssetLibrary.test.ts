import { effectScope, ref } from 'vue'
import { afterEach, expect, it } from 'vitest'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { deferred, readyStatus } from '../../../../tests/support/runtimeFixtures'
import type { AssetDetail } from '../model/types'
import { useAssetLibrary } from './useAssetLibrary'

const cleanup: (() => void)[] = []
afterEach(() => { for (const release of cleanup.splice(0)) release() })
const waitForPendingRequests = () => new Promise<void>(resolve => setImmediate(resolve))

function file(file_id: number, position: number) {
  return {
    file_id, position, name: 'raw.fit', stored_filename: 'frame.zarr', file_format: 'zarr',
    size_bytes: 20, read_state: 'unchecked', media_properties: {}, conversion: {},
  }
}

async function setup() {
  const asset: AssetDetail = {
    id: 31, name: 'Series', media_type: 'sequence', role: 'capture', is_calibrated: false, frame_type: 'light', origin: 'imported',
    row_version: 2, file_count: 180, excluded_count: 0, created_at_utc: '2026-01-01', updated_at_utc: '2026-01-01',
    target: null, captured_at: null, filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: null, filter_name: null, exposure_s: null,
    total_exposure_s: null, unexcluded_exposure_s: null, match: null, notes: null,
    camera_id: 3, primary_optics_id: null, equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null,
    read_state: 'unchecked', size_bytes: 100,
  }
  const status = readyStatus()
  status.capabilities = { assets: { available: true }, asset_edit: { available: true }, tasks: { available: true } }
  const requests: URL[] = []
  const writes: unknown[] = []
  const replies = {
    receipt: async () => Response.json({
      operation_id: 27, kind: 'import', status: 'completed', phase: 'completed', processed: 1, total: 1,
      cancel_requested: false, cancellable: false, cleanup_pending: false,
      created_at_utc: '2026-01-01', updated_at_utc: '2026-01-01',
      planned_asset_count: 1, created_count: 1, failed_count: 0, remaining_count: 0, retryable_units: [],
      created: [{ unit_index: 0, media_type: 'sequence', asset_id: 45 }], failed: [], remaining: [], next_cursor: null,
    }),
    files: async (query: URLSearchParams) => Response.json({
      asset_id: 31, row_version: asset.row_version, total: 180, excluded_count: 0,
      items: [file(120, Number(query.get('start_position')))], next_cursor: 'file+1',
    }),
    patch: async () => Response.json(asset),
    list: async () => Response.json({ items: [asset], total: 3, next_cursor: 'first' }),
  }
  const owner = useRuntimeStatus(async (route, init) => {
    const url = new URL(route, 'http://localhost')
    requests.push(url)
    if (url.pathname.endsWith('/status')) return Response.json(status)
    if (url.pathname.endsWith('/asset-imports/27')) return replies.receipt()
    if (url.pathname.endsWith('/files')) return replies.files(url.searchParams)
    if (url.pathname.endsWith('/31')) {
      if (init.method === 'PATCH') {
        writes.push({ runtime: new Headers(init.headers).get('X-AstroPhoto-Runtime-ID'), body: JSON.parse(String(init.body)) })
        return replies.patch()
      }
      return Response.json(asset)
    }
    if (url.searchParams.get('media_type') === 'sequence') return replies.list()
    return Response.json({ items: [], total: 0, next_cursor: null })
  }, ['GET /assets', 'GET /assets/:id', 'GET /assets/:id/files', 'PATCH /assets/:id', 'GET /asset-imports/:operation_id'])
  await owner.refresh()
  const scope = effectScope()
  const sync = useRuntimeSync(undefined, owner)
  const active = ref(true)
  const library = scope.run(() => useAssetLibrary(owner, sync, active))!
  cleanup.push(() => { scope.stop(); sync.dispose() })
  await waitForPendingRequests()
  async function open(fileId = 120) {
    library.open({ ...asset, match: { file_id: fileId, position: 136, name: 'raw.fit', stored_filename: 'frame.zarr' } })
    await waitForPendingRequests()
  }
  async function restart() {
    status.runtime_id = 'new-runtime'
    await owner.refresh()
    await waitForPendingRequests()
  }
  return { asset, library, status, requests, writes, replies, open, restart, active, scope }
}

it('keeps a newer edit intact when a sequence receipt arrives late and allows an explicit retry', async () => {
  const { library, open, replies, requests } = await setup()
  const { selection } = library
  const pending = deferred<Response>()
  const receipt = replies.receipt
  replies.receipt = () => pending.promise
  selection.finishSelection(27)
  const read = selection.showResult()
  await open()
  expect(requests.some(url => url.pathname.endsWith('/asset-imports/27'))).toBe(true)
  library.edit()
  library.setField('notes', 'New draft')
  pending.resolve(await receipt())
  await read
  expect(library.selectedId.value).toBe(31)
  expect(library.editing.value).toBe(true)
  expect(library.draft.value.notes).toBe('New draft')
  expect(selection.sequenceOperation.value).toBe(27)
  expect(selection.resultHint.value).toBe(false)
  library.back()
  replies.receipt = receipt
  await selection.showResult()
  expect(library.selectedId.value).toBe(45)
  expect(selection.sequenceOperation.value).toBeUndefined()
})

it.each(['select', 'deactivate', 'dispose'])('discards a delayed receipt on %s', async action => {
  const { library, replies, active, scope } = await setup()
  const { selection } = library
  const pending = deferred<Response>()
  const receipt = replies.receipt
  replies.receipt = () => pending.promise
  selection.finishSelection(27)
  const read = selection.showResult()
  await waitForPendingRequests()
  expect(selection.resultBusy.value).toBe(true)
  if (action === 'select') {
    selection.beginSelection()
    selection.finishSelection()
  } else if (action === 'deactivate') {
    active.value = false
    active.value = true
  } else scope.stop()
  expect(selection.resultBusy.value).toBe(false)
  pending.resolve(await receipt())
  await read
  expect(library.selectedId.value).toBeUndefined()
  expect(selection.sequenceOperation.value).toBe(27)
  expect(selection.resultHint.value).toBe(false)
})

it('clears an old selection and all edit fields when the same numeric id exists in another store', async () => {
  const { library, status, writes, open, restart, requests } = await setup()
  await open()
  library.edit()
  library.draft.value.notes = 'Original store only'
  library.equipment.historical = true
  status.storage.instance_id = 'other'
  await restart()
  expect(library.selectedId.value).toBeUndefined()
  expect(library.editing.value).toBe(false)
  expect(library.draft.value).toEqual({})
  expect(library.equipment.selection.camera_id).toBeNull()
  expect(library.equipment.historical).toBe(false)
  expect(requests.filter(url => url.pathname.endsWith('/31'))).toHaveLength(1)
  expect(library.resumeEdit()).toBe(false)
  await library.save()
  expect(writes).toEqual([])
})

it('requires an explicit resume after a new runtime reads the same store and retains the opening version', async () => {
  const { library, writes, open, restart } = await setup()
  await open()
  library.edit()
  library.draft.value.notes = 'Keep this'
  await restart()
  expect(library.editIssue.value).toBe('draftRestart')
  await library.save()
  expect(writes).toEqual([])
  expect(library.resumeEdit()).toBe(true)
  await library.save()
  expect(writes).toEqual([{ runtime: 'new-runtime', body: { notes: 'Keep this', expected_version: 2 } }])
})

it('refuses to rebase a draft when the restarted runtime reports a later version', async () => {
  const { library, asset, writes, open, restart } = await setup()
  await open()
  library.edit()
  library.draft.value.notes = 'Preserved'
  asset.row_version++
  await restart()
  expect(library.editIssue.value).toBe('draftConflict')
  expect(library.resumeEdit()).toBe(false)
  await library.save()
  expect(writes).toEqual([])
  expect(library.draft.value.notes).toBe('Preserved')
})

it('checks the matched file identity at the inclusive offset and can return to the beginning', async () => {
  const { library, open, requests } = await setup()
  await open(121)
  expect(requests.find(url => url.pathname.endsWith('/files'))?.searchParams.get('start_position')).toBe('136')
  expect(library.matchedFileId.value).toBeUndefined()
  expect(library.matchMissing.value).toBe(true)
  library.showAllFiles()
  await waitForPendingRequests()
  expect(library.matchMissing.value).toBe(false)
  expect(requests.at(-1)?.searchParams.has('start_position')).toBe(false)
})

it('keeps list rows after a failed continuation, pauses the sentinel and retries only on request', async () => {
  const { library, requests, replies, asset } = await setup()
  replies.list = async () => Response.json({}, { status: 503 })
  await library.loadMore('sequence')
  expect(library.loadMoreError.value.sequence).toBeTruthy()
  expect(library.data('sequence')?.items).toHaveLength(1)
  await library.loadMore('sequence')
  expect(requests.filter(url => url.searchParams.has('after'))).toHaveLength(1)
  replies.list = async () => Response.json({ items: [{ ...asset, id: 32 }], total: 3, next_cursor: 'second' })
  await library.retryLoadMore('sequence')
  expect(library.loadMoreError.value.sequence).toBeUndefined()
  expect(library.data('sequence')?.items.map(item => item.id)).toEqual([31, 32])
  replies.list = async () => Response.json({ items: [], total: 3, next_cursor: 'first' })
  await library.loadMore('sequence')
  expect(library.loadMoreError.value.sequence).toBeInstanceOf(TypeError)
})

it('does not paginate retained rows while the list is refreshing or when its filters have changed', async () => {
  const { library, requests } = await setup()
  library.retrySection('sequence')
  await library.loadMore('sequence')
  await waitForPendingRequests()
  library.query.value = 'changed'
  await library.loadMore('sequence')
  expect(requests.some(url => url.searchParams.has('after'))).toBe(false)
})

it('discards late continuations after leaving a selection and refreshing the category', async () => {
  const { library, open, replies, asset } = await setup()
  await open()
  const list = deferred<Response>()
  const files = deferred<Response>()
  const original = replies.list
  replies.list = () => list.promise
  replies.files = () => files.promise
  const pendingList = library.loadMore('sequence')
  const pendingFiles = library.loadFilePage('file+1')
  library.back()
  replies.list = original
  library.retrySection('sequence')
  await waitForPendingRequests()
  expect(library.filePageBusy.value).toBe(false)
  expect(library.loadMoreBusy.value).toBeNull()
  list.resolve(Response.json({ items: [{ ...asset, id: 32 }], total: 2, next_cursor: null }))
  files.resolve(Response.json({}, { status: 503 }))
  await Promise.all([pendingList, pendingFiles])
  expect(library.data('sequence')?.items.map(item => item.id)).toEqual([31])
  expect(library.filePageError.value).toBeUndefined()
  expect(library.loadMoreError.value.sequence).toBeUndefined()
  expect(library.matchedFileId.value).toBeUndefined()
})

it('serializes file continuations, keeps rows after errors, and discards duplicates on explicit retry', async () => {
  const { library, open, requests, replies } = await setup()
  await open()
  expect(library.matchedFileId.value).toBe(120)
  const pending = deferred<Response>()
  replies.files = () => pending.promise
  const first = library.loadFilePage('file+1')
  expect(library.filePageBusy.value).toBe(true)
  await library.loadFilePage('file+1')
  pending.resolve(Response.json({}, { status: 500 }))
  await first
  expect(library.filePageBusy.value).toBe(false)
  expect(library.filePageError.value).toBeTruthy()
  expect(library.matchedFileId.value).toBe(120)
  await library.loadFilePage('file+1')
  const sent = requests.filter(url => url.searchParams.has('after'))
  expect(sent).toHaveLength(1)
  expect(sent[0].searchParams.has('start_position')).toBe(false)
  replies.files = async () => Response.json({
    asset_id: 31, row_version: 2, total: 180, excluded_count: 0,
    items: [file(120, 136), file(122, 140)], next_cursor: null,
  })
  await library.retryFilePage()
  expect(library.filePageError.value).toBeUndefined()
  const files = library.files.value
  expect(files.phase === 'ready' && files.data.items.map(item => item.file_id)).toEqual([120, 122])
})

it('restores the search and its original expansion when image selection ends', async () => {
  const { library, asset } = await setup()
  library.expanded.value = ['sequence', 'asset-31']
  library.visibleTypes.value = ['sequence']
  library.query.value = 'Series'
  library.expanded.value = ['sequence']
  const { selection } = library
  selection.beginSelection()
  library.query.value = ''
  library.visibleTypes.value = []
  selection.toggleImageSelection({ ...asset, media_type: 'image', id: 54 })
  selection.toggleImageSelection({ ...asset, media_type: 'image', id: 42, row_version: 3 })
  expect(selection.imageSource.value).toEqual({
    kind: 'images', items: [{ asset_id: 54, expected_version: 2 }, { asset_id: 42, expected_version: 3 }],
  })
  expect(selection.hiddenCount.value).toBe(2)
  selection.finishSelection()
  expect(selection.selectedImages.value).toEqual([])
  expect(library.query.value).toBe('Series')
  expect(library.visibleTypes.value).toEqual(['sequence'])
  expect(library.expanded.value).toEqual(['sequence'])
  library.query.value = ''
  expect(library.expanded.value).toEqual(['sequence', 'asset-31'])
})

it('drops pending sequence results and image picks when switching libraries', async () => {
  const { library, status, restart, asset } = await setup()
  const { selection } = library
  library.query.value = 'original store'
  selection.finishSelection(27)
  selection.beginSelection()
  selection.toggleImageSelection({ ...asset, media_type: 'image' })
  status.storage.instance_id = 'other'
  await restart()
  expect(selection.selectedImages.value).toEqual([])
  expect(selection.selectingImages.value).toBe(false)
  expect(selection.sequenceOperation.value).toBeUndefined()
  expect(library.query.value).toBe('')
})

it.each(['conflict', 'lost'])('keeps local edits during explicit reconciliation of a %s response', async mode => {
  const { library, asset, writes, open, replies } = await setup()
  await open()
  library.edit()
  library.setField('notes', 'Local')
  replies.patch = async () => {
    if (mode === 'lost') throw new TypeError('offline')
    return Response.json({ error: { code: 'REVISION_CONFLICT', message: 'conflict' }, request_id: 'abc' }, { status: 409 })
  }
  await library.save()
  expect(library.editIssue.value).toBe(mode === 'lost' ? 'draftUnknown' : 'draftConflict')
  asset.row_version = 3
  asset.capture_fields = { exposure_s: 22 }
  await library.compareLatest()
  expect(library.latest.value?.capture_fields.exposure_s).toBe(22)
  expect(library.draft.value.notes).toBe('Local')
  expect(library.canSave.value).toBe(false)
  library.continueEditing()
  expect(library.draft.value).toMatchObject({ notes: 'Local', exposure_s: 22 })
  expect(writes).toHaveLength(1)
  expect(library.canSave.value).toBe(true)
})
