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

export interface RuntimeStatus {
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
