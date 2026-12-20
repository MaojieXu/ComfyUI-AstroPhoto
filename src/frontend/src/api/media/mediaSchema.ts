import { isRecord } from '@/api/errors'
import type { AssetReference, FrameType, MediaType, RepairPreview, Role } from '@/api/media/mediaTypes'
import type { AcceptedOperation, AppendReceipt, AssetDeletionImpact, CancelReceipt, DeleteReceipt, ExportReceipt, FrameDeleteReceipt, FrameDeletionImpact, ImportOperationReceipt, ImportPlan, ImportReceipt, MediaCapabilities, OpenFolderResult, OperationDetail, OperationPage, OperationSummary, PlanItem } from '@/api/media/mediaTypes'

const mediaTypes: MediaType[] = ['image', 'sequence', 'video']
const planStates = ['checking', 'ready', 'blocked']
const actions = ['checking', 'copy', 'to_fits', 'to_ser', 'blocked']
const operationKinds = ['import', 'export', 'delete', 'delete_frame', 'repair', 'publish']
const operationStates = ['queued', 'running', 'completed', 'partial', 'failed', 'paused', 'blocked', 'cancelled', 'unconfirmed']
const frameTypes: FrameType[] = ['light', 'dark', 'dark_flat', 'flat', 'bias', 'unknown']
const roles: Role[] = ['capture', 'master', 'intermediate', 'result', 'unknown']

function id(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0
}

function count(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function optionalBytes(value: unknown): value is number | null | undefined {
  return value === undefined || value === null || count(value)
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(item => typeof item === 'string')
}

function nullableString(value: unknown): boolean {
  return value === null || typeof value === 'string'
}

function parseInitialValues(value: unknown): boolean {
  if (value === undefined || value === null) return true
  if (!isRecord(value)
    || !(value.frame_type === undefined || value.frame_type === null || frameTypes.includes(value.frame_type as FrameType))
    || !(value.role === undefined || roles.includes(value.role as Role))
    || !(value.is_calibrated === undefined || value.is_calibrated === null || typeof value.is_calibrated === 'boolean')
    || !(value.notes === undefined || nullableString(value.notes))
    || !(value.capture_fields === undefined || value.capture_fields === null || isRecord(value.capture_fields))
    || !['camera_id', 'primary_optics_id', 'equipment_setup_id', 'filter_id'].every(key =>
      value[key] === undefined || value[key] === null || id(value[key]))) return false
  if (value.capture_fields === undefined || value.capture_fields === null) return true
  const fields = value.capture_fields as Record<string, unknown>
  return ['target', 'captured_at'].every(key => fields[key] === undefined || nullableString(fields[key]))
    && ['exposure_s', 'gain', 'offset', 'iso', 'temperature_c', 'bin', 'focal_length_mm', 'f_number'].every(key =>
      fields[key] === undefined || fields[key] === null || (typeof fields[key] === 'number' && Number.isFinite(fields[key])))
}

function parsePrefillSources(value: unknown): boolean {
  return value === undefined || (Array.isArray(value) && value.every(item => isRecord(item)
    && id(item.asset_id) && id(item.row_version) && (item.name === undefined || typeof item.name === 'string')))
}

export function parseMediaCapabilities(value: unknown): MediaCapabilities {
  if (!isRecord(value) || !Array.isArray(value.items)) throw new TypeError('Invalid media capabilities')
  const items = value.items.map((item: unknown) => {
    if (!isRecord(item) || typeof item.source_format !== 'string' || !mediaTypes.includes(item.media_type as MediaType)
      || typeof item.probe !== 'boolean' || !['supported', 'conditional', 'unsupported'].includes(String(item.import))
      || !strings(item.representations) || !strings(item.limitations)
      || !(item.internal_format === undefined || item.internal_format === null || typeof item.internal_format === 'string'))
      throw new TypeError('Invalid media capability')
    return item
  })
  return { items: items as unknown as MediaCapabilities['items'] }
}

function parsePlanItem(value: unknown): PlanItem {
  if (!isRecord(value) || !count(value.source_index) || !count(value.unit_index)
    || typeof value.name !== 'string' || typeof value.asset_name !== 'string'
    || !(value.stored_filename === undefined || value.stored_filename === null || typeof value.stored_filename === 'string')
    || !(value.duplicate_of === undefined || value.duplicate_of === null || count(value.duplicate_of))
    || !(value.source_format === undefined || value.source_format === null || typeof value.source_format === 'string')
    || !actions.includes(String(value.action))
    || !(value.internal_format === undefined || value.internal_format === null || typeof value.internal_format === 'string')
    || !optionalBytes(value.estimated_output_bytes) || !strings(value.warnings) || !strings(value.blockers))
    throw new TypeError('Invalid import plan item')
  return value as unknown as PlanItem
}

export function parseImportPlan(value: unknown): ImportPlan {
  if (!isRecord(value) || typeof value.preview_id !== 'string' || !value.preview_id
    || !planStates.includes(String(value.state)) || !mediaTypes.includes(value.media_type as MediaType)
    || !count(value.ignored_count) || !count(value.input_file_count)
    || (value.project_target != null && (!isRecord(value.project_target) || !id(value.project_target.project_id) || !id(value.project_target.folder_id)))
    || !count(value.planned_asset_count)
    || !optionalBytes(value.estimated_peak_bytes) || !optionalBytes(value.available_bytes)
    || typeof value.allowed !== 'boolean' || !strings(value.blockers) || !strings(value.warnings)
    || !(value.expires_at_utc === undefined || value.expires_at_utc === null || typeof value.expires_at_utc === 'string')
    || !parseInitialValues(value.initial_values) || !parsePrefillSources(value.prefill_sources)
    || !(value.append_to === undefined || value.append_to === null || (isRecord(value.append_to)
      && id(value.append_to.asset_id) && id(value.append_to.expected_version)
      && count(value.append_to.before_count) && count(value.append_to.added_count) && count(value.append_to.after_count)))
    || !Array.isArray(value.items) || !count(value.total)
    || !(value.next_cursor === null || (typeof value.next_cursor === 'string' && value.next_cursor.length > 0)))
    throw new TypeError('Invalid import plan')
  return { ...value, items: value.items.map(parsePlanItem) } as ImportPlan
}

export function parseRepairPreview(value: unknown): RepairPreview {
  if (!isRecord(value) || !id(value.asset_id) || !id(value.file_id) || !id(value.expected_version)
    || typeof value.filename !== 'string' || !value.filename.trim()
    || !id(value.width) || !id(value.height) || !id(value.channels) || !id(value.bit_depth)
    || typeof value.sample_type !== 'string' || !value.sample_type.trim()
    || !(value.frame_count == null || id(value.frame_count))
    || typeof value.confirmation !== 'string' || !value.confirmation.trim())
    throw new TypeError('Invalid repair preview')
  return value as unknown as RepairPreview
}

export function parseAcceptedOperation(value: unknown): AcceptedOperation {
  if (!isRecord(value) || !id(value.operation_id) || typeof value.kind !== 'string' || typeof value.status !== 'string')
    throw new TypeError('Invalid operation receipt')
  return value as unknown as AcceptedOperation
}

export function parseOperationSummary(value: unknown): OperationSummary {
  if (!isRecord(value) || !id(value.operation_id) || !operationKinds.includes(String(value.kind))
    || !operationStates.includes(String(value.status)) || typeof value.phase !== 'string'
    || !count(value.processed) || !(value.total === null || count(value.total))
    || typeof value.cancel_requested !== 'boolean' || typeof value.cancellable !== 'boolean'
    || typeof value.can_verify_export !== 'boolean'
    || typeof value.cleanup_pending !== 'boolean' || typeof value.created_at_utc !== 'string'
    || typeof value.updated_at_utc !== 'string'
    || !(value.error === undefined || value.error === null || (isRecord(value.error) && typeof value.error.code === 'string')))
    throw new TypeError('Invalid operation summary')
  return value as unknown as OperationSummary
}

function validRetryUnits(value: unknown): boolean {
  return Array.isArray(value) && value.every(count)
}

export function parseOperationDetail(value: unknown): OperationDetail {
  parseOperationSummary(value)
  if (!isRecord(value) || !validRetryUnits(value.retryable_units)
    || !(value.resource_id === undefined || value.resource_id === null || id(value.resource_id))
    || !(value.result === undefined || value.result === null || isRecord(value.result)))
    throw new TypeError('Invalid operation detail')
  return value as unknown as OperationDetail
}

export function parseCancelReceipt(value: unknown): CancelReceipt {
  if (!isRecord(value) || !id(value.operation_id) || !operationStates.includes(String(value.status))
    || typeof value.cancel_requested !== 'boolean') throw new TypeError('Invalid cancel receipt')
  return value as unknown as CancelReceipt
}

export function parseImportReceipt(value: unknown): ImportReceipt {
  parseOperationSummary(value)
  if (!isRecord(value) || value.kind !== 'import' || !validRetryUnits(value.retryable_units)
    || !count(value.planned_asset_count) || !count(value.created_count)
    || (value.project_skipped_count !== undefined && !count(value.project_skipped_count))
    || !count(value.failed_count) || !count(value.remaining_count)
    || !Array.isArray(value.created) || !Array.isArray(value.failed) || !Array.isArray(value.remaining)
    || !value.remaining.every(count)
    || !count(value.total) || !(value.next_cursor === null || (typeof value.next_cursor === 'string' && value.next_cursor.length > 0)))
    throw new TypeError('Invalid import receipt')
  return value as unknown as ImportReceipt
}

export function parseAppendReceipt(value: unknown): AppendReceipt {
  parseOperationSummary(value)
  if (!isRecord(value) || value.kind !== 'import' || !validRetryUnits(value.retryable_units) || !id(value.asset_id)
    || !(value.expected_version === null || id(value.expected_version))
    || !(value.added_count === null || count(value.added_count))
    || !(value.file_count === null || count(value.file_count))
    || !(value.row_version === null || (count(value.row_version) && value.row_version > 0)))
    throw new TypeError('Invalid append receipt')
  return value as unknown as AppendReceipt
}

export function parseImportOperationReceipt(value: unknown): ImportOperationReceipt {
  return isRecord(value) && 'added_count' in value ? parseAppendReceipt(value) : parseImportReceipt(value)
}

export function parseExportReceipt(value: unknown): ExportReceipt {
  parseOperationSummary(value)
  if (!isRecord(value) || value.kind !== 'export' || !id(value.asset_id) || !count(value.file_count) || !count(value.copied_count)
    || !count(value.verified_bytes) || !(value.output_name === undefined || value.output_name === null || typeof value.output_name === 'string'))
    throw new TypeError('Invalid export receipt')
  return value as unknown as ExportReceipt
}

export function isAssetReference(value: unknown): value is AssetReference {
  if (!isRecord(value) || typeof value.name !== 'string' || !value.name.trim()) return false
  if (value.relation === 'derived_result') return id(value.id)
  return value.relation === 'project' && id(value.project_id) && id(value.reference_id) && id(value.folder_id)
    && strings(value.folder_path) && value.folder_path.every(part => !!part.trim())
}

export function parseAssetDeletionImpact(value: unknown): AssetDeletionImpact {
  if (!isRecord(value) || !id(value.asset_id) || !count(value.row_version) || value.row_version < 1
    || typeof value.allowed !== 'boolean' || !count(value.managed_file_count) || !count(value.estimated_bytes)
    || !strings(value.blockers) || !Array.isArray(value.affected_results) || !value.affected_results.every(id)
    || !Array.isArray(value.references) || !value.references.every(isAssetReference)
    || !Array.isArray(value.missing_file_ids) || !value.missing_file_ids.every(id)
    || !(value.confirmation === undefined || typeof value.confirmation === 'string'))
    throw new TypeError('Invalid asset deletion impact')
  return value as unknown as AssetDeletionImpact
}

export function parseFrameDeletionImpact(value: unknown): FrameDeletionImpact {
  if (!isRecord(value) || !id(value.asset_id) || !id(value.file_id) || !count(value.row_version) || value.row_version < 1
    || !count(value.remaining_count) || typeof value.requires_asset_delete !== 'boolean' || typeof value.missing !== 'boolean'
    || typeof value.allowed !== 'boolean' || !strings(value.blockers)
    || !(value.confirmation === undefined || typeof value.confirmation === 'string'))
    throw new TypeError('Invalid frame deletion impact')
  return value as unknown as FrameDeletionImpact
}

export function parseDeleteReceipt(value: unknown): DeleteReceipt {
  if (!isRecord(value) || !id(value.operation_id) || !id(value.id) || typeof value.deleted !== 'boolean'
    || !count(value.managed_file_count) || typeof value.cleanup_pending !== 'boolean'
    || !(value.released_bytes === undefined || count(value.released_bytes)))
    throw new TypeError('Invalid delete receipt')
  return value as unknown as DeleteReceipt
}

export function parseFrameDeleteReceipt(value: unknown): FrameDeleteReceipt {
  if (!isRecord(value) || !id(value.operation_id) || !id(value.asset_id) || !id(value.file_id)
    || !count(value.row_version) || value.row_version < 1 || !count(value.file_count) || !count(value.excluded_count)
    || typeof value.cleanup_pending !== 'boolean' || !(value.released_bytes === undefined || count(value.released_bytes)))
    throw new TypeError('Invalid frame delete receipt')
  return value as unknown as FrameDeleteReceipt
}

export function parseOpenFolderResult(value: unknown): OpenFolderResult {
  if (!isRecord(value) || !id(value.asset_id) || typeof value.opened !== 'boolean')
    throw new TypeError('Invalid open-folder result')
  return value as unknown as OpenFolderResult
}

export function parseOperationPage(value: unknown): OperationPage {
  if (!isRecord(value) || !Array.isArray(value.items) || !count(value.total) || !count(value.active_count)
    || !(value.next_cursor === null || (typeof value.next_cursor === 'string' && value.next_cursor.length > 0)))
    throw new TypeError('Invalid operation page')
  return { items: value.items.map(parseOperationSummary), total: value.total, active_count: value.active_count, next_cursor: value.next_cursor }
}
