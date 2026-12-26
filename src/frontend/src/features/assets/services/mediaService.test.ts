import { describe, expect, it, vi } from 'vitest'
import type { ApiClient } from '@/api/client'
import type { StorageTarget } from '../model/types'
import { createMediaService } from '@/api/media/mediaService'

const storageTarget: StorageTarget = { scope: 'storage', runtimeId: 'runtime', instanceId: 'instance' }

describe('media service', () => {
  it('extends the native picker selection with a preview ID and no file paths', async () => {
    const json = vi.fn().mockResolvedValue({ status: 'cancelled' })
    const mediaApi = createMediaService({ json } as unknown as ApiClient, storageTarget)
    const signal = new AbortController().signal
    await mediaApi.pickImportSources('folder', 'image', 'zh', signal, undefined, 'initial')
    expect(json).toHaveBeenCalledExactlyOnceWith('/asset-imports/select', expect.objectContaining({
      target: storageTarget, signal, method: 'POST',
      body: { kind: 'folder', media_type: 'image', language: 'zh', preview_id: 'initial' },
    }))
  })

  it('releases a batch of uploads in one request on the original target', async () => {
    const json = vi.fn().mockResolvedValue(null)
    const mediaApi = createMediaService({ json } as unknown as ApiClient, storageTarget)
    await mediaApi.releaseUploads(['a', 'b'])
    expect(json).toHaveBeenCalledExactlyOnceWith('/asset-uploads/release', {
      target: storageTarget, signal: undefined, method: 'POST', body: { upload_ids: ['a', 'b'] },
    })
  })

  it('revokes an unused preview on its original target without a request body or a response parser', async () => {
    const json = vi.fn().mockResolvedValue(null)
    const mediaApi = createMediaService({ json } as unknown as ApiClient, storageTarget)
    await mediaApi.cancelPreview('preview-id')
    expect(json).toHaveBeenCalledExactlyOnceWith('/asset-imports/preview/preview-id', { target: storageTarget, signal: undefined, method: 'DELETE' })
  })

  it('keeps uploads, preview, confirmation and operation lookup on the selected storage target', async () => {
    const calls: { path: string; requestOptions: Record<string, unknown> }[] = []
    const apiClient = {
      upload: vi.fn(async (path: string, _file: File, requestOptions: { target: StorageTarget; parse: (value: unknown) => unknown }) => {
        calls.push({ path, requestOptions })
        return requestOptions.parse({ upload_id: path.split('/').at(-1), size_bytes: 3, expires_at_utc: '2026-12-18T10:00:00.000000Z' })
      }),
      json: vi.fn(async (path: string, requestOptions: Record<string, unknown>) => {
        calls.push({ path, requestOptions })
        const parse = requestOptions.parse as ((value: unknown) => unknown) | undefined
        if (path === '/asset-imports/preview') return parse?.({
          preview_id: 'p-1', state: 'ready', media_type: 'image', ignored_count: 0, input_file_count: 1,
          planned_asset_count: 1, allowed: true, blockers: [], warnings: [], items: [], total: 0, next_cursor: null,
        })
        if (path === '/asset-imports') return parse?.({ operation_id: 7, kind: 'import', status: 'queued' })
        if (path === '/storage/operations/7') return parse?.({
          operation_id: 7, kind: 'import', status: 'queued', phase: 'preparing', processed: 0, total: 1,
          cancel_requested: false, cancellable: true, cleanup_pending: false,
          created_at_utc: '2026-12-18T10:00:00.000000Z', updated_at_utc: '2026-12-18T10:00:00.000000Z',
          error: null, retryable_units: [], result: null,
        })
        throw new Error('Unexpected media route')
      }),
    } as unknown as ApiClient
    const mediaApi = createMediaService(apiClient, storageTarget)
    const file = new File(['abc'], 'M42.fit')
    const upload = await mediaApi.upload(file, undefined, '123e4567-e89b-42d3-a456-426614174000')
    const plan = await mediaApi.preview({ media_type: 'image', source: { kind: 'uploads', items: [
      { upload_id: upload.upload_id, name: file.name },
    ] } })
    const accepted = await mediaApi.commit(plan.preview_id, 'import-action-1')
    const operation = await mediaApi.getOperation(accepted.operation_id)

    expect(upload.upload_id).toBe('123e4567-e89b-42d3-a456-426614174000')
    expect(plan.allowed).toBe(true)
    expect(operation.status).toBe('queued')
    expect(calls.map(call => call.path)).toEqual([
      '/asset-uploads/123e4567-e89b-42d3-a456-426614174000',
      '/asset-imports/preview',
      '/asset-imports',
      '/storage/operations/7',
    ])
    expect(calls.every(call => call.requestOptions.target === storageTarget)).toBe(true)
    expect(calls[2].requestOptions.body).toEqual({ preview_id: 'p-1', idempotency_key: 'import-action-1' })
  })

  it('uses the documented delete and repair contracts', async () => {
    const calls: { path: string; requestOptions: Record<string, unknown> }[] = []
    const apiClient = {
      json: vi.fn(async (path: string, requestOptions: Record<string, unknown>) => {
        calls.push({ path, requestOptions })
        const parse = requestOptions.parse as ((value: unknown) => unknown) | undefined
        const method = requestOptions.method ?? 'GET'
        if (path.endsWith('/repairs') && !(requestOptions.body as Record<string, unknown>).confirmation)
          return parse?.({ asset_id: 9, file_id: 4, expected_version: 3, filename: 'original.fit',
            width: 64, height: 64, channels: 1, bit_depth: 16, sample_type: 'uint', confirmation: 'restore' })
        const responseBody = path === '/assets/9/deletion-impact'
              ? { asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
                blockers: [], affected_results: [], references: [], missing_file_ids: [] }
              : path === '/assets/9/files/4/deletion-impact'
                ? { asset_id: 9, file_id: 4, row_version: 2, remaining_count: 1, requires_asset_delete: false,
                  missing: false, allowed: true, blockers: [] }
                : method === 'DELETE' && path === '/assets/9'
                  ? { operation_id: 10, id: 9, deleted: true, managed_file_count: 1, cleanup_pending: false }
                  : method === 'DELETE' && path === '/assets/9/files/4'
                    ? { operation_id: 11, asset_id: 9, file_id: 4, row_version: 3, file_count: 1, excluded_count: 0, cleanup_pending: false }
                    : { operation_id: 12, kind: 'repair', status: 'queued' }
        return parse ? parse(responseBody) : responseBody
      }),
    } as unknown as ApiClient
    const mediaApi = createMediaService(apiClient, storageTarget)

    const assetImpact = await mediaApi.getAssetDeletionImpact(9)
    await mediaApi.deleteAsset(9, assetImpact.row_version, 'delete-token', 'delete-1')
    const frameImpact = await mediaApi.getFrameDeletionImpact(9, 4)
    await mediaApi.deleteFrame(9, 4, frameImpact.row_version, 'frame-token', 'delete-frame-1')
    const preview = await mediaApi.previewRepair(9, 4, 3, 'D:/Backup/004.fit', 'repair-1')
    await mediaApi.repairFile(9, 4, 3, 'D:/Backup/004.fit', 'repair-1', preview.confirmation)

    expect(calls.map(call => `${call.requestOptions.method ?? 'GET'} ${call.path}`)).toEqual([
      'GET /assets/9/deletion-impact',
      'DELETE /assets/9',
      'GET /assets/9/files/4/deletion-impact',
      'DELETE /assets/9/files/4',
      'POST /assets/9/files/4/repairs',
      'POST /assets/9/files/4/repairs',
    ])
    const repairBody = {
      expected_version: 3, source: { kind: 'host_paths', paths: ['D:/Backup/004.fit'] }, idempotency_key: 'repair-1',
    }
    expect(calls[4].requestOptions.body).toEqual(repairBody)
    expect(calls[5].requestOptions.body).toEqual({ ...repairBody, confirmation: 'restore' })
    expect(calls.every(call => call.requestOptions.target === storageTarget)).toBe(true)
  })

  it('reads an append receipt through the import operation route', async () => {
    const calls: { path: string; requestOptions: Record<string, unknown> }[] = []
    const apiClient = {
      json: vi.fn(async (path: string, requestOptions: Record<string, unknown>) => {
        calls.push({ path, requestOptions })
        const parse = requestOptions.parse as ((value: unknown) => unknown) | undefined
        return parse?.({
          operation_id: 12, kind: 'import', status: 'completed', phase: 'finished', processed: 2, total: 2,
          cancel_requested: false, cancellable: false, cleanup_pending: false,
          created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z', error: null,
          asset_id: 9, expected_version: 2, added_count: 2, file_count: 8, row_version: 3, retryable_units: [],
        })
      }),
    } as unknown as ApiClient

    const receipt = await createMediaService(apiClient, storageTarget).importReceipt(12)

    expect(calls[0].path).toBe('/asset-imports/12')
    expect('added_count' in receipt && receipt.added_count).toBe(2)
  })
})
