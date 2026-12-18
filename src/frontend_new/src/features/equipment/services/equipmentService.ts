import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'
import { specifications, units, type DeviceKind } from '../model/deviceSpecifications'
import { changedFields } from '../model/equipmentChanges'
import type { Device, DeviceDetail, DeviceInput, ListQuery } from '../model/types'
import { isId, isNamedRecord, parsePage } from '../schemas/equipmentSchema'
import { deletionImpact, listPath, remove } from './equipmentRequests'

const base = '/equipment'
const path = (id: string) => base + '/' + encodeURIComponent(id)

function assertDevice(data: unknown): asserts data is Device {
  if (!isNamedRecord(data) || typeof data.product_name !== 'string'
    || typeof data.equipment_type !== 'string' || !Object.hasOwn(specifications, data.equipment_type)) {
    throw new TypeError('Invalid device')
  }
  for (const field of specifications[data.equipment_type as DeviceKind]) {
    const value = data[field]
    if (value == null) continue
    const valid = field === 'sensor_color' ? value === 'color' || value === 'mono'
      : Object.hasOwn(units, field) ? Number.isFinite(value) : typeof value === 'string'
    if (!valid) throw new TypeError('Invalid device specification')
  }
}

export function parseDevice(data: unknown) {
  assertDevice(data)
  return data
}

function parseDetail(data: unknown): DeviceDetail {
  const device = parseDevice(data)
  if (!isRecord(data) || !Array.isArray(data.usage_summary)
    || !data.usage_summary.every(item => isRecord(item) && isId(item.train_id) && typeof item.name === 'string')) {
    throw new TypeError('Missing device usage')
  }
  return { ...device, usage_summary: data.usage_summary }
}

export function equipmentService(client: ApiClient) {
  return {
    list(query: ListQuery & { type?: DeviceKind }, signal?: AbortSignal) {
      return client.json(listPath(base, query), { signal, parse: data => parsePage(data, parseDevice) })
    },
    async findByName(name: string, signal?: AbortSignal) {
      const query = new URLSearchParams({ exact_name: name })
      const page = await client.json(base + '?' + query, {
        cache: 'no-store', signal, parse: data => parsePage(data, parseDevice),
      })
      const match = page.items[0]
      if (!match) return
      return client.json(path(match.id), { cache: 'no-store', signal, parse: parseDetail })
    },
    detail(id: string, signal?: AbortSignal) {
      return client.json(path(id), { cache: 'no-store', signal, parse: parseDetail })
    },
    create(kind: DeviceKind, input: DeviceInput, signal?: AbortSignal) {
      return client.json(base, { method: 'POST', body: { ...input, equipment_type: kind }, signal, parse: parseDetail })
    },
    async update(original: DeviceDetail, draft: DeviceInput, signal?: AbortSignal) {
      const changes = changedFields<DeviceInput>(draft, original)
      if (!Object.keys(changes).length) return original
      return client.json(path(original.id), {
        method: 'PATCH', body: { ...changes, expected_version: original.row_version }, signal, parse: parseDetail,
      })
    },
    impact: (id: string, signal?: AbortSignal) => deletionImpact(client, path(id), signal),
    delete: (id: string, token: string, signal?: AbortSignal) => remove(client, path(id), token, signal),
  }
}
