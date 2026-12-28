import { isRecord } from '@/api/errors'
import { formatSize } from '@/shared/formatSize'

export const path = '/settings/environment'
export const performanceKeys = ['conversion_workers', 'conversion_memory_bytes', 'max_decoded_bytes'] as const
export const previewKeys = ['hover_delay_ms', 'cache_bytes'] as const
const assetPreviewKeys = ['max_edge'] as const
const numeric = [...performanceKeys, ...previewKeys, ...assetPreviewKeys] as const
type Numeric = typeof numeric[number]
export const resourceKeys = ['memory_limit_bytes','minimum_system_free_bytes','cpu_limit_percent'] as const
const allKeys = [...numeric, ...resourceKeys, 'automatic_reclamation', 'hover_enabled', 'node_auto_preview', 'data_home', 'mcp_port'] as const
export const preferenceKeysBySection = {
  performance: [...resourceKeys, ...performanceKeys, 'automatic_reclamation'],
  preview: [...previewKeys, 'hover_enabled', 'node_auto_preview'],
  library: ['data_home'],
  ai: ['mcp_port'],
} as const
export type PreferenceSection = keyof typeof preferenceKeysBySection
export type SettingsPageName = PreferenceSection | 'settings' | 'storage' | 'software'
export const keys = Object.values(preferenceKeysBySection).flat()
export type Key = typeof keys[number]
export type EnvironmentPreferenceInput = Record<Numeric | typeof resourceKeys[number], number> & {
  automatic_reclamation: boolean
  hover_enabled: boolean
  node_auto_preview: boolean
  data_home: string
  mcp_port: number
}

function validValues(v: unknown): v is EnvironmentPreferenceInput {
  return isRecord(v) && typeof v.hover_enabled === 'boolean' && typeof v.node_auto_preview === 'boolean' && typeof v.data_home === 'string'
    && typeof v.mcp_port === 'number' && numeric.every(k => Number.isSafeInteger(v[k]))
    && typeof v.automatic_reclamation === 'boolean' && resourceKeys.every(resourceKey => Number.isSafeInteger(v[resourceKey]))
    && Number(v.memory_limit_bytes) > 0 && Number(v.minimum_system_free_bytes) >= 0
    && Number(v.cpu_limit_percent) >= 1 && Number(v.cpu_limit_percent) <= 100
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

const dependencyStates = ['ready', 'missing', 'incompatible', 'broken'] as const
type Dependency = { name: string; status: typeof dependencyStates[number]; version?: string }

/** Allow only translatable diagnostic states. */
function validDependency(value: unknown): value is Dependency {
  return isRecord(value) && typeof value.name === 'string' && dependencyStates.some(state => state === value.status)
    && (value.version === undefined || typeof value.version === 'string')
}

/** Reject inconsistent status data before rendering database usage. */
function parseDiagnostics(value: unknown) {
  if (!isRecord(value)) throw new TypeError('Invalid storage diagnostics')
  const { database, available, version, database_bytes, media_path, dependencies, postgres_connected, zarr_connected } = value
  if (database !== 'PostgreSQL' || typeof available !== 'boolean' || (version !== undefined && typeof version !== 'string')
    || (available && !version) || (media_path !== undefined && typeof media_path !== 'string')
    || (database_bytes !== undefined && (typeof database_bytes !== 'number' || !Number.isSafeInteger(database_bytes) || database_bytes < 0))
    || postgres_connected !== available || zarr_connected !== false
    || !Array.isArray(dependencies) || !dependencies.length || !dependencies.every(validDependency)) {
    throw new TypeError('Invalid storage diagnostics')
  }
  return { database, available, version, database_bytes, media_path, dependencies }
}

/** Keep editable settings available while the host awaits a diagnostics reload. */
export function parseDetails(raw: unknown) {
  if (!isRecord(raw) || !isRecord(raw.storage)) throw new TypeError('Invalid environment')
  const port = isRecord(raw.preference_schema) ? raw.preference_schema.mcp_port : undefined
  if (!isRecord(port) || typeof port.minimum !== 'number' || typeof port.maximum !== 'number'
    || !Number.isSafeInteger(port.minimum) || !Number.isSafeInteger(port.maximum) || port.minimum > port.maximum) {
    throw new TypeError('Invalid MCP port limits')
  }
  const portLimits = { min: port.minimum, max: port.maximum }
  const diagnostics = raw.diagnostics === undefined ? undefined : parseDiagnostics(raw.diagnostics)
  return { ...parseSettings(raw), storage: raw.storage, diagnostics, portLimits }
}

export function optionName(key: Numeric, value: number) {
  if (key.endsWith('_bytes')) return formatSize(value)
  if (key === 'hover_delay_ms') return value + ' ms'
  return String(value)
}
