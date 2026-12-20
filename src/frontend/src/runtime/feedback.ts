import { ApiError } from '@/api/errors'
import type en from '@/i18n/locales/en.json'
import type { Receipt } from './composables/useDraftGuard'
import type { ReadState } from './composables/useRuntimeSync'
import { InvalidTargetError, type QueryState } from './composables/useRuntimeStatus'

export interface Feedback {
  message: keyof typeof en
  severity?: 'error' | 'warning'
  action?: 'checkStatus' | 'retry' | 'clearFilters' | 'verifySave' | 'reviewLatest'
  requestId?: string
}

export function reference(error: unknown) {
  const id = error instanceof ApiError ? error.requestId : undefined
  return id && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(id) ? id : undefined
}

// Never turn a missing write receipt into permission to repeat the operation.
export function storageFailure(error: unknown, outcome: 'read' | 'rejected' | 'unknown') {
  const code = error instanceof ApiError ? error.code : error
  const uncertain = outcome === 'unknown'
  switch (code) {
    case 'DATABASE_BUSY': return uncertain ? undefined : 'databaseBusy'
    case 'DATABASE_READ_ONLY': return uncertain ? 'readOnlyUnknown' : 'databaseReadOnly'
    case 'DATABASE_UNAVAILABLE': return uncertain ? 'databaseUnknown' : 'databaseUnavailable'
    case 'INSUFFICIENT_DISK_SPACE': return uncertain ? 'diskFullUnknown' : 'diskFull'
  }
}

export function mediaReason(code: string, exists: (key: string) => boolean) {
  const key = 'mediaReason_' + code
  return exists(key) ? key : 'mediaReviewNeeded'
}

export function deletionBlocker(reason: string) {
  switch (reason) {
    case 'asset_operation_in_progress': return 'assetBusy'
    case 'storage_unavailable': return 'storeUnavailable'
    case 'managed_file_changed':
    case 'unregistered_file': return 'assetChangedOnDisk'
    default: return 'deletionUnavailable'
  }
}

export function operationMessage(value: unknown, fallback: keyof typeof en = 'assetRequestFailed'): keyof typeof en {
  const code = value instanceof ApiError ? value.code : value
  switch (code) {
    case 'RESOURCE_NOT_FOUND': return 'recordGone'
    case 'REVISION_CONFLICT': return 'resourceChanged'
    case 'ASSET_FILE_UNAVAILABLE': return 'fileUnavailable'
    case 'INVALID_REQUEST': return 'badRequest'
    case 'WRITE_UNCONFIRMED': return 'operationResultUnknown'
  }
  if (!(value instanceof ApiError)) return storageFailure(value, 'read') ?? fallback
  const key = errorFeedback(value, 'read')?.message
  return !key || key === 'readFailed' ? fallback : key
}

function errorFeedback(error: unknown, operation: 'status' | 'read' | 'write'): Feedback | undefined {
  if (error instanceof InvalidTargetError || (error instanceof DOMException && error.name === 'AbortError'))
    return
  const severity = 'error'
  const requestId = reference(error)
  const base = { severity, requestId } as const
  const action = operation === 'status' ? 'checkStatus' : 'retry'
  if (error instanceof ApiError) {
    if (error.status === 403) return { ...base, message: 'accessDenied' }
    if (error.code === 'TARGET_INSTANCE_MISMATCH')
      return { ...base, message: 'identityChanged', action: 'checkStatus' }
    if (error.code === 'STORAGE_NOT_OPEN')
      return { ...base, message: 'storeClosed', action: 'checkStatus' }
    if (error.code === 'REVISION_CONFLICT')
      return { ...base, message: 'draftConflict', action: 'reviewLatest' }
    if (error.code === 'INVALID_REQUEST') return { ...base, message: 'badRequest' }
    const storage = storageFailure(error, operation === 'write' ? 'rejected' : 'read')
    if (storage) return { ...base, message: storage, action: operation === 'write' ? undefined : action }
    if (operation !== 'write') {
      if (error.kind === 'network') return { ...base, message: 'serviceUnreachable', action }
      if (error.kind === 'timeout') return { ...base, message: 'readTimeout', action }
      if (error.kind === 'decode' || error.kind === 'schema')
        return { ...base, message: 'invalidResponse', action }
    }
  }
  return operation === 'write' ? { ...base, message: 'draftRejected' } : { ...base, message: 'readFailed', action }
}

export function runtimeFeedback(state: QueryState, area: 'storage' | 'mcp', capability?: string, offline = false): Feedback | undefined {
  if (offline) return { message: 'offline', severity: 'warning' }
  if (state.phase === 'failed') return errorFeedback(state.error, 'status')
  if (state.phase === 'stale') return { message: 'identityChanged', severity: 'warning', action: 'checkStatus' }
  const snapshot = state.snapshot
  if (!snapshot) return { message: 'connecting' }
  if (snapshot.status === 'stopping') return { message: 'serviceStopping' }
  if (area === 'mcp') {
    if (snapshot.mcp.status === 'failed') return { message: 'mcpUnavailable', severity: 'warning' }
    if (snapshot.mcp.status !== 'running') return { message: snapshot.mcp.status }
    return
  }
  const { storage } = snapshot
  switch (storage.status) {
    case 'opening': return { message: 'storeOpening' }
    case 'closing': return { message: 'storeClosing' }
    case 'closed': return { message: 'storeClosed', severity: 'warning', action: 'checkStatus' }
    case 'unavailable': return {
      message: storage.reason_code === 'storage_in_use' ? 'storeBusy' : 'storeUnavailable',
      severity: 'warning', action: 'checkStatus',
    }
  }
  if (snapshot.status === 'starting') return { message: 'serviceStarting' }
  if (capability) {
    const entry = snapshot.capabilities[capability]
    if (!entry) return { message: 'missingCapability' }
    if (!entry.available) return { message: 'disabledCapability' }
  }
}

export function readFeedback(query: ReadState<unknown>, filtered = false): Feedback | undefined {
  switch (query.phase) {
    case 'unavailable': return { message: 'disabledCapability' }
    case 'loading': return query.data === undefined ? { message: 'loading' } : undefined
    case 'stale': return { message: 'staleData', action: 'retry' }
    case 'failed': {
      const feedback = errorFeedback(query.error, 'read')
      return feedback?.action === 'retry' && query.data !== undefined
        ? { ...feedback, message: 'refreshStale' } : feedback
    }
    case 'ready':
      if (Array.isArray(query.data) && !query.data.length)
        return filtered ? { message: 'empty', action: 'clearFilters' } : { message: 'noRecords' }
  }
}

export type DraftIssue = 'differentLibrary' | 'deleted' | 'conflict' | 'reconnected'

export function draftFeedback(receipt: Receipt<unknown>, issue?: DraftIssue, matches = false): Feedback | undefined {
  if (issue === 'differentLibrary') return { message: 'targetChanged', severity: 'warning' }
  if (issue === 'deleted') return { message: 'draftDeleted', severity: 'warning' }
  if (receipt.kind === 'unknown') return {
    message: matches ? 'draftMatch' : storageFailure(receipt.error, 'unknown') ?? 'draftUnknown',
    severity: 'warning', action: 'verifySave', requestId: reference(receipt.error),
  }
  if (receipt.kind === 'pending') return { message: 'saving' }
  if (issue) return {
    message: issue === 'conflict' ? 'draftConflict' : 'draftRestart',
    severity: 'warning', action: 'reviewLatest',
  }
  if (receipt.kind === 'rejected') return errorFeedback(receipt.error, 'write')
}
