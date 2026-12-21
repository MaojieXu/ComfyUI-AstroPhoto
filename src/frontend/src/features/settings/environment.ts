import { isRecord } from '@/api/errors'
import { previewFactors } from '@/runtime/services/runtimeStatus'
import { formatSize } from '@/shared/formatSize'

export const path = '/settings/environment'
export const performanceKeys = ['conversion_workers', 'conversion_memory_bytes', 'max_decoded_bytes'] as const
export const previewKeys = ['hover_delay_ms', 'preview_compute_factor', 'cache_bytes'] as const
const assetPreviewKeys = ['max_edge'] as const
const numeric = [...performanceKeys, ...previewKeys, ...assetPreviewKeys] as const
type Numeric = typeof numeric[number]
const allKeys = [...numeric, 'hover_enabled', 'node_auto_preview', 'data_home', 'mcp_port'] as const
export const keys = [...performanceKeys, ...previewKeys, 'hover_enabled', 'node_auto_preview', 'data_home', 'mcp_port'] as const
export type Key = typeof keys[number]
export type Values = Record<Numeric, number> & {
  hover_enabled: boolean
  node_auto_preview: boolean
  data_home: string
  mcp_port: number
}

function validValues(v: unknown): v is Values {
  return isRecord(v) && typeof v.hover_enabled === 'boolean' && typeof v.node_auto_preview === 'boolean' && typeof v.data_home === 'string'
    && typeof v.mcp_port === 'number' && numeric.every(k => Number.isSafeInteger(v[k]))
    && previewFactors.some(factor => factor === v.preview_compute_factor)
}

function validChoices(v: unknown): v is Record<Numeric, number[]> {
  return isRecord(v) && numeric.every(k => Array.isArray(v[k]) && v[k].every(Number.isSafeInteger))
}

export function parseSettings(raw: unknown) {
  if (!isRecord(raw)) throw new TypeError('Expected environment')
  const { revision, values, defaults, effective, choices, sources, restart_required, pixel_limit } = raw
  if (typeof revision !== 'number' || !validValues(values) || !validValues(defaults) || !validValues(effective)
    || !validChoices(choices) || !isRecord(sources) || !allKeys.every(k => typeof sources[k] === 'string')
    || !Array.isArray(restart_required) || typeof pixel_limit !== 'number') throw new TypeError('Invalid settings')
  return { revision, values, defaults, effective, choices, sources, restart_required, pixel_limit }
}

export function parseDetails(raw: unknown) {
  if (!isRecord(raw) || !isRecord(raw.storage)) throw new TypeError('Invalid environment')
  return { ...parseSettings(raw), storage: raw.storage }
}

export function optionName(key: Numeric, value: number) {
  if (key.endsWith('_bytes')) return formatSize(value)
  if (key === 'preview_compute_factor') return value === 1 ? '1' : '1/' + value
  if (key === 'hover_delay_ms') return value + ' ms'
  return String(value)
}
