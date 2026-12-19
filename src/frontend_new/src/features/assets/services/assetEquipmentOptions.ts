import type { ApiClient } from '@/api/client'
import type { StorageTarget } from '../model/types'

export interface EquipmentOption {
  id: number
  name: string
  product_name: string
  status: 'active' | 'inactive'
}

export interface SetupOption {
  id: number
  name: string
  status: 'active' | 'inactive'
  summary: { camera: string; primary_optics: string | null; accessories: string[]; filters: string[]; others: string[] }
}

export interface EquipmentOptions {
  cameras: EquipmentOption[]
  optics: EquipmentOption[]
  filters: EquipmentOption[]
}

function page<T>(value: unknown, parse: (item: unknown) => T) {
  if (!value || typeof value !== 'object') throw new TypeError('Invalid equipment option page')
  const data = value as Record<string, unknown>
  if (!Array.isArray(data.items) || typeof data.total !== 'number' || !Number.isSafeInteger(data.total)
    || !(data.next_cursor === null || typeof data.next_cursor === 'string'))
    throw new TypeError('Invalid equipment option page')
  return { items: data.items.map(parse), total: data.total as number, next_cursor: data.next_cursor as string | null }
}

function equipment(value: unknown): EquipmentOption {
  if (!value || typeof value !== 'object') throw new TypeError('Invalid equipment option')
  const data = value as Record<string, unknown>
  if (typeof data.id !== 'number' || !Number.isSafeInteger(data.id) || typeof data.name !== 'string' || typeof data.product_name !== 'string'
    || (data.status !== 'active' && data.status !== 'inactive')) throw new TypeError('Invalid equipment option')
  return data as unknown as EquipmentOption
}

function setup(value: unknown): SetupOption {
  if (!value || typeof value !== 'object') throw new TypeError('Invalid setup option')
  const data = value as Record<string, unknown>
  if (typeof data.id !== 'number' || !Number.isSafeInteger(data.id) || typeof data.name !== 'string' || (data.status !== 'active' && data.status !== 'inactive')
    || !data.summary || typeof data.summary !== 'object') throw new TypeError('Invalid setup option')
  return data as unknown as SetupOption
}

async function allOptions<T>(client: ApiClient, target: StorageTarget, signal: AbortSignal, path: string, parse: (value: unknown) => T) {
  const result: T[] = []
  const visited = new Set<string>()
  let after: string | null = null
  do {
    const url: string = after ? path + '&after=' + encodeURIComponent(after) : path
    const data = page(await client.json(url, { target, signal }), parse)
    result.push(...data.items)
    after = data.next_cursor
    if (after && visited.has(after)) throw new TypeError('Repeated equipment cursor')
    if (after) visited.add(after)
  } while (after)
  return result
}

export async function readAssetEquipmentOptions(client: ApiClient, target: StorageTarget, signal: AbortSignal): Promise<EquipmentOptions> {
  const [cameras, optics, filters] = await Promise.all((['camera', 'primary_optics', 'filter'] as const).map(async type => {
    return allOptions(client, target, signal, `/equipment?type=${type}&status=all&limit=200`, equipment)
  }))
  return { cameras, optics, filters }
}

export async function readAssetSetupOptions(client: ApiClient, target: StorageTarget, signal: AbortSignal): Promise<SetupOption[]> {
  return allOptions(client, target, signal, '/equipment-setups?status=all&limit=200', setup)
}
