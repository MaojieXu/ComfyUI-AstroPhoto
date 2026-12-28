import type { CacheUsageResponse, StorageLocationResponse } from '@/api/storage/storageTypes'

export function formatStorageVolumeName(directoryPath: string) {
  return directoryPath.match(/^[a-z]:/i)?.[0].toUpperCase() ?? directoryPath.split(/[\\/]/).filter(Boolean)[0] ?? '/'
}

/** A volume can remain accessible through another folder when one binding is offline. */
export function groupStorageLocationsByVolume(storageLocations: StorageLocationResponse[]) {
  const locationsByVolume = new Map<number, StorageLocationResponse[]>()
  for (const storageLocation of storageLocations) {
    const volumeLocations = locationsByVolume.get(storageLocation.volume_id)
    if (volumeLocations) volumeLocations.push(storageLocation)
    else locationsByVolume.set(storageLocation.volume_id, [storageLocation])
  }
  return Array.from(locationsByVolume.values(), locations => ({
    locations, capacityLocation: locations.find(location => location.status === 'online') ?? locations[0],
  }))
}

export function calculateCacheUsageBytes(cacheNodes: CacheUsageResponse['nodes']) {
  return cacheNodes.reduce((totalBytes, cacheNode) => totalBytes + cacheNode.used_bytes + cacheNode.temporary_bytes, 0)
}
