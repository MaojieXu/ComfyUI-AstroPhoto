import { isRecord } from '@/api/errors'
import { kinds, patterns } from '../model/equipmentFields'
import type { Device, DeviceDetail, Detail, Impact, Page, Usage } from '../model/types'

export function isId(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0
}

export function count(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function cursor(value: unknown): value is string | null {
  return value === null || (typeof value === 'string' && value.length > 0)
}

export function parsePage<T>(data: unknown, parse: (item: unknown) => T): Page<T> {
  if (!isRecord(data) || !Array.isArray(data.items) || !count(data.total) || !cursor(data.next_cursor))
    throw new TypeError('Invalid equipment page')
  return { items: data.items.map(parse), total: data.total, next_cursor: data.next_cursor }
}

function named(data: unknown) {
  return isRecord(data) && isId(data.id) && typeof data.name === 'string' && !!data.name.trim()
}

export function base(data: unknown): data is Record<string, unknown> {
  return isRecord(data) && named(data) && count(data.row_version) && data.row_version > 0
    && (data.status === 'active' || data.status === 'inactive')
}

export function detail(data: Record<string, unknown>): data is Record<string, unknown> & Detail {
  return (data.notes === null || typeof data.notes === 'string')
    && typeof data.created_at_utc === 'string' && typeof data.updated_at_utc === 'string'
    && typeof data.has_capture_references === 'boolean'
}

function isDevice(data: unknown): data is Device {
  return base(data) && typeof data.product_name === 'string' && kinds.some(kind => data.equipment_type === kind)
}

export function parseDevice(data: unknown) {
  if (!isDevice(data)) throw new TypeError('Invalid device')
  return data
}

function isDetail(data: unknown): data is DeviceDetail {
  if (!isRecord(data) || !isDevice(data) || !detail(data) || !isRecord(data.specifications)) return false
  const pattern = data.specifications.cfa_pattern
  return (pattern === undefined || (data.equipment_type === 'camera' && patterns.some(p => p === pattern)))
    && typeof data.type_change_allowed === 'boolean' && Array.isArray(data.usage_summary)
    && data.usage_summary.every(named)
}

export function parseDeviceDetail(data: unknown) {
  if (!isDetail(data)) throw new TypeError('Invalid device detail')
  return data
}

function counts(data: unknown): data is Record<string, number> {
  return isRecord(data) && Object.values(data).every(count)
}

export function parseUsage(data: unknown): Usage {
  if (!isRecord(data) || !counts(data.counts) || !cursor(data.next_cursor)
    || !Array.isArray(data.items) || !data.items.every(item => named(item) && (item.relation === 'equipment_setup' || item.relation === 'asset')))
    throw new TypeError('Invalid usage')
  return { counts: data.counts, next_cursor: data.next_cursor, items: data.items }
}

export function parseImpact(data: unknown): Impact {
  if (!isRecord(data) || !isId(data.id) || !count(data.row_version) || !data.row_version
    || !counts(data.counts) || !Array.isArray(data.blockers) || !data.blockers.every(code => typeof code === 'string'))
    throw new TypeError('Invalid deletion impact')
  const result = { id: data.id, row_version: data.row_version, counts: data.counts, blockers: data.blockers }
  if (data.allowed === true && !data.blockers.length && typeof data.confirmation === 'string' && data.confirmation.trim())
    return { ...result, allowed: true, confirmation: data.confirmation }
  if (data.allowed === false && data.blockers.length && !('confirmation' in data))
    return { ...result, allowed: false }
  throw new TypeError('Invalid deletion confirmation')
}
