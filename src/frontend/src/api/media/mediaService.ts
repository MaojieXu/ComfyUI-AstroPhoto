import type { ApiClient } from '@/api/client'
import type { RequestTarget } from '@/api/types'
type StorageTarget = Extract<RequestTarget, { scope: 'storage' }>
import type {
  AcceptedOperationResponse, AssetDeletionImpactResponse, CancelReceipt, DeleteReceipt,
  FrameDeleteReceipt, FrameDeletionImpactResponse, ImportInput, ImportOperationReceipt, ImportPlanResponse,
  MediaCapabilitiesResponse, OperationDetailResponse, OperationListQuery, OperationPageResponse,
} from '@/api/media/mediaTypes'
import { parseAcceptedOperation, parseAssetDeletionImpact, parseCancelReceipt, parseDeleteReceipt, parseFrameDeleteReceipt, parseFrameDeletionImpact, parseImportOperationReceipt, parseImportPlan, parseMediaCapabilities, parseOperationDetail, parseOperationPage, parseRepairPreview } from '@/api/media/mediaSchema'

const capabilitiesPath = '/media/capabilities'
const uploadsPath = '/asset-uploads'
const importsPath = '/asset-imports'
const operationsPath = '/storage/operations'

export function createMediaService(mediaClient: ApiClient, storageTarget: StorageTarget) {
  return {
    getMediaCapabilities(signal?: AbortSignal): Promise<MediaCapabilitiesResponse> {
      return mediaClient.json(capabilitiesPath, { target: storageTarget, signal, parse: parseMediaCapabilities })
    },

    upload(file: File, signal?: AbortSignal, requestedUploadId = crypto.randomUUID()) {
      const uploadId = requestedUploadId
      const path = uploadsPath + '/' + encodeURIComponent(uploadId)
      return mediaClient.upload(path, file, {
        target: storageTarget,
        signal,
        parse(uploadResponse) {
          if (!uploadResponse || typeof uploadResponse !== 'object') throw new TypeError('Invalid upload receipt')
          const receipt = uploadResponse as Record<string, unknown>
          if (receipt.upload_id !== uploadId || receipt.size_bytes !== file.size || typeof receipt.expires_at_utc !== 'string')
            throw new TypeError('Invalid upload receipt')
          return { upload_id: uploadId, size_bytes: file.size, expires_at_utc: receipt.expires_at_utc }
        },
      })
    },

    releaseUploads(uploadIds: string[], signal?: AbortSignal): Promise<unknown> {
      return mediaClient.json(uploadsPath + '/release', { target: storageTarget, signal, method: 'POST', body: { upload_ids: uploadIds } })
    },

    pickImportSources(sourceKind: 'files' | 'folder', mediaType: ImportInput['media_type'], language: 'zh' | 'en',
      signal: AbortSignal, appendTarget?: ImportInput['append_to'], basePreviewId?: string, shouldStartNewSequence = false) {
      return mediaClient.json(importsPath + '/select', {
        target: storageTarget, signal, method: 'POST', timeoutMs: null,
        body: { kind: sourceKind, media_type: mediaType, language, append_to: appendTarget, preview_id: basePreviewId,
          new_sequence: shouldStartNewSequence },
        parse(pickerResponse) {
          if (!pickerResponse || typeof pickerResponse !== 'object') throw new TypeError('Invalid selection')
          const { status: pickerStatus, label, plan } = pickerResponse as Record<string, unknown>
          if (pickerStatus === 'cancelled' || pickerStatus === 'busy' || pickerStatus === 'unavailable') return { status: pickerStatus } as const
          if (pickerStatus !== 'selected' || typeof label !== 'string') throw new TypeError('Invalid picker result')
          const selection = parseImportPlan(plan)
          if (selection.media_type !== mediaType) throw new TypeError('Unexpected media type')
          return { status: pickerStatus, label, plan: selection } as const
        },
      })
    },

    preview(importInput: ImportInput, signal?: AbortSignal): Promise<ImportPlanResponse> {
      return mediaClient.json(importsPath + '/preview', { target: storageTarget, signal, method: 'POST', body: importInput, parse: parseImportPlan })
    },

    readPlan(previewId: string, after?: string, signal?: AbortSignal): Promise<ImportPlanResponse> {
      const query = after ? '?after=' + encodeURIComponent(after) : ''
      return mediaClient.json(importsPath + '/preview/' + encodeURIComponent(previewId) + query, { target: storageTarget, signal, parse: parseImportPlan })
    },

    cancelPreview(previewId: string, signal?: AbortSignal): Promise<unknown> {
      return mediaClient.json(importsPath + '/preview/' + encodeURIComponent(previewId), { target: storageTarget, signal, method: 'DELETE' })
    },

    commit(previewId: string, idempotencyKey: string, signal?: AbortSignal, selection?: ImportInput, targets?: ImportPlanResponse['targets']): Promise<AcceptedOperationResponse> {
      return mediaClient.json(importsPath, {
        target: storageTarget,
        signal,
        method: 'POST',
        body: { preview_id: previewId, idempotency_key: idempotencyKey, ...(selection && { selection }), ...(targets?.length && { targets }) },
        parse: parseAcceptedOperation,
      })
    },

    importReceipt(operationId: number, after?: string, signal?: AbortSignal): Promise<ImportOperationReceipt> {
      const query = after ? '?after=' + encodeURIComponent(after) : ''
      return mediaClient.json(`${importsPath}/${operationId}${query}`, { target: storageTarget, signal, parse: parseImportOperationReceipt })
    },

    continueImport(operationId: number, pauseVersion: number, idempotencyKey: string, previewId: string | undefined, signal: AbortSignal) {
      return mediaClient.json(importsPath + '/' + operationId + '/resume', {
        target: storageTarget, signal, method: 'POST',
        body: { expected_version: pauseVersion, idempotency_key: idempotencyKey, preview_id: previewId },
        parse: parseAcceptedOperation,
      })
    },
    retryImport(operationId: number, unitIndices: number[], idempotencyKey: string, previewId?: string, signal?: AbortSignal): Promise<AcceptedOperationResponse> {
      return mediaClient.json(`${importsPath}/${operationId}/retry`, {
        target: storageTarget,
        signal,
        method: 'POST',
        body: { unit_indices: unitIndices, idempotency_key: idempotencyKey, ...(previewId ? { preview_id: previewId } : {}) },
        parse: parseAcceptedOperation,
      })
    },

    cancelImport(operationId: number, signal?: AbortSignal): Promise<CancelReceipt> {
      return mediaClient.json(`${importsPath}/${operationId}/cancel`, {
        target: storageTarget,
        signal,
        method: 'POST',
        body: {},
        parse: parseCancelReceipt,
      })
    },

    cancelStorageOperation(operationId: number, signal?: AbortSignal) {
      return mediaClient.json(operationsPath + '/' + operationId + '/cancel', {
        target: storageTarget, signal, method: 'POST', body: {}, parse: parseCancelReceipt,
      })
    },

    reconcileStorageOperation(operationId: number, signal?: AbortSignal): Promise<OperationDetailResponse> {
      return mediaClient.json(operationsPath + '/' + operationId + '/reconcile', {
        target: storageTarget, signal, method: 'POST', body: {}, parse: parseOperationDetail,
      })
    },

    listOperations(query: OperationListQuery = {}, signal?: AbortSignal): Promise<OperationPageResponse> {
      const params = new URLSearchParams()
      if (query.operationKind) params.set('kind', query.operationKind)
      if (query.operationView) params.set('view', query.operationView)
      if (query.after) params.set('after', query.after)
      if (query.limit !== undefined) params.set('limit', String(query.limit))
      return mediaClient.json(operationsPath + (params.size ? '?' + params : ''), { target: storageTarget, signal, parse: parseOperationPage })
    },

    getOperation(operationId: number, signal?: AbortSignal): Promise<OperationDetailResponse> {
      return mediaClient.json(`${operationsPath}/${operationId}`, { target: storageTarget, signal, parse: parseOperationDetail })
    },

    lookup(operationKind: string, idempotencyKey: string, originalOperationId?: number, signal?: AbortSignal): Promise<OperationDetailResponse> {
      return mediaClient.json(operationsPath + '/lookup', {
        target: storageTarget,
        signal,
        method: 'POST',
        body: { kind: operationKind, idempotency_key: idempotencyKey, original_operation_id: originalOperationId },
        parse: parseOperationDetail,
      })
    },

    getAssetDeletionImpact(assetId: number, signal?: AbortSignal): Promise<AssetDeletionImpactResponse> {
      return mediaClient.json(`/assets/${assetId}/deletion-impact`, { target: storageTarget, signal, parse: parseAssetDeletionImpact })
    },

    deleteAsset(assetId: number, expectedVersion: number, confirmation: string, idempotencyKey: string, signal?: AbortSignal): Promise<DeleteReceipt> {
      return mediaClient.json(`/assets/${assetId}`, {
        target: storageTarget, signal, method: 'DELETE',
        body: { expected_version: expectedVersion, confirmation, idempotency_key: idempotencyKey },
        parse: parseDeleteReceipt,
      })
    },

    getFrameDeletionImpact(assetId: number, fileId: number, signal?: AbortSignal): Promise<FrameDeletionImpactResponse> {
      return mediaClient.json(`/assets/${assetId}/files/${fileId}/deletion-impact`, { target: storageTarget, signal, parse: parseFrameDeletionImpact })
    },

    deleteFrame(assetId: number, fileId: number, expectedVersion: number, confirmation: string, idempotencyKey: string, signal?: AbortSignal): Promise<FrameDeleteReceipt> {
      return mediaClient.json(`/assets/${assetId}/files/${fileId}`, {
        target: storageTarget, signal, method: 'DELETE',
        body: { expected_version: expectedVersion, confirmation, idempotency_key: idempotencyKey },
        parse: parseFrameDeleteReceipt,
      })
    },

    previewRepair(assetId: number, fileId: number, expectedVersion: number, sourcePath: string, idempotencyKey: string, signal?: AbortSignal) {
      return mediaClient.json(`/assets/${assetId}/files/${fileId}/repairs`, {
        target: storageTarget, signal, method: 'POST',
        body: { expected_version: expectedVersion, source: { kind: 'host_paths', paths: [sourcePath] }, idempotency_key: idempotencyKey },
        parse: parseRepairPreview,
      })
    },

    repairFile(assetId: number, fileId: number, expectedVersion: number, sourcePath: string, idempotencyKey: string, confirmation: string, signal?: AbortSignal): Promise<AcceptedOperationResponse> {
      return mediaClient.json(`/assets/${assetId}/files/${fileId}/repairs`, {
        target: storageTarget, signal, method: 'POST',
        body: { expected_version: expectedVersion, source: { kind: 'host_paths', paths: [sourcePath] }, idempotency_key: idempotencyKey, confirmation },
        parse: parseAcceptedOperation,
      })
    },
  }
}
