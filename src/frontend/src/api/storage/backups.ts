import type { ApiClient } from '@/api/client'
import { isRecord, knownRejection } from '@/api/errors'
import { parseAcceptedOperation, parseOperationDetail } from '@/api/media/mediaSchema'
import { createMediaService } from '@/api/media/mediaService'
import type { RequestTarget } from '@/api/types'
import { isStorageByteCount, isStorageIdentifier, parseStorageDirectory } from './storageSchema'

export type BackupMode = 'database' | 'full' | 'incremental'
export interface BackupHistoryResponse {
  file_bytes?: number | null
  volume_id?: number | null
  path: string | null
  online: boolean
  version: number
  keep: number
  automatic_cleanup: boolean
  versions: { id: number; mode: BackupMode; created_at_utc: string; copied_bytes: number }[]
}
export interface BackupReviewInput {
  action: 'backup' | 'restore' | 'backup_delete'
  mode?: BackupMode
  version_id?: number
  directory?: { path: string; token: string }
  source?: { path: string; token: string }
}
export interface BackupImpactResponse {
  recheck?: boolean
  mode: BackupMode
  asset_count: number
  file_count: number
  shared_count: number
  total_bytes: number
  missing: string[]
  blockers: string[]
  confirmation: string | null
}

function isBackupMode(backupMode: unknown): backupMode is BackupMode {
  return backupMode === 'database' || backupMode === 'full' || backupMode === 'incremental'
}

export function parseBackupHistory(backupHistory: unknown): BackupHistoryResponse {
  if (!isRecord(backupHistory) || !(backupHistory.path === null || typeof backupHistory.path === 'string')
    || (backupHistory.file_bytes != null && !isStorageByteCount(backupHistory.file_bytes))
    || (backupHistory.volume_id != null && !isStorageIdentifier(backupHistory.volume_id))
    || typeof backupHistory.online !== 'boolean' || !isStorageByteCount(backupHistory.version)
    || !isStorageIdentifier(backupHistory.keep) || typeof backupHistory.automatic_cleanup !== 'boolean'
    || !Array.isArray(backupHistory.versions) || !backupHistory.versions.every(backupEntry => isRecord(backupEntry)
      && isStorageIdentifier(backupEntry.id) && isBackupMode(backupEntry.mode)
      && typeof backupEntry.created_at_utc === 'string' && isStorageByteCount(backupEntry.copied_bytes)))
    throw new TypeError('Invalid backup history')
  return backupHistory as unknown as BackupHistoryResponse
}

export function parseBackupImpact(backupImpact: unknown): BackupImpactResponse {
  if (!isRecord(backupImpact) || !isBackupMode(backupImpact.mode) || !isStorageByteCount(backupImpact.asset_count)
    || !isStorageByteCount(backupImpact.file_count) || !isStorageByteCount(backupImpact.total_bytes)
    || !isStorageByteCount(backupImpact.shared_count)
    || (backupImpact.recheck !== undefined && typeof backupImpact.recheck !== 'boolean')
    || !Array.isArray(backupImpact.blockers) || !backupImpact.blockers.every(blockerCode => typeof blockerCode === 'string')
    || !Array.isArray(backupImpact.missing) || !backupImpact.missing.every(fileName => typeof fileName === 'string')
    || !(backupImpact.confirmation === null || typeof backupImpact.confirmation === 'string'))
    throw new TypeError('Invalid backup impact')
  return backupImpact as unknown as BackupImpactResponse
}

function parseBackupRemoval(removalReceipt: unknown) {
  if (!isRecord(removalReceipt) || !isStorageByteCount(removalReceipt.shared_count) || typeof removalReceipt.cleanup_pending !== 'boolean')
    throw new TypeError('Invalid backup removal')
  return { sharedCount: removalReceipt.shared_count, cleanupPending: removalReceipt.cleanup_pending }
}

export function createBackupService(backupClient: ApiClient, backupTarget: RequestTarget, backupSignal: AbortSignal) {
  const requestOptions = { target: backupTarget, signal: backupSignal, cache: 'no-store' as const }
  const backupPath = '/storage/backups'
  const recoveryPath = '/storage/recovery'
  const isRecoveryOnly = backupTarget.scope === 'runtime'
  return {
    readBackupHistory: () => backupClient.json(backupPath, { ...requestOptions, parse: parseBackupHistory }),
    saveBackupSettings: (backupFields: { directory?: BackupReviewInput['directory']; expected_version: number; keep: number; automatic_cleanup: boolean }) => backupClient.json(backupPath + '/settings', {
      ...requestOptions, method: 'PATCH', body: backupFields, parse: parseBackupHistory,
    }),
    selectBackupDirectory: (purpose: 'backup' | 'restore', language: string) => backupClient.json(
      (isRecoveryOnly ? recoveryPath : '/storage/locations') + '/select',
      { ...requestOptions, method: 'POST', timeoutMs: null, body: { purpose, language }, parse: parseStorageDirectory }),
    openRecoveryHistory: (directory: { path: string; token: string }) => backupClient.json(recoveryPath + '/history', {
      ...requestOptions, method: 'POST', body: directory, parse: parseBackupHistory,
    }),
    inspectBackup: (backupSelection: BackupReviewInput) => backupClient.json(isRecoveryOnly ? recoveryPath + '/impact' : '/storage/operations/impact', {
      ...requestOptions, method: 'POST', body: backupSelection, parse: parseBackupImpact,
    }),
    deleteBackupVersion: (backupSelection: BackupReviewInput, confirmation: string) => backupClient.json(backupPath + '/' + backupSelection.version_id, {
      ...requestOptions, method: 'DELETE', body: { ...backupSelection, confirmation }, parse: parseBackupRemoval,
    }),
    cancelRecovery: (operationId: number) => backupClient.json(recoveryPath + '/' + operationId + '/cancel', {
      ...requestOptions, method: 'POST', body: {}, parse: parseOperationDetail,
    }),
    readBackupTask: (operationId: number) => backupClient.json((isRecoveryOnly ? recoveryPath : '/storage/operations') + '/' + operationId, {
      ...requestOptions, parse: parseOperationDetail,
    }),
    async submitBackupTask(backupSelection: BackupReviewInput, confirmation: string, operationKey: string) {
      const requestPath = isRecoveryOnly ? recoveryPath + '/restore' : backupSelection.action === 'backup'
        ? backupPath : backupPath + '/' + backupSelection.version_id + '/restore'
      try {
        return await backupClient.json(requestPath, {
          ...requestOptions, method: 'POST', parse: parseAcceptedOperation,
          body: { ...backupSelection, confirmation, idempotency_key: operationKey },
        })
      } catch (submissionError) {
        if (knownRejection(submissionError) || backupSignal.aborted) throw submissionError
        if (backupTarget.scope === 'storage') return await createMediaService(backupClient, backupTarget)
          .lookup(backupSelection.action, operationKey, undefined, backupSignal)
        return await backupClient.json(recoveryPath + '/lookup', {
          ...requestOptions, method: 'POST', body: { idempotency_key: operationKey }, parse: parseOperationDetail,
        })
      }
    },
  }
}
