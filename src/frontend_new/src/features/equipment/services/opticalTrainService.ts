import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'
import { changedFields } from '../model/equipmentChanges'
import type { ListQuery, Train, TrainDetail, TrainInput } from '../model/types'
import { isId, isNamedRecord, parsePage } from '../schemas/equipmentSchema'
import { deletionImpact, listPath, remove } from './equipmentRequests'
import { parseDevice } from './equipmentService'

const base = '/optical-trains'
const path = (id: string) => base + '/' + encodeURIComponent(id)

function namesMatch(names: unknown, count: number) {
  return Array.isArray(names) && names.length === count && names.every(name => typeof name === 'string')
}

function assertTrain(data: unknown): asserts data is Train {
  if (!isNamedRecord(data)
    || ![data.camera_id, data.primary_optics_id, data.accessory_id].every(id => id === null || isId(id))
    || !Array.isArray(data.filter_ids) || !data.filter_ids.every(isId)
    || !Array.isArray(data.other_ids) || !data.other_ids.every(isId)
    || !isRecord(data.summary)) throw new TypeError('Invalid optical train')
  const { camera, primary_optics, accessories, filters, others } = data.summary
  // Summary labels and IDs must refer to the same ordered members.
  if ((data.camera_id === null ? camera !== null : typeof camera !== 'string')
    || (data.primary_optics_id === null ? primary_optics !== null : typeof primary_optics !== 'string')
    || !namesMatch(accessories, data.accessory_id === null ? 0 : 1)
    || !namesMatch(filters, data.filter_ids.length) || !namesMatch(others, data.other_ids.length))
    throw new TypeError('Mismatched optical train members')
}

function parseTrain(data: unknown) {
  assertTrain(data)
  return data
}

function parseDetail(data: unknown): TrainDetail {
  const train = parseTrain(data)
  if (!isRecord(data) || !Array.isArray(data.components) || typeof data.has_capture_references !== 'boolean') {
    throw new TypeError('Missing optical train details')
  }
  return { ...train, components: data.components.map(parseDevice), has_capture_references: data.has_capture_references }
}

export function opticalTrainService(client: ApiClient) {
  return {
    list(query: ListQuery, signal?: AbortSignal) {
      return client.json(listPath(base, query), { signal, parse: data => parsePage(data, parseTrain) })
    },
    detail(id: string, signal?: AbortSignal) {
      return client.json(path(id), { signal, parse: parseDetail })
    },
    create(input: TrainInput, signal?: AbortSignal) {
      return client.json(base, { method: 'POST', body: input, signal, parse: parseDetail })
    },
    async update(original: TrainDetail, draft: TrainInput, signal?: AbortSignal) {
      const changes = changedFields<TrainInput>(draft, original)
      if (!Object.keys(changes).length) return original
      return client.json(path(original.id), {
        method: 'PATCH', body: { ...changes, expected_version: original.row_version }, signal, parse: parseDetail,
      })
    },
    impact: (id: string, signal?: AbortSignal) => deletionImpact(client, path(id), signal),
    delete: (id: string, token: string, signal?: AbortSignal) => remove(client, path(id), token, signal),
  }
}
