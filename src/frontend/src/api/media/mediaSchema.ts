import { isRecord } from '@/api/errors'
import type { AssetReference, FrameType, MediaType, RepairPreview, Role } from '@/api/media/mediaTypes'
import type {
  AcceptedOperationResponse, AppendReceipt, AssetDeletionImpactResponse, CancelReceipt, DeleteReceipt,
  FrameDeleteReceipt, FrameDeletionImpactResponse, ImportOperationReceipt, ImportPlanItemResponse, ImportPlanResponse,
  ImportReceipt, MediaCapabilitiesResponse, OperationDetailResponse, OperationPageResponse, OperationSummaryResponse,
} from '@/api/media/mediaTypes'

const mediaTypes: MediaType[] = ['image', 'sequence', 'video']
const planStates = ['checking', 'ready', 'blocked']
const actions = ['checking', 'copy', 'to_zarr', 'to_ser', 'blocked']
const operationKinds = ['import', 'export', 'delete', 'delete_frame', 'repair', 'publish','migration','backup','restore','archive']
const operationStates = ['queued', 'running', 'completed', 'partial', 'failed', 'paused', 'blocked', 'cancelled', 'unconfirmed']
const frameTypes: FrameType[] = ['light', 'dark', 'dark_flat', 'flat', 'bias', 'unknown']
const roles: Role[] = ['capture', 'master', 'intermediate', 'result', 'unknown']

function isPositiveInteger(reportedNumber: unknown): reportedNumber is number {
  return typeof reportedNumber === 'number' && Number.isSafeInteger(reportedNumber) && reportedNumber > 0
}

function isNonnegativeCount(reportedCount: unknown): reportedCount is number {
  return typeof reportedCount === 'number' && Number.isSafeInteger(reportedCount) && reportedCount >= 0
}

function isOptionalByteCount(reportedBytes: unknown): reportedBytes is number | null | undefined {
  return reportedBytes === undefined || reportedBytes === null || isNonnegativeCount(reportedBytes)
}

function isStringArray(responseEntries: unknown): responseEntries is string[] {
  return Array.isArray(responseEntries) && responseEntries.every(responseEntry => typeof responseEntry === 'string')
}

function isNullableText(responseText: unknown): boolean {
  return responseText === null || typeof responseText === 'string'
}

function isImportPrefillValid(initialValues: unknown): boolean {
  if (initialValues === undefined || initialValues === null) return true
  if (!isRecord(initialValues)
    || !(initialValues.frame_type === undefined || initialValues.frame_type === null || frameTypes.includes(initialValues.frame_type as FrameType))
    || !(initialValues.role === undefined || roles.includes(initialValues.role as Role))
    || !(initialValues.is_calibrated === undefined || initialValues.is_calibrated === null || typeof initialValues.is_calibrated === 'boolean')
    || !(initialValues.notes === undefined || isNullableText(initialValues.notes))
    || !(initialValues.capture_fields === undefined || initialValues.capture_fields === null || isRecord(initialValues.capture_fields))
    || !['camera_id', 'primary_optics_id', 'equipment_setup_id', 'filter_id'].every(equipmentKey =>
      initialValues[equipmentKey] === undefined || initialValues[equipmentKey] === null || isPositiveInteger(initialValues[equipmentKey]))) return false
  if (initialValues.capture_fields === undefined || initialValues.capture_fields === null) return true
  const captureFields = initialValues.capture_fields as Record<string, unknown>
  return ['target', 'captured_at'].every(textKey => captureFields[textKey] === undefined || isNullableText(captureFields[textKey]))
    && ['exposure_s', 'gain', 'offset', 'iso', 'temperature_c', 'bin', 'focal_length_mm', 'f_number'].every(numberKey =>
      captureFields[numberKey] === undefined || captureFields[numberKey] === null || (typeof captureFields[numberKey] === 'number' && Number.isFinite(captureFields[numberKey])))
}

function isPrefillSourceListValid(prefillSources: unknown): boolean {
  return prefillSources === undefined || (Array.isArray(prefillSources) && prefillSources.every(sourceAsset => isRecord(sourceAsset)
    && isPositiveInteger(sourceAsset.asset_id) && isPositiveInteger(sourceAsset.row_version) && (sourceAsset.name === undefined || typeof sourceAsset.name === 'string')))
}

export function parseMediaCapabilities(capabilityResponse: unknown): MediaCapabilitiesResponse {
  if (!isRecord(capabilityResponse) || !Array.isArray(capabilityResponse.items)) throw new TypeError('Invalid media capabilities')
  const formatCapabilities = capabilityResponse.items.map((formatCapability: unknown) => {
    if (!isRecord(formatCapability) || typeof formatCapability.source_format !== 'string' || !mediaTypes.includes(formatCapability.media_type as MediaType)
      || typeof formatCapability.probe !== 'boolean' || !['supported', 'conditional', 'unsupported'].includes(String(formatCapability.import))
      || !isStringArray(formatCapability.representations) || !isStringArray(formatCapability.limitations)
      || !(formatCapability.internal_format === undefined || formatCapability.internal_format === null || typeof formatCapability.internal_format === 'string'))
      throw new TypeError('Invalid media capability')
    return formatCapability
  })
  return { items: formatCapabilities as unknown as MediaCapabilitiesResponse['items'] }
}

function parsePlanItem(planItem: unknown): ImportPlanItemResponse {
  if (!isRecord(planItem) || !isNonnegativeCount(planItem.source_index) || !isNonnegativeCount(planItem.unit_index)
    || typeof planItem.name !== 'string' || typeof planItem.asset_name !== 'string'
    || !(planItem.stored_filename === undefined || isNullableText(planItem.stored_filename))
    || !(planItem.duplicate_of === undefined || planItem.duplicate_of === null || isNonnegativeCount(planItem.duplicate_of))
    || !(planItem.source_format === undefined || isNullableText(planItem.source_format))
    || !actions.includes(String(planItem.action))
    || !(planItem.internal_format === undefined || isNullableText(planItem.internal_format))
    || !isOptionalByteCount(planItem.estimated_output_bytes) || !isStringArray(planItem.warnings) || !isStringArray(planItem.blockers))
    throw new TypeError('Invalid import plan item')
  return planItem as unknown as ImportPlanItemResponse
}

export function parseImportPlan(importPlan: unknown): ImportPlanResponse {
  if (!isRecord(importPlan) || typeof importPlan.preview_id !== 'string' || !importPlan.preview_id
    || !planStates.includes(String(importPlan.state)) || !mediaTypes.includes(importPlan.media_type as MediaType)
    || !isOptionalByteCount(importPlan.selected_bytes) || (importPlan.ignored_names !== undefined && !isStringArray(importPlan.ignored_names))
    || !isNonnegativeCount(importPlan.ignored_count) || !isNonnegativeCount(importPlan.input_file_count)
    || !isNonnegativeCount(importPlan.planned_asset_count)
    || (importPlan.size_warning !== undefined && typeof importPlan.size_warning !== 'boolean')
    || (importPlan.locations !== undefined && (!Array.isArray(importPlan.locations) || !importPlan.locations.every(importLocation =>
      isRecord(importLocation) && isPositiveInteger(importLocation.id) && isPositiveInteger(importLocation.version)
      && typeof importLocation.name === 'string' && typeof importLocation.online === 'boolean')))
    || (importPlan.targets !== undefined && (!Array.isArray(importPlan.targets) || !importPlan.targets.every(importDestination =>
      isRecord(importDestination) && isNonnegativeCount(importDestination.unit_index) && isPositiveInteger(importDestination.storage_location_id)
      && isPositiveInteger(importDestination.expected_version))))
    || !isOptionalByteCount(importPlan.estimated_peak_bytes) || !isOptionalByteCount(importPlan.available_bytes)
    || typeof importPlan.allowed !== 'boolean' || !isStringArray(importPlan.blockers) || !isStringArray(importPlan.warnings)
    || !(importPlan.expires_at_utc === undefined || isNullableText(importPlan.expires_at_utc))
    || !isImportPrefillValid(importPlan.initial_values) || !isPrefillSourceListValid(importPlan.prefill_sources)
    || !(importPlan.append_to === undefined || importPlan.append_to === null || (isRecord(importPlan.append_to)
      && isPositiveInteger(importPlan.append_to.asset_id) && isPositiveInteger(importPlan.append_to.expected_version)
      && isNonnegativeCount(importPlan.append_to.before_count) && isNonnegativeCount(importPlan.append_to.added_count) && isNonnegativeCount(importPlan.append_to.after_count)))
    || !Array.isArray(importPlan.items) || !isNonnegativeCount(importPlan.total)
    || !(importPlan.next_cursor === null || (typeof importPlan.next_cursor === 'string' && importPlan.next_cursor.length > 0)))
    throw new TypeError('Invalid import plan')
  return { ...importPlan, items: importPlan.items.map(parsePlanItem) } as ImportPlanResponse
}

export function parseRepairPreview(repairPreview: unknown): RepairPreview {
  if (!isRecord(repairPreview) || !isPositiveInteger(repairPreview.asset_id) || !isPositiveInteger(repairPreview.file_id) || !isPositiveInteger(repairPreview.expected_version)
    || typeof repairPreview.filename !== 'string' || !repairPreview.filename.trim()
    || !isPositiveInteger(repairPreview.width) || !isPositiveInteger(repairPreview.height)
    || !isPositiveInteger(repairPreview.channels) || !isPositiveInteger(repairPreview.bit_depth)
    || typeof repairPreview.sample_type !== 'string' || !repairPreview.sample_type.trim()
    || !(repairPreview.frame_count == null || isPositiveInteger(repairPreview.frame_count))
    || typeof repairPreview.confirmation !== 'string' || !repairPreview.confirmation.trim())
    throw new TypeError('Invalid repair preview')
  return repairPreview as unknown as RepairPreview
}

export function parseAcceptedOperation(acceptedOperation: unknown): AcceptedOperationResponse {
  if (!isRecord(acceptedOperation) || !isPositiveInteger(acceptedOperation.operation_id) || typeof acceptedOperation.kind !== 'string' || typeof acceptedOperation.status !== 'string')
    throw new TypeError('Invalid operation receipt')
  return acceptedOperation as unknown as AcceptedOperationResponse
}

export function parseOperationSummary(taskSummary: unknown): OperationSummaryResponse {
  if (!isRecord(taskSummary) || !isPositiveInteger(taskSummary.operation_id) || !operationKinds.includes(String(taskSummary.kind))
    || !operationStates.includes(String(taskSummary.status)) || typeof taskSummary.phase !== 'string'
    || (taskSummary.wait_reason != null && typeof taskSummary.wait_reason !== 'string')
    || !isOptionalByteCount(taskSummary.memory_deficit_bytes)
    || (taskSummary.can_resume !== undefined && typeof taskSummary.can_resume !== 'boolean')
    || (taskSummary.pause_version != null && !isPositiveInteger(taskSummary.pause_version))
    || (taskSummary.requires_selection !== undefined && typeof taskSummary.requires_selection !== 'boolean')
    || (taskSummary.location_name != null && typeof taskSummary.location_name !== 'string')
    || (taskSummary.media_type != null && !mediaTypes.includes(taskSummary.media_type as MediaType))
    || (taskSummary.imported != null && !isNonnegativeCount(taskSummary.imported)) || (taskSummary.unsuccessful != null && !isNonnegativeCount(taskSummary.unsuccessful))
    || (taskSummary.asset_name != null && typeof taskSummary.asset_name !== 'string') || (taskSummary.prepared != null && !isNonnegativeCount(taskSummary.prepared))
    || !isNonnegativeCount(taskSummary.processed) || !(taskSummary.total === null || isNonnegativeCount(taskSummary.total))
    || typeof taskSummary.cancel_requested !== 'boolean' || typeof taskSummary.cancellable !== 'boolean'
    || typeof taskSummary.cleanup_pending !== 'boolean' || typeof taskSummary.created_at_utc !== 'string'
    || typeof taskSummary.updated_at_utc !== 'string'
    || !(taskSummary.error === undefined || taskSummary.error === null || (isRecord(taskSummary.error) && typeof taskSummary.error.code === 'string')))
    throw new TypeError('Invalid operation summary')
  return taskSummary as unknown as OperationSummaryResponse
}

function isRetryUnitListValid(retryUnitIndices: unknown): boolean {
  return Array.isArray(retryUnitIndices) && retryUnitIndices.every(isNonnegativeCount)
}

export function parseOperationDetail(taskDetail: unknown): OperationDetailResponse {
  parseOperationSummary(taskDetail)
  if (!isRecord(taskDetail) || !isRetryUnitListValid(taskDetail.retryable_units)
    || !(taskDetail.resource_id === undefined || taskDetail.resource_id === null || isPositiveInteger(taskDetail.resource_id))
    || !(taskDetail.result === undefined || taskDetail.result === null || isRecord(taskDetail.result)))
    throw new TypeError('Invalid operation detail')
  return taskDetail as unknown as OperationDetailResponse
}

export function parseCancelReceipt(cancelReceipt: unknown): CancelReceipt {
  if (!isRecord(cancelReceipt) || !isPositiveInteger(cancelReceipt.operation_id) || !operationStates.includes(String(cancelReceipt.status))
    || typeof cancelReceipt.cancel_requested !== 'boolean') throw new TypeError('Invalid cancel receipt')
  return cancelReceipt as unknown as CancelReceipt
}

export function parseImportReceipt(importReceipt: unknown): ImportReceipt {
  parseOperationSummary(importReceipt)
  if (!isRecord(importReceipt) || importReceipt.kind !== 'import' || !isRetryUnitListValid(importReceipt.retryable_units)
    || !isNonnegativeCount(importReceipt.planned_asset_count) || !isNonnegativeCount(importReceipt.created_count)
    || !isNonnegativeCount(importReceipt.failed_count) || !isNonnegativeCount(importReceipt.remaining_count)
    || !Array.isArray(importReceipt.created) || !Array.isArray(importReceipt.failed) || !Array.isArray(importReceipt.remaining)
    || !importReceipt.created.every(createdAsset => isRecord(createdAsset) && isPositiveInteger(createdAsset.asset_id) && isNonnegativeCount(createdAsset.unit_index))
    || !importReceipt.failed.every(failedSource => isRecord(failedSource) && isNonnegativeCount(failedSource.unit_index) && (failedSource.filename == null || typeof failedSource.filename === 'string'))
    || !importReceipt.remaining.every(isNonnegativeCount)
    || !isNonnegativeCount(importReceipt.total) || !(importReceipt.next_cursor === null || (typeof importReceipt.next_cursor === 'string' && importReceipt.next_cursor.length > 0)))
    throw new TypeError('Invalid import receipt')
  return importReceipt as unknown as ImportReceipt
}

export function parseAppendReceipt(appendReceipt: unknown): AppendReceipt {
  parseOperationSummary(appendReceipt)
  if (!isRecord(appendReceipt) || appendReceipt.kind !== 'import' || !isRetryUnitListValid(appendReceipt.retryable_units) || !isPositiveInteger(appendReceipt.asset_id)
    || !(appendReceipt.expected_version === null || isPositiveInteger(appendReceipt.expected_version))
    || !(appendReceipt.added_count === null || isNonnegativeCount(appendReceipt.added_count))
    || !(appendReceipt.file_count === null || isNonnegativeCount(appendReceipt.file_count))
    || !(appendReceipt.row_version === null || (isNonnegativeCount(appendReceipt.row_version) && appendReceipt.row_version > 0)))
    throw new TypeError('Invalid append receipt')
  return appendReceipt as unknown as AppendReceipt
}

export function parseImportOperationReceipt(operationReceipt: unknown): ImportOperationReceipt {
  return isRecord(operationReceipt) && 'added_count' in operationReceipt ? parseAppendReceipt(operationReceipt) : parseImportReceipt(operationReceipt)
}


export function isAssetReference(assetReference: unknown): assetReference is AssetReference {
  if (!isRecord(assetReference) || typeof assetReference.name !== 'string' || !assetReference.name.trim()) return false
  return assetReference.relation === 'derived_result' && isPositiveInteger(assetReference.id)
}

export function parseAssetDeletionImpact(assetImpact: unknown): AssetDeletionImpactResponse {
  if (!isRecord(assetImpact) || !isPositiveInteger(assetImpact.asset_id) || !isNonnegativeCount(assetImpact.row_version) || assetImpact.row_version < 1
    || typeof assetImpact.allowed !== 'boolean' || !isNonnegativeCount(assetImpact.managed_file_count) || !isNonnegativeCount(assetImpact.estimated_bytes)
    || !isStringArray(assetImpact.blockers) || !Array.isArray(assetImpact.affected_results) || !assetImpact.affected_results.every(isPositiveInteger)
    || !Array.isArray(assetImpact.references) || !assetImpact.references.every(isAssetReference)
    || !Array.isArray(assetImpact.missing_file_ids) || !assetImpact.missing_file_ids.every(isPositiveInteger)
    || !(assetImpact.confirmation === undefined || typeof assetImpact.confirmation === 'string'))
    throw new TypeError('Invalid asset deletion impact')
  return assetImpact as unknown as AssetDeletionImpactResponse
}

export function parseFrameDeletionImpact(frameImpact: unknown): FrameDeletionImpactResponse {
  if (!isRecord(frameImpact) || !isPositiveInteger(frameImpact.asset_id) || !isPositiveInteger(frameImpact.file_id) || !isNonnegativeCount(frameImpact.row_version) || frameImpact.row_version < 1
    || !isNonnegativeCount(frameImpact.remaining_count) || typeof frameImpact.requires_asset_delete !== 'boolean' || typeof frameImpact.missing !== 'boolean'
    || typeof frameImpact.allowed !== 'boolean' || !isStringArray(frameImpact.blockers)
    || !(frameImpact.confirmation === undefined || typeof frameImpact.confirmation === 'string'))
    throw new TypeError('Invalid frame deletion impact')
  return frameImpact as unknown as FrameDeletionImpactResponse
}

export function parseDeleteReceipt(deletionReceipt: unknown): DeleteReceipt {
  if (!isRecord(deletionReceipt) || !isPositiveInteger(deletionReceipt.operation_id) || !isPositiveInteger(deletionReceipt.id) || typeof deletionReceipt.deleted !== 'boolean'
    || !isNonnegativeCount(deletionReceipt.managed_file_count) || typeof deletionReceipt.cleanup_pending !== 'boolean'
    || !(deletionReceipt.released_bytes === undefined || isNonnegativeCount(deletionReceipt.released_bytes)))
    throw new TypeError('Invalid delete receipt')
  return deletionReceipt as unknown as DeleteReceipt
}

export function parseFrameDeleteReceipt(frameReceipt: unknown): FrameDeleteReceipt {
  if (!isRecord(frameReceipt) || !isPositiveInteger(frameReceipt.operation_id) || !isPositiveInteger(frameReceipt.asset_id) || !isPositiveInteger(frameReceipt.file_id)
    || !isNonnegativeCount(frameReceipt.row_version) || frameReceipt.row_version < 1 || !isNonnegativeCount(frameReceipt.file_count) || !isNonnegativeCount(frameReceipt.excluded_count)
    || typeof frameReceipt.cleanup_pending !== 'boolean' || !(frameReceipt.released_bytes === undefined || isNonnegativeCount(frameReceipt.released_bytes)))
    throw new TypeError('Invalid frame delete receipt')
  return frameReceipt as unknown as FrameDeleteReceipt
}


export function parseOperationPage(operationPage: unknown): OperationPageResponse {
  if (!isRecord(operationPage) || !Array.isArray(operationPage.items) || !isNonnegativeCount(operationPage.total) || !isNonnegativeCount(operationPage.active_count)
    || !(operationPage.next_cursor === null || (typeof operationPage.next_cursor === 'string' && operationPage.next_cursor.length > 0)))
    throw new TypeError('Invalid operation page')
  return { items: operationPage.items.map(parseOperationSummary), total: operationPage.total, active_count: operationPage.active_count, next_cursor: operationPage.next_cursor }
}
