import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'

function parseStatus(data: unknown) {
  if (!isRecord(data) || !isRecord(data.extension) || data.extension.id !== 'ComfyUI_AstroPhoto'
    || data.api_version !== 'v1' || (data.status !== 'ok' && data.status !== 'degraded')) {
    throw new TypeError('Invalid AstroPhoto status response')
  }
  return data.status
}

export function fetchStatus(client: ApiClient, signal?: AbortSignal) {
  return client.json('/status', { cache: 'no-store', signal, parse: parseStatus })
}
