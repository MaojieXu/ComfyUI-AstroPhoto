import type { ApiClient } from '@/api/client'
import type { SetupInput, ListQuery, Status, StorageTarget } from '../model/types'
import { parsePage } from '../schemas/equipmentSchema'
import { parseSetup, parseSetupDetail } from '../schemas/equipmentSetupSchema'
import { equipmentActions, forId, listPath, type UsagePageQuery } from './equipmentRequests'

const base = '/equipment-setups'
const path = (id: number) => base + '/' + encodeURIComponent(id)

export function equipmentSetupService(client: ApiClient, target: StorageTarget) {
  const { usage, impact, delete: remove } = equipmentActions(client, target, path)
  return {
    impact,
    delete: remove,
    usage(id: number, { after, limit }: UsagePageQuery & { relation?: never }, signal?: AbortSignal) {
      return usage(id, { after, limit }, signal)
    },
    list(query: ListQuery, signal?: AbortSignal) {
      return client.json(listPath(base, query), { target, signal, parse: data => parsePage(data, parseSetup) })
    },
    detail(id: number, signal?: AbortSignal) {
      return client.json(path(id), { target, signal, parse: forId(id, parseSetupDetail) })
    },
    create(input: SetupInput, signal?: AbortSignal) {
      return client.json(base, { target, signal, method: 'POST', body: input, parse: parseSetupDetail })
    },
    update(id: number, version: number, changes: Partial<SetupInput> & { status?: Status }, signal?: AbortSignal) {
      return client.json(path(id), {
        target, signal, method: 'PATCH', body: { ...changes, expected_version: version }, parse: forId(id, parseSetupDetail),
      })
    },
  }
}
