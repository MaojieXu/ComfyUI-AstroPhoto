import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'

const runtimeStates = ['starting', 'ready', 'degraded', 'stopping'] as const
const inactiveStorageStates = ['opening', 'unavailable', 'closing', 'closed'] as const
export const mcpStates = ['stopped', 'starting', 'running', 'failed', 'stopping'] as const

type StorageStatus = { reason_code?: string | null } & (
  | { status: 'ready'; instance_id: string }
  | { status: typeof inactiveStorageStates[number]; instance_id: null }
)

type Capability = { available: boolean; reason_code?: string | null }

export const previewFactors = [1, 2, 4, 8, 16, 32] as const
export type PreviewComputeFactor = typeof previewFactors[number]

export interface PreviewPreferences {
  revision: number
  node_auto_preview: boolean
  hover_enabled: boolean
  hover_delay_ms: number
  preview_compute_factor: number
  max_edge: number
}

function isPreviewComputeFactor(value: unknown): value is PreviewComputeFactor {
  return previewFactors.some(factor => factor === value)
}

function parsePreview(value: unknown): PreviewPreferences {
  if (!isRecord(value) || typeof value.revision !== 'number' || typeof value.hover_enabled !== 'boolean'
    || typeof value.node_auto_preview !== 'boolean'
    || typeof value.hover_delay_ms !== 'number' || !isPreviewComputeFactor(value.preview_compute_factor)
    || typeof value.max_edge !== 'number') throw new TypeError('Invalid preview preferences')
  return {
    revision: value.revision,
    hover_enabled: value.hover_enabled,
    node_auto_preview: value.node_auto_preview,
    hover_delay_ms: value.hover_delay_ms,
    preview_compute_factor: value.preview_compute_factor,
    max_edge: value.max_edge,
  }
}

export interface RuntimeStatus {
  preview?: PreviewPreferences
  status: typeof runtimeStates[number]
  runtime_id: string
  storage: StorageStatus
  mcp: { status: typeof mcpStates[number]; reason_code?: string | null }
  capabilities: Partial<Record<string, Capability>>
}

function isIdentity(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0
}

function reason(value: Record<string, unknown>) {
  if (value.reason_code === undefined) return {}
  if (value.reason_code !== null && typeof value.reason_code !== 'string') throw new TypeError('Invalid reason_code')
  return { reason_code: value.reason_code }
}

function parseStorage(value: unknown): StorageStatus {
  if (isRecord(value)) {
    if (value.status === 'ready' && isIdentity(value.instance_id))
      return { status: 'ready', instance_id: value.instance_id, ...reason(value) }
    const status = inactiveStorageStates.find(state => state === value.status)
    if (status && value.instance_id === null)
      return { status, instance_id: null, ...reason(value) }
  }
  throw new TypeError('Invalid storage status or instance_id')
}

function parseCapability(value: unknown): Capability {
  if (!isRecord(value) || typeof value.available !== 'boolean')
    throw new TypeError('Invalid capability')
  return { available: value.available, ...reason(value) }
}

export function parseRuntimeStatus(data: unknown): RuntimeStatus {
  if (!isRecord(data) || !isIdentity(data.runtime_id)) throw new TypeError('Invalid runtime_id')
  const status = runtimeStates.find(state => state === data.status)
  if (!status) throw new TypeError('Invalid runtime status')
  const { mcp, capabilities } = data
  if (!isRecord(mcp)) throw new TypeError('Missing MCP summary')
  const mcpStatus = mcpStates.find(state => state === mcp.status)
  if (!mcpStatus) throw new TypeError('Invalid MCP status')
  if (!isRecord(capabilities)) throw new TypeError('Invalid capabilities')
  return {
    status,
    ...(data.preview === undefined ? {} : { preview: parsePreview(data.preview) }),
    runtime_id: data.runtime_id,
    storage: parseStorage(data.storage),
    mcp: { status: mcpStatus, ...reason(mcp) },
    capabilities: Object.fromEntries(
      Object.entries(capabilities).map(([key, value]) => [key, parseCapability(value)]),
    ),
  }
}

export function fetchRuntimeStatus(client: ApiClient, signal?: AbortSignal) {
  return client.json('/status', { cache: 'no-store', signal, parse: parseRuntimeStatus })
}
