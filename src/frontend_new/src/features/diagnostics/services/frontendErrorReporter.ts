import type { ApiError } from '@/api/errors'
import { send } from '@/api/transport'
import type { Transport } from '@/api/types'

const operations = new Set([
  '/status', '/storage', '/storage/lifecycle', '/storage/open', '/storage/operations',
  '/library/assets', '/library/import-groups', '/catalog/projects', '/equipment', '/previews/settings', '/mcp',
])

export function createFailureReporter(transport: Transport) {
  const lastSent = new Map<string, number>()
  return async (path: string, error: ApiError, timeoutMs: number | null) => {
    const route = path.split('?', 1)[0]
    // Only the collection name is accepted by the host. Never send record IDs.
    const deviceRoute = /^\/equipment\/[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}(?:\/deletion-impact)?$/
    const operation = deviceRoute.test(route) ? '/equipment' : operations.has(route) ? route : undefined
    const kind = error.kind === 'network' || error.kind === 'timeout' ? 'network_error' : 'response_decode_error'
    const key = `${error.kind}:${error.code}:${operation ?? ''}`
    const now = Date.now()
    const previous = lastSent.get(key)
    if (previous !== undefined && now - previous < 5000) return
    lastSent.set(key, now)

    const body = {
      kind, area: 'app', operation,
      request_id: error.requestId?.match(/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/)?.[0],
      http_status: error.status !== undefined && error.status >= 200 && error.status < 300 ? error.status : undefined,
      failure_detail: error.kind === 'timeout' ? 'timeout'
        : error.kind === 'schema' ? 'invalid_schema'
        : error.code === 'json' ? 'invalid_json' : undefined,
      timeout_ms: error.kind === 'timeout' && timeoutMs !== null && timeoutMs <= 120000 ? timeoutMs : undefined,
    }
    // Bypass the reporting client so failed reports cannot trigger more reports.
    await send(transport, '/diagnostics/frontend-errors', {
      method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }, {}, async response => { await response.text() })
  }
}
