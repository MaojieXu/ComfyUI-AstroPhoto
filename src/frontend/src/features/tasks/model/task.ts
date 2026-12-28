import type { ImportOperationReceipt, ImportReceipt, OperationDetailResponse, OperationSummaryResponse } from '@/api/media/mediaTypes'
import type { RequestTarget } from '@/api/types'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'

export interface TaskBarProps {
  owner: ReturnType<typeof useRuntimeStatus>
  sync: ReturnType<typeof useRuntimeSync>
  refreshKey: number
}

export type StorageTarget = Extract<RequestTarget, { scope: 'storage' }>
export type TaskReceipt = ImportOperationReceipt | OperationDetailResponse['result']

/** Preparation precedes publication. Final receipts count processed items. */
export function getTaskProgressCount(operation: OperationSummaryResponse) {
  if (operation.kind === 'import' && ['queued', 'running', 'paused'].includes(operation.status))
    return operation.prepared ?? operation.processed
  return operation.processed
}

export function isImportReceipt(receipt: unknown): receipt is ImportReceipt {
  return !!receipt && typeof receipt === 'object' && 'created' in receipt && Array.isArray(receipt.created)
    && 'failed' in receipt && Array.isArray(receipt.failed) && 'remaining' in receipt && Array.isArray(receipt.remaining)
}
