import { describe, expect, it, vi } from 'vitest'
import type { ApiClient } from '@/api/client'
import type { StorageTarget } from '../model/types'
import { mediaService } from '@/api/media/mediaService'

const target: StorageTarget = { scope: 'storage', runtimeId: 'runtime', instanceId: 'instance' }

describe('media service', () => {
  it('releases a batch of uploads in one request on the original target', async () => {
    const json = vi.fn().mockResolvedValue(null)
    const service = mediaService({ json } as unknown as ApiClient, target)
    await service.releaseUploads(['a', 'b'])
    expect(json).toHaveBeenCalledExactlyOnceWith('/asset-uploads/release', {
      target, signal: undefined, method: 'POST', body: { upload_ids: ['a', 'b'] },
    })
  })

  it('revokes an unused preview on its original target without a request body or a response parser', async () => {
    const json = vi.fn().mockResolvedValue(null)
    const service = mediaService({ json } as unknown as ApiClient, target)
    await service.cancelPreview('preview-id')
    expect(json).toHaveBeenCalledExactlyOnceWith('/asset-imports/preview/preview-id', { target, signal: undefined, method: 'DELETE' })
  })

  it('keeps uploads, preview, confirmation and operation lookup on the selected storage target', async () => {
    const calls: { path: string; options: Record<string, unknown> }[] = []
    const client = {
      upload: vi.fn(async (path: string, _file: File, options: { target: StorageTarget; parse: (value: unknown) => unknown }) => {
        calls.push({ path, options })
        return options.parse({ upload_id: path.split('/').at(-1), size_bytes: 3, expires_at_utc: '2026-12-18T10:00:00.000000Z' })
      }),
      json: vi.fn(async (path: string, options: Record<string, unknown>) => {
        calls.push({ path, options })
        const parse = options.parse as ((value: unknown) => unknown) | undefined
        if (path === '/asset-imports/preview') return parse?.({
          preview_id: 'p-1', state: 'ready', media_type: 'image', ignored_count: 0, input_file_count: 1,
          planned_asset_count: 1, allowed: true, blockers: [], warnings: [], items: [], total: 0, next_cursor: null,
        })
        if (path === '/asset-imports') return parse?.({ operation_id: 7, kind: 'import', status: 'queued' })
        if (path === '/storage/operations/7') return parse?.({
          operation_id: 7, kind: 'import', status: 'queued', phase: 'preparing', processed: 0, total: 1,
          cancel_requested: false, cancellable: true, can_verify_export: false, cleanup_pending: false,
          created_at_utc: '2026-12-18T10:00:00.000000Z', updated_at_utc: '2026-12-18T10:00:00.000000Z',
          error: null, retryable_units: [], result: null,
        })
        throw new Error('Unexpected media route')
      }),
    } as unknown as ApiClient
    const service = mediaService(client, target)
    const file = new File(['abc'], 'M42.fit')
    const upload = await service.upload(file, undefined, '123e4567-e89b-42d3-a456-426614174000')
    const plan = await service.preview({ media_type: 'image', source: { kind: 'uploads', items: [
      { upload_id: upload.upload_id, name: file.name },
    ] } })
    const accepted = await service.commit(plan.preview_id, 'import-action-1')
    const operation = await service.operation(accepted.operation_id)

    expect(upload.upload_id).toBe('123e4567-e89b-42d3-a456-426614174000')
    expect(plan.allowed).toBe(true)
    expect(operation.status).toBe('queued')
    expect(calls.map(item => item.path)).toEqual([
      '/asset-uploads/123e4567-e89b-42d3-a456-426614174000',
      '/asset-imports/preview',
      '/asset-imports',
      '/storage/operations/7',
    ])
    expect(calls.every(item => item.options.target === target)).toBe(true)
    expect(calls[2].options.body).toEqual({ preview_id: 'p-1', idempotency_key: 'import-action-1' })
  })

  it('uses the documented export, folder, delete and repair contracts', async () => {
    const calls: { path: string; options: Record<string, unknown> }[] = []
    const client = {
      json: vi.fn(async (path: string, options: Record<string, unknown>) => {
        calls.push({ path, options })
        const parse = options.parse as ((value: unknown) => unknown) | undefined
        const method = options.method ?? 'GET'
        if (path.endsWith('/repairs') && !(options.body as Record<string, unknown>).confirmation)
          return parse?.({ asset_id: 9, file_id: 4, expected_version: 3, filename: 'original.fit',
            width: 64, height: 64, channels: 1, bit_depth: 16, sample_type: 'uint', confirmation: 'restore' })
        const value = path === '/asset-export-destinations'
          ? { destination: 'temporary-token', display_name: 'Export folder', expires_at_utc: '2026-12-18T10:00:00Z' }
          : path === '/assets/9/open-folder'
            ? { asset_id: 9, opened: true }
            : path === '/assets/9/deletion-impact'
              ? { asset_id: 9, row_version: 2, allowed: true, managed_file_count: 1, estimated_bytes: 512,
                blockers: [], affected_results: [], references: [], missing_file_ids: [] }
              : path === '/assets/9/files/4/deletion-impact'
                ? { asset_id: 9, file_id: 4, row_version: 2, remaining_count: 1, requires_asset_delete: false,
                  missing: false, allowed: true, blockers: [] }
                : method === 'DELETE' && path === '/assets/9'
                  ? { operation_id: 10, id: 9, deleted: true, managed_file_count: 1, cleanup_pending: false }
                  : method === 'DELETE' && path === '/assets/9/files/4'
                    ? { operation_id: 11, asset_id: 9, file_id: 4, row_version: 3, file_count: 1, excluded_count: 0, cleanup_pending: false }
                    : { operation_id: 12, kind: path.endsWith('/repairs') ? 'repair' : 'export', status: 'queued' }
        return parse ? parse(value) : value
      }),
    } as unknown as ApiClient
    const service = mediaService(client, target)

    const destination = await service.exportDestination('D:/Export')
    await service.exportAsset(9, 2, destination.destination, 'export-1')
    await service.openFolder(9)
    const assetImpact = await service.deletionImpact(9)
    await service.deleteAsset(9, assetImpact.row_version, 'delete-token', 'delete-1')
    const frameImpact = await service.frameDeletionImpact(9, 4)
    await service.deleteFrame(9, 4, frameImpact.row_version, 'frame-token', 'delete-frame-1')
    const preview = await service.previewRepair(9, 4, 3, 'D:/Backup/004.fit', 'repair-1')
    await service.repairFile(9, 4, 3, 'D:/Backup/004.fit', 'repair-1', preview.confirmation)

    expect(calls.map(item => `${item.options.method ?? 'GET'} ${item.path}`)).toEqual([
      'POST /asset-export-destinations',
      'POST /assets/9/exports',
      'POST /assets/9/open-folder',
      'GET /assets/9/deletion-impact',
      'DELETE /assets/9',
      'GET /assets/9/files/4/deletion-impact',
      'DELETE /assets/9/files/4',
      'POST /assets/9/files/4/repairs',
      'POST /assets/9/files/4/repairs',
    ])
    expect(calls[1].options.body).toEqual({ expected_version: 2, destination: 'temporary-token', idempotency_key: 'export-1' })
    const repairBody = {
      expected_version: 3, source: { kind: 'host_paths', paths: ['D:/Backup/004.fit'] }, idempotency_key: 'repair-1',
    }
    expect(calls[7].options.body).toEqual(repairBody)
    expect(calls[8].options.body).toEqual({ ...repairBody, confirmation: 'restore' })
    expect(calls.every(item => item.options.target === target)).toBe(true)
  })

  it('reads an append receipt through the import operation route', async () => {
    const calls: { path: string; options: Record<string, unknown> }[] = []
    const client = {
      json: vi.fn(async (path: string, options: Record<string, unknown>) => {
        calls.push({ path, options })
        const parse = options.parse as ((value: unknown) => unknown) | undefined
        return parse?.({
          operation_id: 12, kind: 'import', status: 'completed', phase: 'finished', processed: 2, total: 2,
          cancel_requested: false, cancellable: false, can_verify_export: false, cleanup_pending: false,
          created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z', error: null,
          asset_id: 9, expected_version: 2, added_count: 2, file_count: 8, row_version: 3, retryable_units: [],
        })
      }),
    } as unknown as ApiClient

    const receipt = await mediaService(client, target).importReceipt(12)

    expect(calls[0].path).toBe('/asset-imports/12')
    expect('added_count' in receipt && receipt.added_count).toBe(2)
  })

  it('verifies an existing export with a new destination token and the original operation id', async () => {
    const calls: { path: string; options: Record<string, unknown> }[] = []
    const client = {
      json: vi.fn(async (path: string, options: Record<string, unknown>) => {
        calls.push({ path, options })
        const parse = options.parse as ((value: unknown) => unknown) | undefined
        return parse?.({ operation_id: 15, kind: 'export', status: 'queued' })
      }),
    } as unknown as ApiClient

    const result = await mediaService(client, target).verifyExport(15, 'fresh-destination-token')

    expect(result).toEqual({ operation_id: 15, kind: 'export', status: 'queued' })
    expect(calls).toHaveLength(1)
    expect(calls[0].path).toBe('/asset-exports/15/verify')
    expect(calls[0].options.method).toBe('POST')
    expect(calls[0].options.body).toEqual({ destination: 'fresh-destination-token' })
    expect(calls[0].options.body).not.toHaveProperty('idempotency_key')
  })
})
