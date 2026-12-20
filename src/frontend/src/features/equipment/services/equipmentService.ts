import type { ApiClient } from '@/api/client'
import type { DeviceInput, ListQuery, Status, StorageTarget } from '../model/types'
import type { DeviceKind } from '../model/equipmentFields'
import { parseDevice, parseDeviceDetail, parsePage } from '../schemas/equipmentSchema'
import { equipmentActions, forId, listPath } from './equipmentRequests'

const base = '/equipment'
const path = (id: number) => base + '/' + encodeURIComponent(id)

export function equipmentService(client: ApiClient, target: StorageTarget) {
  return {
    ...equipmentActions(client, target, path),
    list(query: ListQuery & { type?: DeviceKind }, signal?: AbortSignal) {
      return client.json(listPath(base, query), { target, signal, parse: data => parsePage(data, parseDevice) })
    },
    detail(id: number, signal?: AbortSignal) {
      return client.json(path(id), { target, signal, parse: forId(id, parseDeviceDetail) })
    },
    create(input: DeviceInput, signal?: AbortSignal) {
      return client.json(base, { target, signal, method: 'POST', body: input, parse: parseDeviceDetail })
    },
    update(id: number, version: number, changes: Partial<DeviceInput> & { status?: Status }, signal?: AbortSignal) {
      return client.json(path(id), {
        target, signal, method: 'PATCH', body: { ...changes, expected_version: version }, parse: forId(id, parseDeviceDetail),
      })
    },
  }
}
