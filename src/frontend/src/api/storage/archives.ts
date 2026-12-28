import { isRecord } from '@/api/errors'
import { isStorageByteCount, isStorageIdentifier } from './storageSchema'

export interface ArchiveStatusResponse {
  version: number
  automatic: boolean
  idle_days: number
  idle_only: boolean
  available: boolean
  codec: string
  shuffle: string
  level: number
  archive_codec: string
  archive_level: number
  frames: number
  location_bytes: Record<string, number>
  unknown_frames: number
  pixel_bytes: number
  fast_bytes: number
  archive_bytes: number
  cleanup_pending: boolean
}

export function parseArchiveStatus(archiveStatus: unknown): ArchiveStatusResponse {
  if (!isRecord(archiveStatus) || !isStorageByteCount(archiveStatus.version)
    || !isRecord(archiveStatus.location_bytes) || !Object.entries(archiveStatus.location_bytes).every(
      ([locationId, storedBytes]) => isStorageIdentifier(Number(locationId)) && isStorageByteCount(storedBytes))
    || typeof archiveStatus.automatic !== 'boolean' || typeof archiveStatus.idle_only !== 'boolean'
    || !isStorageIdentifier(archiveStatus.idle_days) || typeof archiveStatus.available !== 'boolean'
    || typeof archiveStatus.codec !== 'string' || typeof archiveStatus.shuffle !== 'string'
    || !isStorageByteCount(archiveStatus.level) || typeof archiveStatus.archive_codec !== 'string'
    || !isStorageIdentifier(archiveStatus.archive_level) || typeof archiveStatus.cleanup_pending !== 'boolean'
    || !isStorageByteCount(archiveStatus.frames) || !isStorageByteCount(archiveStatus.unknown_frames)
    || !isStorageByteCount(archiveStatus.pixel_bytes) || !isStorageByteCount(archiveStatus.fast_bytes)
    || !isStorageByteCount(archiveStatus.archive_bytes)) throw new TypeError('Invalid archive status')
  return archiveStatus as unknown as ArchiveStatusResponse
}
