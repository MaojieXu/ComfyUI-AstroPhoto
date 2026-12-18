import type { ApiClient } from '@/api/client'
import type { ListQuery } from '../model/types'
import type { DeviceKind } from '../model/deviceSpecifications'
import { parseImpact } from '../schemas/equipmentSchema'

export function listPath(base: string, query: ListQuery & { type?: DeviceKind }) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  return params.size ? base + '?' + params : base
}

export function deletionImpact(client: ApiClient, path: string, signal?: AbortSignal) {
  return client.json(path + '/deletion-impact', { parse: parseImpact, signal })
}

export async function remove(client: ApiClient, path: string, token: string, signal?: AbortSignal) {
  await client.json(path, { method: 'DELETE', body: { token }, signal })
}
