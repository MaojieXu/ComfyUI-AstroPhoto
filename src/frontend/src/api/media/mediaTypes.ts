export type MediaType = 'sequence' | 'image' | 'video'
export type FrameType = 'light' | 'dark' | 'dark_flat' | 'flat' | 'bias' | 'unknown'
export type Role = 'capture' | 'master' | 'intermediate' | 'result' | 'unknown'

type ImportSourceMembers = {
  uploads: { upload_id: string; name: string }
  images: { asset_id: number; expected_version: number }
}

// The source kind determines the required identity of each member in the list.
type ImportMemberListInput = {
  [SourceKind in keyof ImportSourceMembers]: Record<'kind', SourceKind> & Record<'items', ImportSourceMembers[SourceKind][]>
}[keyof ImportSourceMembers]

export type ImportSourceInput =
  | ImportMemberListInput
  | (Record<'kind', 'host_paths'> & { paths: string[] })
  | (Record<'kind', 'host_directory'> & { directory: string })
  | { kind: 'sequence_frame'; asset_id: number; expected_version: number; file_id: number }
  | { kind: 'plan'; preview_id: string; indices: number[] }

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

export interface ImportInput {
  retry_for?: { operation_id: number; unit_index: number }
  media_type: MediaType
  source: ImportSourceInput
  name?: string
  names?: { source_index: number; name: string }[]
  sequence_names?: { unit_index: number; name: string }[]
  directory_name?: string
  order?: 'natural' | 'explicit'
  keep_duplicates?: boolean
  frame_type?: FrameType | null
  role?: Role
  notes?: string | null
  capture_fields?: CaptureFields
  camera_id?: number | null
  primary_optics_id?: number | null
  equipment_setup_id?: number | null
  filter_id?: number | null
  is_calibrated?: boolean | null
  historical?: boolean
  append_to?: { asset_id: number; expected_version: number }
}

export interface MediaCapabilityResponse {
  source_format: string
  media_type: MediaType
  probe: boolean
  import: 'supported' | 'conditional' | 'unsupported'
  internal_format?: string
  representations: string[]
  limitations: string[]
}

export type MediaCapabilitiesResponse = Record<'items', MediaCapabilityResponse[]>

export interface ImportPlanItemResponse {
  source_index: number
  unit_index: number
  name: string
  asset_name: string
  stored_filename?: string | null
  duplicate_of?: number | null
  source_format?: string | null
  action: 'checking' | 'copy' | 'to_zarr' | 'to_ser' | 'blocked'
  internal_format?: string | null
  estimated_output_bytes?: number | null
  warnings: string[]
  blockers: string[]
  [key: string]: unknown
}

export interface ImportLocationTarget {
  unit_index: number
  storage_location_id: number
  expected_version: number
}

export interface ImportPlanResponse {
  locations?: { id: number; version: number; name: string; online: boolean }[]
  targets?: ImportLocationTarget[]
  size_warning?: boolean
  preview_id: string
  state: 'checking' | 'ready' | 'blocked'
  media_type: MediaType
  selected_bytes?: number
  ignored_names?: string[]
  ignored_count: number
  input_file_count: number
  planned_asset_count: number
  estimated_peak_bytes?: number | null
  available_bytes?: number | null
  allowed: boolean
  blockers: string[]
  warnings: string[]
  expires_at_utc?: string | null
  append_to?: { asset_id: number; expected_version: number; before_count: number; added_count: number; after_count: number } | null
  initial_values?: {
    historical?: boolean
    frame_type?: FrameType | null
    role?: Role
    notes?: string | null
    capture_fields?: Partial<CaptureFields> | null
    camera_id?: number | null
    primary_optics_id?: number | null
    equipment_setup_id?: number | null
    filter_id?: number | null
    is_calibrated?: boolean | null
  } | null
  prefill_sources?: { asset_id: number; row_version: number; name?: string }[]
  items: ImportPlanItemResponse[]
  total: number
  next_cursor: string | null
  [key: string]: unknown
}

export interface RepairPreview {
  asset_id: number
  file_id: number
  expected_version: number
  filename: string
  width: number
  height: number
  channels: number
  bit_depth: number
  sample_type: string
  frame_count?: number | null
  confirmation: string
}

export interface AcceptedOperationResponse {
  operation_id: number
  kind: string
  status: string
}

export interface OperationSummaryResponse {
  asset_name?: string | null
  prepared?: number | null
  wait_reason?: string | null
  memory_deficit_bytes?: number | null
  can_resume?: boolean
  pause_version?: number | null
  requires_selection?: boolean
  location_name?: string | null
  media_type?: MediaType | null
  imported?: number | null
  unsuccessful?: number | null
  operation_id: number
  kind: 'import' | 'export' | 'delete' | 'delete_frame' | 'repair' | 'publish' | 'migration' | 'backup' | 'restore' | 'archive'
  status: 'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'paused' | 'blocked' | 'cancelled' | 'unconfirmed'
  phase: string
  processed: number
  total: number | null
  cancel_requested: boolean
  cancellable: boolean
  cleanup_pending: boolean
  created_at_utc: string
  updated_at_utc: string
  error: { code: string; stage?: string; reason_code?: string; request_id?: string } | null
}

export interface OperationDetailResponse extends OperationSummaryResponse {
  resource_id?: number | null
  retryable_units: number[]
  result?: Record<string, unknown> | null
}

export interface CancelReceipt {
  operation_id: number
  status: OperationSummaryResponse['status']
  cancel_requested: boolean
}

export interface OperationListQuery {
  operationKind?: OperationSummaryResponse['kind']
  operationView?: 'active' | 'attention' | 'all'
  after?: string
  limit?: number
}

export interface OperationPageResponse {
  items: OperationSummaryResponse[]
  total: number
  active_count: number
  next_cursor: string | null
}

export interface ImportUnitResult {
  filename?: string | null
  unit_index: number
  asset_id?: number
  media_type?: MediaType
  file_count?: number
  row_version?: number
  source_index?: number
  code?: string
  stage?: string
  reason_code?: string
  request_id?: string
  retryable?: boolean
}

export interface ImportReceipt extends OperationSummaryResponse {
  retryable_units: number[]
  planned_asset_count: number
  created_count: number
  failed_count: number
  remaining_count: number
  created: ImportUnitResult[]
  failed: ImportUnitResult[]
  remaining: number[]
  next_cursor: string | null
}

export interface AppendReceipt extends OperationSummaryResponse {
  retryable_units: number[]
  expected_version: number | null
  asset_id: number
  added_count: number | null
  file_count: number | null
  row_version: number | null
}

export type ImportOperationReceipt = ImportReceipt | AppendReceipt


export type AssetReference = { relation: 'derived_result'; id: number; name: string }

export interface AssetDeletionImpactResponse {
  asset_id: number
  row_version: number
  allowed: boolean
  managed_file_count: number
  estimated_bytes: number
  blockers: string[]
  affected_results: number[]
  references: AssetReference[]
  missing_file_ids: number[]
  confirmation?: string
}

export interface FrameDeletionImpactResponse {
  asset_id: number
  file_id: number
  row_version: number
  remaining_count: number
  requires_asset_delete: boolean
  missing: boolean
  allowed: boolean
  blockers: string[]
  confirmation?: string
}

export interface DeleteReceipt {
  operation_id: number
  id: number
  deleted: boolean
  managed_file_count: number
  cleanup_pending: boolean
  released_bytes?: number
}

export interface FrameDeleteReceipt {
  operation_id: number
  asset_id: number
  file_id: number
  row_version: number
  file_count: number
  excluded_count: number
  cleanup_pending: boolean
  released_bytes?: number
}
