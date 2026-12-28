import { isRecord } from '@/api/errors'
import { isAssetReference } from '@/api/media/mediaSchema'
import type { AssetDetail, AssetFile, AssetPage, AssetRelation, AssetSummary, FilePage, MediaType, ReferencePage, SourcePage } from '../model/types'

function isId(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function isFiniteOrNull(value: unknown): value is number | null {
  return value === null || (typeof value === 'number' && Number.isFinite(value))
}

function isCursor(value: unknown): value is string | null {
  return value === null || (typeof value === 'string' && value.length > 0)
}

const mediaTypes: MediaType[] = ['sequence', 'image', 'video']
const readStates = ['unchecked', 'readable', 'partial', 'missing', 'unavailable', 'changed']

export function parseAssetSummary(value: unknown): AssetSummary {
  if (!isRecord(value) || !isId(value.id) || typeof value.name !== 'string' || !value.name.trim()
    || !mediaTypes.includes(value.media_type as MediaType) || typeof value.role !== 'string'
    || (value.source_node_type !== undefined && value.source_node_type !== 'AstroPhotoFileSource')
    || !(value.is_calibrated === null || typeof value.is_calibrated === 'boolean')
    || !(value.frame_type === null || typeof value.frame_type === 'string')
    || !['imported', 'workflow', 'library_copy'].includes(String(value.origin))
    || !isCount(value.row_version) || value.row_version < 1 || !isCount(value.file_count) || !isCount(value.excluded_count)
    || typeof value.created_at_utc !== 'string' || typeof value.updated_at_utc !== 'string'
    || !(value.target === null || typeof value.target === 'string') || !(value.captured_at === null || typeof value.captured_at === 'string')
    || !(value.filter_id === null || isId(value.filter_id))
    || !isFiniteOrNull(value.gain) || !isFiniteOrNull(value.temperature_c)
    || !(value.bin === null || isId(value.bin))
    || !(value.primary_optics_name === null || typeof value.primary_optics_name === 'string')
    || !(value.camera_name === null || typeof value.camera_name === 'string')
    || !(value.filter_name === null || typeof value.filter_name === 'string')
    || !isFiniteOrNull(value.exposure_s) || !isFiniteOrNull(value.total_exposure_s) || !isFiniteOrNull(value.unexcluded_exposure_s)
    || !(value.match === null || (isRecord(value.match) && isId(value.match.file_id) && isCount(value.match.position)
      && typeof value.match.name === 'string' && typeof value.match.stored_filename === 'string'))) {
    throw new TypeError('Invalid asset summary')
  }
  return value as unknown as AssetSummary
}

export function parseAssetPage(value: unknown): AssetPage {
  if (!isRecord(value) || !Array.isArray(value.items) || !isCount(value.total) || !isCursor(value.next_cursor))
    throw new TypeError('Invalid asset page')
  return { items: value.items.map(parseAssetSummary), total: value.total, next_cursor: value.next_cursor }
}

export function parseAssetDetail(value: unknown, id?: number): AssetDetail {
  const summary = parseAssetSummary(value)
  if (!isRecord(value) || (id !== undefined && summary.id !== id)
    || (value.storage_location_id !== undefined && (!isId(value.storage_location_id) || typeof value.storage_location_name !== 'string'))
    || (value.archived_frame_count !== undefined && !isCount(value.archived_frame_count))
    || !(value.notes === null || typeof value.notes === 'string') || ![value.camera_id, value.primary_optics_id, value.equipment_setup_id].every(item => item === null || isId(item))
    || !isRecord(value.capture_fields) || !(value.equipment_snapshot === null || isRecord(value.equipment_snapshot))
    || typeof value.read_state !== 'string' || !readStates.includes(value.read_state) || !isCount(value.size_bytes)) {
    throw new TypeError('Invalid asset detail')
  }
  return value as unknown as AssetDetail
}

function parseFile(value: unknown): AssetFile {
  if (!isRecord(value) || !isId(value.file_id) || !isCount(value.position) || typeof value.name !== 'string'
    || typeof value.stored_filename !== 'string' || typeof value.file_format !== 'string' || !isCount(value.size_bytes)
    || typeof value.read_state !== 'string' || !readStates.includes(value.read_state) || !isRecord(value.media_properties)
    || !isRecord(value.conversion) || !(value.excluded === undefined || typeof value.excluded === 'boolean')) {
    throw new TypeError('Invalid asset file')
  }
  return value as unknown as AssetFile
}

export function parseFilePage(value: unknown, id: number, version: number): FilePage {
  if (!isRecord(value) || value.asset_id !== id || value.row_version !== version || !isCount(value.total)
    || !isCount(value.excluded_count) || !Array.isArray(value.items) || !isCursor(value.next_cursor)) {
    throw new TypeError('Invalid asset file page')
  }
  return { asset_id: id, row_version: version, total: value.total, excluded_count: value.excluded_count, items: value.items.map(parseFile), next_cursor: value.next_cursor }
}

export function parseReferencePage(value: unknown, id: number, relation: AssetRelation): ReferencePage {
  if (!isRecord(value) || value.asset_id !== id || !isId(value.row_version) || !isRecord(value.counts)
    || !isCount(value.total) || value.counts[relation] !== value.total || !isCursor(value.next_cursor)
    || !Array.isArray(value.items) || !value.items.every(isAssetReference) || !value.items.every(item => item.relation === relation))
    throw new TypeError('Invalid asset references')
  return { asset_id: id, row_version: value.row_version, counts: { [relation]: value.total },
    items: value.items, total: value.total, next_cursor: value.next_cursor }
}

export function parseSourcePage(value: unknown, id: number): SourcePage {
  if (!isRecord(value) || value.asset_id !== id || !Array.isArray(value.items) || !isCount(value.total) || !isCursor(value.next_cursor))
    throw new TypeError('Invalid asset provenance')
  return value as unknown as SourcePage
}
