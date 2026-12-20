import type { ApiClient } from '@/api/client'
import type { RequestTarget } from '@/api/types'
type StorageTarget = Extract<RequestTarget, { scope: 'storage' }>
import type { AcceptedOperation, AssetDeletionImpact, CancelReceipt, DeleteReceipt, ExportReceipt, FrameDeleteReceipt, FrameDeletionImpact, ImportInput, ImportOperationReceipt, ImportPlan, MediaCapabilities, OpenFolderResult, OperationDetail, OperationPage } from '@/api/media/mediaTypes'
import { parseAcceptedOperation, parseAssetDeletionImpact, parseCancelReceipt, parseDeleteReceipt, parseExportReceipt, parseFrameDeleteReceipt, parseFrameDeletionImpact, parseImportOperationReceipt, parseImportPlan, parseMediaCapabilities, parseOpenFolderResult, parseOperationDetail, parseOperationPage, parseRepairPreview } from '@/api/media/mediaSchema'

const capabilitiesPath = '/media/capabilities'
const uploadsPath = '/asset-uploads'
const importsPath = '/asset-imports'
const operationsPath = '/storage/operations'
const exportsPath = '/asset-exports'

export function mediaService(client: ApiClient, target: StorageTarget) {
  return {
    capabilities(signal?: AbortSignal): Promise<MediaCapabilities> {
      return client.json(capabilitiesPath, { target, signal, parse: parseMediaCapabilities })
    },

    upload(file: File, signal?: AbortSignal, requestedUploadId = crypto.randomUUID()) {
      const uploadId = requestedUploadId
      const path = uploadsPath + '/' + encodeURIComponent(uploadId)
      return client.upload(path, file, {
        target,
        signal,
        parse(value) {
          if (!value || typeof value !== 'object') throw new TypeError('Invalid upload receipt')
          const receipt = value as Record<string, unknown>
          if (receipt.upload_id !== uploadId || receipt.size_bytes !== file.size || typeof receipt.expires_at_utc !== 'string')
            throw new TypeError('Invalid upload receipt')
          return { upload_id: uploadId, size_bytes: file.size, expires_at_utc: receipt.expires_at_utc }
        },
      })
    },

    releaseUploads(uploadIds: string[], signal?: AbortSignal): Promise<unknown> {
      return client.json(uploadsPath + '/release', { target, signal, method: 'POST', body: { upload_ids: uploadIds } })
    },

    preview(input: ImportInput, signal?: AbortSignal): Promise<ImportPlan> {
      return client.json(importsPath + '/preview', { target, signal, method: 'POST', body: input, parse: parseImportPlan })
    },

    readPlan(previewId: string, after?: string, signal?: AbortSignal): Promise<ImportPlan> {
      const query = after ? '?after=' + encodeURIComponent(after) : ''
      return client.json(importsPath + '/preview/' + encodeURIComponent(previewId) + query, { target, signal, parse: parseImportPlan })
    },

    cancelPreview(previewId: string, signal?: AbortSignal): Promise<unknown> {
      return client.json(importsPath + '/preview/' + encodeURIComponent(previewId), { target, signal, method: 'DELETE' })
    },

    commit(previewId: string, idempotencyKey: string, signal?: AbortSignal): Promise<AcceptedOperation> {
      return client.json(importsPath, {
        target,
        signal,
        method: 'POST',
        body: { preview_id: previewId, idempotency_key: idempotencyKey },
        parse: parseAcceptedOperation,
      })
    },

    importReceipt(operationId: number, after?: string, signal?: AbortSignal): Promise<ImportOperationReceipt> {
      const query = after ? '?after=' + encodeURIComponent(after) : ''
      return client.json(`${importsPath}/${operationId}${query}`, { target, signal, parse: parseImportOperationReceipt })
    },

    retryImport(operationId: number, unitIndices: number[], idempotencyKey: string, previewId?: string, signal?: AbortSignal): Promise<AcceptedOperation> {
      return client.json(`${importsPath}/${operationId}/retry`, {
        target,
        signal,
        method: 'POST',
        body: { unit_indices: unitIndices, idempotency_key: idempotencyKey, ...(previewId ? { preview_id: previewId } : {}) },
        parse: parseAcceptedOperation,
      })
    },

    cancelImport(operationId: number, signal?: AbortSignal): Promise<CancelReceipt> {
      return client.json(`${importsPath}/${operationId}/cancel`, {
        target,
        signal,
        method: 'POST',
        body: {},
        parse: parseCancelReceipt,
      })
    },

    operations(query: { kind?: string; view?: 'active' | 'attention' | 'all'; after?: string; limit?: number } = {}, signal?: AbortSignal): Promise<OperationPage> {
      const params = new URLSearchParams()
      for (const [key, value] of Object.entries(query)) if (value !== undefined) params.set(key, String(value))
      return client.json(operationsPath + (params.size ? '?' + params : ''), { target, signal, parse: parseOperationPage })
    },

    operation(operationId: number, signal?: AbortSignal): Promise<OperationDetail> {
      return client.json(`${operationsPath}/${operationId}`, { target, signal, parse: parseOperationDetail })
    },

    lookup(kind: string, idempotencyKey: string, originalOperationId?: number, signal?: AbortSignal): Promise<OperationDetail> {
      return client.json(operationsPath + '/lookup', {
        target,
        signal,
        method: 'POST',
        body: { kind, idempotency_key: idempotencyKey, original_operation_id: originalOperationId },
        parse: parseOperationDetail,
      })
    },

    exportDestination(directory: string, signal?: AbortSignal) {
      return client.json('/asset-export-destinations', {
        target,
        signal,
        method: 'POST',
        body: { directory },
        parse(value) {
          if (!value || typeof value !== 'object') throw new TypeError('Invalid destination receipt')
          const result = value as Record<string, unknown>
          if (typeof result.destination !== 'string' || !result.destination || typeof result.display_name !== 'string'
            || typeof result.expires_at_utc !== 'string') throw new TypeError('Invalid destination receipt')
          return { destination: result.destination, display_name: result.display_name, expires_at_utc: result.expires_at_utc }
        },
      })
    },

    exportAsset(assetId: number, expectedVersion: number, destination: string, idempotencyKey: string, signal?: AbortSignal): Promise<AcceptedOperation> {
      return client.json(`/assets/${assetId}/exports`, {
        target,
        signal,
        method: 'POST',
        body: { expected_version: expectedVersion, destination, idempotency_key: idempotencyKey },
        parse: parseAcceptedOperation,
      })
    },

    exportOperation(operationId: number, signal?: AbortSignal): Promise<ExportReceipt> {
      return client.json(`${exportsPath}/${operationId}`, { target, signal, parse: parseExportReceipt })
    },

    verifyExport(operationId: number, destination: string, signal?: AbortSignal): Promise<AcceptedOperation> {
      return client.json(`${exportsPath}/${operationId}/verify`, {
        target, signal, method: 'POST', body: { destination }, parse: parseAcceptedOperation,
      })
    },

    cancelExport(operationId: number, signal?: AbortSignal): Promise<CancelReceipt> {
      return client.json(`${exportsPath}/${operationId}/cancel`, {
        target, signal, method: 'POST', body: {}, parse: parseCancelReceipt,
      })
    },

    openFolder(assetId: number, signal?: AbortSignal): Promise<OpenFolderResult> {
      return client.json(`/assets/${assetId}/open-folder`, { target, signal, method: 'POST', body: {}, parse: parseOpenFolderResult })
    },

    deletionImpact(assetId: number, signal?: AbortSignal): Promise<AssetDeletionImpact> {
      return client.json(`/assets/${assetId}/deletion-impact`, { target, signal, parse: parseAssetDeletionImpact })
    },

    deleteAsset(assetId: number, expectedVersion: number, confirmation: string, idempotencyKey: string, signal?: AbortSignal): Promise<DeleteReceipt> {
      return client.json(`/assets/${assetId}`, {
        target, signal, method: 'DELETE',
        body: { expected_version: expectedVersion, confirmation, idempotency_key: idempotencyKey },
        parse: parseDeleteReceipt,
      })
    },

    frameDeletionImpact(assetId: number, fileId: number, signal?: AbortSignal): Promise<FrameDeletionImpact> {
      return client.json(`/assets/${assetId}/files/${fileId}/deletion-impact`, { target, signal, parse: parseFrameDeletionImpact })
    },

    deleteFrame(assetId: number, fileId: number, expectedVersion: number, confirmation: string, idempotencyKey: string, signal?: AbortSignal): Promise<FrameDeleteReceipt> {
      return client.json(`/assets/${assetId}/files/${fileId}`, {
        target, signal, method: 'DELETE',
        body: { expected_version: expectedVersion, confirmation, idempotency_key: idempotencyKey },
        parse: parseFrameDeleteReceipt,
      })
    },

    previewRepair(assetId: number, fileId: number, expectedVersion: number, sourcePath: string, idempotencyKey: string, signal?: AbortSignal) {
      return client.json(`/assets/${assetId}/files/${fileId}/repairs`, {
        target, signal, method: 'POST',
        body: { expected_version: expectedVersion, source: { kind: 'host_paths', paths: [sourcePath] }, idempotency_key: idempotencyKey },
        parse: parseRepairPreview,
      })
    },

    repairFile(assetId: number, fileId: number, expectedVersion: number, sourcePath: string, idempotencyKey: string, confirmation: string, signal?: AbortSignal): Promise<AcceptedOperation> {
      return client.json(`/assets/${assetId}/files/${fileId}/repairs`, {
        target, signal, method: 'POST',
        body: { expected_version: expectedVersion, source: { kind: 'host_paths', paths: [sourcePath] }, idempotency_key: idempotencyKey, confirmation },
        parse: parseAcceptedOperation,
      })
    },
  }
}
