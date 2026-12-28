import { isRecord } from '@/api/errors'
import type { CacheUsageResponse, StorageCatalogResponse, StorageDirectoryResponse, StorageImpactResponse, StorageLocationResponse, StoragePolicyResponse } from './storageTypes'

export function isStorageIdentifier(storageIdentifier: unknown): storageIdentifier is number {
  return typeof storageIdentifier === 'number' && Number.isSafeInteger(storageIdentifier) && storageIdentifier > 0
}

export function isStorageByteCount(storageBytes: unknown): storageBytes is number {
  return storageBytes === 0 || isStorageIdentifier(storageBytes)
}

function isStorageLocation(storageLocation: unknown): storageLocation is StorageLocationResponse {
  return isRecord(storageLocation) && isStorageIdentifier(storageLocation.id)
    && isStorageIdentifier(storageLocation.version) && isStorageIdentifier(storageLocation.volume_id)
    && isStorageIdentifier(storageLocation.volume_version) && typeof storageLocation.name === 'string'
    && typeof storageLocation.path === 'string' && isStorageByteCount(storageLocation.reserved_bytes)
    && isStorageByteCount(storageLocation.cache_limit_bytes)
    && (storageLocation.status === 'online'
      ? isStorageIdentifier(storageLocation.total_bytes) && isStorageByteCount(storageLocation.free_bytes)
      : typeof storageLocation.status === 'string' && ['offline', 'mismatch', 'readonly'].includes(storageLocation.status)
        && storageLocation.free_bytes === null && storageLocation.total_bytes === null)
}

function isStoragePolicy(storagePolicy: unknown): storagePolicy is StoragePolicyResponse {
  return isRecord(storagePolicy) && typeof storagePolicy.purpose === 'string' && ['assets', 'cache'].includes(storagePolicy.purpose)
    && typeof storagePolicy.mode === 'string' && ['priority', 'balanced', 'pinned'].includes(storagePolicy.mode)
    && isStorageIdentifier(storagePolicy.version) && typeof storagePolicy.group_batch === 'boolean'
    && typeof storagePolicy.suggest_split === 'boolean' && Array.isArray(storagePolicy.location_ids)
    && storagePolicy.location_ids.every(isStorageIdentifier)
    && new Set(storagePolicy.location_ids).size === storagePolicy.location_ids.length
    && (storagePolicy.mode === 'pinned' ? isStorageIdentifier(storagePolicy.preferred_location_id) && storagePolicy.location_ids.includes(storagePolicy.preferred_location_id)
      : storagePolicy.preferred_location_id === null)
}

/** Verify both purpose orders against the same library revision before assigning menu actions. */
export function parseStorageCatalog(storageCatalog: unknown): StorageCatalogResponse {
  if (!isRecord(storageCatalog) || !Array.isArray(storageCatalog.locations) || !storageCatalog.locations.every(isStorageLocation)
    || !Array.isArray(storageCatalog.policies) || !storageCatalog.policies.every(isStoragePolicy)
    || !isStorageByteCount(storageCatalog.minimum_free_bytes) || !isStorageByteCount(storageCatalog.system_cache_limit_bytes))
    throw new TypeError('Invalid storage catalog')
  const { locations, policies } = storageCatalog
  const storageLocationIds = new Set(locations.map(storageLocation => storageLocation.id))
  if (locations.length !== storageLocationIds.size || policies.length !== 2 || policies[0].purpose === policies[1].purpose
    || policies.some(storagePolicy => storagePolicy.location_ids.some(storageLocationId => !storageLocationIds.has(storageLocationId))))
    throw new TypeError('Unknown or duplicate storage assignments')
  return { locations, policies, minimum_free_bytes: storageCatalog.minimum_free_bytes, system_cache_limit_bytes: storageCatalog.system_cache_limit_bytes }
}

/** Parse the private workbench's usage or reviewed cleanup response. */
export function parseCacheUsage(cacheUsage: unknown): CacheUsageResponse {
  if (!isRecord(cacheUsage) || !Array.isArray(cacheUsage.nodes)
    || !cacheUsage.nodes.every(cacheEntry => isRecord(cacheEntry) && isStorageIdentifier(cacheEntry.storage_location_id)
      && typeof cacheEntry.canvas === 'string' && typeof cacheEntry.node_id === 'string'
      && typeof cacheEntry.name === 'string' && typeof cacheEntry.type === 'string'
      && isStorageByteCount(cacheEntry.used_bytes) && isStorageByteCount(cacheEntry.temporary_bytes)
      && (cacheEntry.reason === null || ['busy', 'offline', 'unknown'].some(retentionReason => retentionReason === cacheEntry.reason)))
    || !isStorageByteCount(cacheUsage.releasable_bytes) || !isStorageByteCount(cacheUsage.released_bytes)
    || !Array.isArray(cacheUsage.generations) || !cacheUsage.generations.every(isStorageIdentifier)
    || !(cacheUsage.confirmation === null || typeof cacheUsage.confirmation === 'string')) throw new TypeError('Invalid cache usage')
  return cacheUsage as unknown as CacheUsageResponse
}

export function parseStorageImpact(impactResponse: unknown): StorageImpactResponse {
  if (!isRecord(impactResponse) || !isStorageByteCount(impactResponse.total_bytes)
    || !isStorageByteCount(impactResponse.asset_count) || !isStorageByteCount(impactResponse.file_count)
    || !isRecord(impactResponse.locations) || !Object.values(impactResponse.locations).every(isStorageByteCount)
    || !Array.isArray(impactResponse.operations) || !impactResponse.operations.every(isStorageIdentifier)
    || !Array.isArray(impactResponse.blockers) || !impactResponse.blockers.every(blockerCode => typeof blockerCode === 'string')
    || !isRecord(impactResponse.skipped) || !Object.values(impactResponse.skipped).every(skippedIds => Array.isArray(skippedIds) && skippedIds.every(isStorageIdentifier))
    || !(impactResponse.confirmation === null || typeof impactResponse.confirmation === 'string'))
    throw new TypeError('Invalid storage impact')
  return impactResponse as unknown as StorageImpactResponse
}

export function parseStorageDirectory(directoryResponse: unknown): StorageDirectoryResponse {
  if (isRecord(directoryResponse)) {
    const { status: selectionStatus, path, token, volume_id: volumeId } = directoryResponse
    if (selectionStatus === 'busy' || selectionStatus === 'cancelled' || selectionStatus === 'unavailable') return { selectionStatus }
    if (selectionStatus === 'selected' && typeof path === 'string' && typeof token === 'string'
      && (volumeId === null || isStorageIdentifier(volumeId))
      && (directoryResponse.free_bytes == null || isStorageByteCount(directoryResponse.free_bytes)))
      return { selectionStatus, path, token, volumeId, freeBytes: directoryResponse.free_bytes ?? undefined }
  }
  throw new TypeError('Invalid directory grant')
}
