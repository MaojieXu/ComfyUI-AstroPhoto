export type StorageLocationPurpose = 'assets' | 'cache'
export type StorageAllocationMode = 'priority' | 'balanced' | 'pinned'
export type StorageDirectoryPurpose = 'location' | 'reconnect' | 'backup' | 'restore'

export interface StorageLocationResponse {
  id: number
  name: string
  path: string
  version: number
  status: 'online' | 'offline' | 'mismatch' | 'readonly'
  volume_id: number
  volume_version: number
  reserved_bytes: number
  free_bytes: number | null
  total_bytes: number | null
  cache_limit_bytes: number
}

export interface StoragePolicyResponse {
  purpose: StorageLocationPurpose
  mode: StorageAllocationMode
  version: number
  location_ids: number[]
  preferred_location_id: number | null
  group_batch: boolean
  suggest_split: boolean
}

export interface StorageCatalogResponse {
  policies: StoragePolicyResponse[]
  locations: StorageLocationResponse[]
  minimum_free_bytes: number
  system_cache_limit_bytes: number
}

export type StorageActionKind = 'migration' | 'archive' | 'retire' | 'detach'

export interface StorageImpactResponse {
  asset_count: number
  file_count: number
  total_bytes: number
  locations: Record<string, number>
  operations: number[]
  blockers: string[]
  skipped: Record<string, number[]>
  confirmation: string | null
}

export interface StorageActionRequest {
  action: StorageActionKind
  storage_location_id?: number
  destination_location_id?: number
  asset_ids?: number[]
}

export interface CacheUsageResponse {
  nodes: {
    storage_location_id: number
    canvas: string
    node_id: string
    name: string
    type: string
    used_bytes: number
    temporary_bytes: number
    reason: 'busy' | 'offline' | 'unknown' | null
  }[]
  releasable_bytes: number
  released_bytes: number
  generations: number[]
  confirmation: string | null
}

export type StorageDirectoryResponse =
  | { selectionStatus: 'selected'; path: string; token: string; volumeId: number | null; freeBytes?: number }
  | { selectionStatus: 'unavailable' | 'busy' | 'cancelled' }
