import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'
import type { RequestTarget } from '@/api/types'
import { mcpStates, parseRuntimeStatus } from '@/runtime/services/runtimeStatus'

type RuntimeTarget = Extract<RequestTarget, { scope: 'runtime' }>

function activity(value: unknown) {
  if (!isRecord(value) || typeof value.active !== 'boolean'
    || (value.name !== null && (typeof value.name !== 'string' || !value.name.trim()))
    || typeof value.last_seen !== 'string' || !Number.isFinite(Date.parse(value.last_seen)))
    throw new TypeError('Invalid MCP client activity')
  return { name: value.name, active: value.active, last_seen: value.last_seen }
}

function address(value: unknown) {
  // Match the raw listener URL: URL normalization drops an explicit HTTP port 80.
  const match = typeof value === 'string' && value.trim() === value
    && /^http:\/\/127\.0\.0\.1:([1-9][0-9]{0,4})\/mcp$/.exec(value)
  if (!match || Number(match[1]) > 65535) throw new TypeError('Invalid MCP listener URL')
  return match[0]
}

export function parseMcpDetails(value: unknown) {
  if (!isRecord(value) || value.transport !== 'streamable_http' || !Array.isArray(value.recent_clients))
    throw new TypeError('Invalid MCP transport or recent_clients')
  const status = mcpStates.find(state => state === value.status)
  if (!status) throw new TypeError('Invalid MCP listener status')
  const { error, recent_clients, url } = value
  if (status === 'running' && error === null)
    return { status, url: address(url), recent_clients: recent_clients.map(activity), error } as const
  if (url !== null || recent_clients.length) throw new TypeError('Inactive listener published connection data')
  if (status === 'failed') {
    if (!isRecord(error) || typeof error.code !== 'string' || !/^[A-Z][A-Z0-9_]*$/.test(error.code))
      throw new TypeError('Invalid listener error')
    const port = error.port
    if (port != null && (typeof port !== 'number' || !Number.isInteger(port) || port < 1 || port > 65535))
      throw new TypeError('Invalid listener port')
    const fields = error.code === 'INVALID_CONFIG' && Array.isArray(error.fields)
      ? error.fields.filter((key: unknown) => key === 'port' || key === 'graceful_shutdown_seconds')
      : []
    return { status, url, recent_clients: [], error: { code: error.code, port, fields } } as const
  }
  if (error !== null || status === 'running') throw new TypeError('Unexpected listener error')
  return { status, url, recent_clients: [], error } as const
}

export function readMcpDetails(client: ApiClient, target: RuntimeTarget, signal: AbortSignal) {
  return client.json('/mcp', { target, signal, cache: 'no-store', parse: parseMcpDetails })
}

export function retryMcp(client: ApiClient, target: RuntimeTarget) {
  return client.json('/mcp/retry', {
    method: 'POST', body: {}, target,
    parse(value) {
      const summary = parseRuntimeStatus(value)
      if (summary.runtime_id !== target.runtimeId) throw new TypeError('MCP retry returned another runtime')
      return summary
    },
  })
}
