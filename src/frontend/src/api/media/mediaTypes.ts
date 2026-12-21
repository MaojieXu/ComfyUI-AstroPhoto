export type MediaType = 'sequence' | 'image' | 'video'
export type FrameType = 'light' | 'dark' | 'dark_flat' | 'flat' | 'bias' | 'unknown'
export type Role = 'capture' | 'master' | 'intermediate' | 'result' | 'unknown'

export type ImportSource =
  | { kind: 'uploads'; items: { upload_id: string; name: string }[] }
  | { kind: 'host_paths'; paths: string[] }
  | { kind: 'host_directory'; directory: string }
  | { kind: 'images'; items: { asset_id: number; expected_version: number }[] }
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

export interface ProjectDestination {
  project_id: number
  folder_id: number
  path: string
}

export interface ImportInput {
  project_target?: Pick<ProjectDestination, 'project_id' | 'folder_id'>
  retry_for?: { operation_id: number; unit_index: number }
  media_type: MediaType
  source: ImportSource
  name?: string
  names?: { source_index: number; name: string }[]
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

export interface MediaCapability {
  source_format: string
  media_type: MediaType
  probe: boolean
  import: 'supported' | 'conditional' | 'unsupported'
  internal_format?: string
  representations: string[]
  limitations: string[]
}

export interface MediaCapabilities {
  items: MediaCapability[]
}

export interface PlanItem {
  source_index: number
  unit_index: number
  name: string
  asset_name: string
  stored_filename?: string | null
  duplicate_of?: number | null
  source_format?: string | null
  action: 'checking' | 'copy' | 'to_fits' | 'to_ser' | 'blocked'
  internal_format?: string | null
  estimated_output_bytes?: number | null
  warnings: string[]
  blockers: string[]
  [key: string]: unknown
}

export interface ImportPlan {
  project_target?: ImportInput['project_target'] | null
  preview_id: string
  state: 'checking' | 'ready' | 'blocked'
  media_type: MediaType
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
  items: PlanItem[]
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

export interface AcceptedOperation {
  operation_id: number
  kind: string
  status: string
}

export interface OperationSummary {
  operation_id: number
  kind: 'import' | 'export' | 'delete' | 'delete_frame' | 'repair' | 'publish'
  status: 'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'paused' | 'blocked' | 'cancelled' | 'unconfirmed'
  phase: string
  processed: number
  total: number | null
  cancel_requested: boolean
  cancellable: boolean
  can_verify_export: boolean
  cleanup_pending: boolean
  created_at_utc: string
  updated_at_utc: string
  error: { code: string; stage?: string; reason_code?: string; request_id?: string } | null
}

export interface OperationDetail extends OperationSummary {
  resource_id?: number | null
  retryable_units: number[]
  result?: Record<string, unknown> | null
}

export interface CancelReceipt {
  operation_id: number
  status: OperationSummary['status']
  cancel_requested: boolean
}

export interface OperationPage {
  items: OperationSummary[]
  total: number
  active_count: number
  next_cursor: string | null
}

export interface ImportUnitResult {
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

export interface ImportReceipt extends OperationSummary {
  retryable_units: number[]
  planned_asset_count: number
  project_skipped_count?: number
  created_count: number
  failed_count: number
  remaining_count: number
  created: ImportUnitResult[]
  failed: ImportUnitResult[]
  remaining: number[]
  next_cursor: string | null
}

export interface AppendReceipt extends OperationSummary {
  retryable_units: number[]
  expected_version: number | null
  asset_id: number
  added_count: number | null
  file_count: number | null
  row_version: number | null
}

export type ImportOperationReceipt = ImportReceipt | AppendReceipt

export interface ExportReceipt extends OperationSummary {
  kind: 'export'
  asset_id: number
  file_count: number
  copied_count: number
  verified_bytes: number
  output_name?: string | null
}

export type AssetReference =
  | { relation: 'derived_result'; id: number; name: string }
  | { relation: 'project'; project_id: number; reference_id: number; folder_id: number; name: string; folder_path: string[] }

export interface AssetDeletionImpact {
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

export interface FrameDeletionImpact {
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

export interface OpenFolderResult {
  asset_id: number
  opened: boolean
}
