import type { AssetDetailPageResponse, AssetFileResponse, AssetPageResponse } from '../schemas/assetResponses'
import type { RequestTarget } from '@/api/types'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'

export type StorageTarget = Extract<RequestTarget, { scope: 'storage' }>
export type Owner = ReturnType<typeof useRuntimeStatus>
export type Sync = ReturnType<typeof useRuntimeSync>
import type { AssetReference, MediaType, FrameType, Role } from '@/api/media/mediaTypes'
export type { MediaType, FrameType, Role } from '@/api/media/mediaTypes'
export type CalibrationState = 'calibrated' | 'uncalibrated' | 'undeclared'
export type AssetSort = 'name' | 'captured' | 'created' | 'updated' | 'exposure_s' | 'gain' | 'temperature_c'

export type AssetImportContext = Record<string, never>

export interface AssetSummary {
  id: number
  name: string
  media_type: MediaType
  role: Role
  is_calibrated: boolean | null
  frame_type: FrameType | null
  origin: 'imported' | 'workflow' | 'library_copy'
  row_version: number
  file_count: number
  source_node_type?: 'AstroPhotoFileSource'
  excluded_count: number
  created_at_utc: string
  updated_at_utc: string
  target: string | null
  captured_at: string | null
  filter_id: number | null
  gain: number | null
  temperature_c: number | null
  bin: number | null
  primary_optics_name: string | null
  camera_name: string | null
  filter_name: string | null
  exposure_s: number | null
  total_exposure_s: number | null
  unexcluded_exposure_s: number | null
  match: { file_id: number; position: number; name: string; stored_filename: string } | null
}

export type AssetPage = AssetPageResponse<AssetSummary>

export interface CaptureFields {
  target?: string | null
  captured_at?: string | null
  exposure_s?: number | null
  gain?: number | null
  offset?: number | null
  iso?: number | null
  temperature_c?: number | null
  bin?: number | null
  focal_length_mm?: number | null
  f_number?: number | null
}

export interface AssetDetail extends AssetSummary {
  storage_location_id?: number
  storage_location_name?: string
  archived_frame_count?: number
  notes: string | null
  camera_id: number | null
  primary_optics_id: number | null
  equipment_setup_id: number | null
  capture_fields: CaptureFields
  equipment_snapshot: {
    setup: { id: number; name: string; row_version: number } | null
    members: { id: number; equipment_type: string; name: string; product_name: string; row_version: number; position: number }[]
  } | null
  read_state: 'unchecked' | 'readable' | 'partial' | 'missing' | 'unavailable' | 'changed'
  size_bytes: number
}

export type AssetFile = AssetFileResponse

export interface FilePage extends AssetDetailPageResponse<AssetFile> {
  row_version: number
  excluded_count: number
}

export interface AssetFilters {
  exposure_s?: number
  gain?: number
  temperature_c?: number
  bin?: number
  asset_ids?: number[]
  media_type?: MediaType[]
  frame_type?: FrameType[]
  role?: Role[]
  origin?: 'imported' | 'workflow' | 'library_copy'
  calibration_state?: CalibrationState[]
  q?: string
  camera_id?: number
  primary_optics_id?: number
  equipment_setup_id?: number
  filter_id?: number[]
  captured_from?: string
  captured_before?: string
  sort?: AssetSort
  direction?: 'asc' | 'desc'
  after?: string
  limit?: number
}

export type AssetRelation = AssetReference['relation']
export interface ReferencePage extends AssetDetailPageResponse<AssetReference> {
  row_version: number
  counts: Partial<Record<AssetRelation, number>>
}

export type SourcePage = AssetDetailPageResponse<{ position: number; source_asset_id: number; name: string; media_type: MediaType; row_version: number; source_deleted: boolean; source_file_id?: number; frame_index?: number; time_offset_s?: number; workflow_ref?: string; external_reference?: string }>
