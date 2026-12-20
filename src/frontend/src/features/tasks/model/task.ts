import type { ExportReceipt, ImportOperationReceipt, ImportReceipt, OperationDetail } from '@/api/media/mediaTypes'
import type { RequestTarget } from '@/api/types'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'

export interface TaskBarProps {
  owner: ReturnType<typeof useRuntimeStatus>
  sync: ReturnType<typeof useRuntimeSync>
  refreshKey: number
}

export type StorageTarget = Extract<RequestTarget, { scope: 'storage' }>
export type TaskReceipt = ImportOperationReceipt | ExportReceipt | OperationDetail['result']

export function isImportReceipt(value: unknown): value is ImportReceipt {
  return !!value && typeof value === 'object' && 'created' in value && Array.isArray(value.created)
    && 'failed' in value && Array.isArray(value.failed) && 'remaining' in value && Array.isArray(value.remaining)
}
