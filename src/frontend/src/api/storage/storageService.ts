import type { ApiClient } from '@/api/client'
import { parseArchiveStatus } from './archives'
import type { RequestTarget } from '@/api/types'
import { parseAcceptedOperation } from '@/api/media/mediaSchema'
import { knownRejection } from '@/api/errors'
import { createMediaService } from '@/api/media/mediaService'
import { parseCacheUsage, parseStorageCatalog, parseStorageDirectory, parseStorageImpact } from './storageSchema'
import type { StorageActionRequest, StorageDirectoryPurpose, StoragePolicyResponse } from './storageTypes'

/** Bind every selection and mutation to the same library as the page that requested it. */
export function createStorageService(storageClient: ApiClient, storageTarget: RequestTarget, storageSignal: AbortSignal) {
  const storageRequestOptions = { target: storageTarget, signal: storageSignal, cache: 'no-store' as const }
  const locationCatalogPath = '/storage/locations'
  const locationRequestOptions = { ...storageRequestOptions, parse: parseStorageCatalog }
  return {
    readStorageCatalog: () => storageClient.json(locationCatalogPath, locationRequestOptions),
    readArchiveStatus: () => storageClient.json('/storage/archives', { ...storageRequestOptions, parse: parseArchiveStatus }),
    saveArchivePolicy: (archivePolicy: { expected_version: number; automatic: boolean; idle_days: number; idle_only: boolean }) => storageClient.json('/storage/archives/settings', {
      ...storageRequestOptions, method: 'PATCH', body: archivePolicy, parse: parseArchiveStatus,
    }),
    inspectStorageAction: (selection: StorageActionRequest) => storageClient.json('/storage/operations/impact', {
      ...storageRequestOptions, method: 'POST', body: selection, parse: parseStorageImpact,
    }),
    removeStorageLocation: (locationId: number, locationVersion: number, isDetached: boolean, confirmation: string) =>
      storageClient.json(locationCatalogPath + '/' + locationId + (isDetached ? '/detach' : ''), {
        ...locationRequestOptions, method: isDetached ? 'POST' : 'DELETE', body: { expected_version: locationVersion, confirmation },
      }),
    async submitStorageAction(selection: StorageActionRequest, confirmation: string, idempotencyKey: string) {
      if (storageTarget.scope !== 'storage') throw new Error('Storage identity required')
      try {
        return await storageClient.json(selection.action === 'migration' ? '/storage/migrations' : '/storage/archives', {
          ...storageRequestOptions, method: 'POST', body: { ...selection, confirmation, idempotency_key: idempotencyKey }, parse: parseAcceptedOperation,
        })
      } catch (submissionError) {
        if (knownRejection(submissionError) || storageSignal.aborted) throw submissionError
        return await createMediaService(storageClient, storageTarget).lookup(selection.action, idempotencyKey, undefined, storageSignal)
      }
    },
    readCacheUsage: () => storageClient.json('/cache?usage=true', { ...storageRequestOptions, parse: parseCacheUsage }),
    inspectCacheCleanup: (locationId: number) => storageClient.json('/storage/operations/impact', {
      ...storageRequestOptions, method: 'POST', parse: parseCacheUsage,
      body: { action: 'cache_clear', storage_location_id: locationId },
    }),
    clearCacheGenerations: (locationId: number, generations: number[], confirmation: string) =>
      storageClient.json('/storage/cache/clear', {
        ...storageRequestOptions, method: 'POST', parse: parseCacheUsage,
        body: { storage_location_id: locationId, generations, confirmation },
      }),
    selectStorageDirectory: (purpose: StorageDirectoryPurpose, language: string) =>
      storageClient.json(locationCatalogPath + '/select', {
        ...storageRequestOptions, timeoutMs: null, method: 'POST', body: { purpose, language }, parse: parseStorageDirectory,
      }),
    createStorageLocation: (locationFields: object) =>
      storageClient.json(locationCatalogPath, { ...locationRequestOptions, method: 'POST', body: locationFields }),
    updateStorageLocation: (locationId: number, locationFields: object) =>
      storageClient.json(locationCatalogPath + '/' + locationId, { ...locationRequestOptions, method: 'PATCH', body: locationFields }),
    reconnectStorageLocation: (locationId: number, locationFields: object) =>
      storageClient.json(locationCatalogPath + '/' + locationId + '/reconnect', { ...locationRequestOptions, method: 'POST', body: locationFields }),
    saveStoragePolicy: ({ purpose, version, ...policyFields }: StoragePolicyResponse) =>
      storageClient.json('/storage/policies/' + purpose, {
        ...locationRequestOptions, method: 'PATCH', body: { ...policyFields, expected_version: version },
      }),
  }
}
