import type { Transport } from '@/api/types'
import type { Host } from './types'

export function comfyTransport(api: Pick<Host['api'], 'fetchApi'>): Transport {
  return (route, init) => {
    // The client owns the deadline through body consumption. Do not replay writes.
    const options = { ...init, timeoutMs: null, skipStatusRetry: true }
    return api.fetchApi(route, options)
  }
}
