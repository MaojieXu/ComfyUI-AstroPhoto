import { isRecord } from '@/api/errors'
import type { NamedRecord, Page } from '../model/types'

export function parsePage<T>(data: unknown, parse: (item: unknown) => T): Page<T> {
  if (!isRecord(data) || !Array.isArray(data.items)
    || typeof data.total !== 'number' || !Number.isSafeInteger(data.total) || data.total < 0
    || !(data.next === null || (typeof data.next === 'string' && data.next))) {
    throw new TypeError('Invalid equipment page')
  }
  return { items: data.items.map(parse), total: data.total, next: data.next }
}

export function isId(value: unknown): value is string {
  return typeof value === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(value)
}

export function isNamedRecord(value: unknown): value is NamedRecord & Record<string, unknown> {
  return isRecord(value) && isId(value.id) && typeof value.name === 'string'
    && (typeof value.notes === 'string' || value.notes === null)
    && typeof value.row_version === 'number' && Number.isSafeInteger(value.row_version) && value.row_version > 0
}

export function parseImpact(value: unknown) {
  if (!isRecord(value) || typeof value.token !== 'string' || !/^[a-f0-9]{64}$/.test(value.token)
    || !isRecord(value.references)) throw new TypeError('Invalid deletion impact')
  const { trains, assets, attributes } = value.references
  if (!Array.isArray(trains) || !Array.isArray(assets) || !Array.isArray(attributes)
    || !trains.every(row => isRecord(row) && typeof row.name === 'string')
    || !assets.every(isRecord) || !attributes.every(isRecord)) throw new TypeError('Invalid references')
  return { token: value.token, references: { trains, assets, attributes } }
}
