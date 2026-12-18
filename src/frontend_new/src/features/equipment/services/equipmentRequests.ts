import type { ApiClient } from '@/api/client'
import { ApiError } from '@/api/errors'
import type { ListQuery, StorageTarget } from '../model/types'
import { isId, parseImpact, parseUsage } from '../schemas/equipmentSchema'

export function listPath(base: string, query: object) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  return params.size ? base + '?' + params : base
}

export function forId<T extends { id: number }>(id: number, parse: (data: unknown) => T) {
  return (data: unknown) => {
    const result = parse(data)
    if (result.id !== id) throw new TypeError('Unexpected equipment identity')
    return result
  }
}

// A substring hit may be a product or a group member. Never adopt the first hit by position.
export async function readBack<T>(
  service: {
    list(query: ListQuery, signal: AbortSignal): Promise<{ items: { name: string; id: number }[]; next_cursor: string | null }>
    detail(id: number, signal: AbortSignal): Promise<T>
  },
  originalId: number | undefined, error: unknown, name: string, signal: AbortSignal,
) {
  const reference = error instanceof ApiError ? error.details?.resource_id : undefined
  if (reference !== undefined && (!isId(reference) || (originalId && reference !== originalId)))
    throw new TypeError('Invalid write reference')
  if (originalId) return service.detail(originalId, signal)
  if (isId(reference)) return service.detail(reference, signal)
  const page = await service.list({ exact_name: name, status: 'all' }, signal)
  if (page.items.length > 1 || page.next_cursor) throw new TypeError('Ambiguous equipment name')
  if (page.items.length) return service.detail(page.items[0].id, signal)
}

export interface UsagePageQuery {
  after?: string
  limit?: number
}

export function equipmentActions(client: ApiClient, target: StorageTarget, path: (id: number) => string) {
  return {
    usage(id: number, query: UsagePageQuery & { relation?: 'equipment_setup' }, signal?: AbortSignal) {
      return client.json(listPath(path(id) + '/usage', query), { target, signal, parse: parseUsage })
    },
    impact(id: number, signal?: AbortSignal) {
      return client.json(path(id) + '/deletion-impact', { target, signal, parse: forId(id, parseImpact) })
    },
    delete(id: number, version: number, confirmation: string, signal?: AbortSignal) {
      return client.json(path(id), {
        target, signal, method: 'DELETE', body: { expected_version: version, confirmation },
        parse(value) {
          if (value !== null) throw new TypeError('Unexpected deletion response')
          return null
        },
      })
    },
  }
}
