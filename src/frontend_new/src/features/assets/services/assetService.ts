import type { ApiClient } from '@/api/client'
import type { StorageTarget } from '../model/types'
import { parseAssetDetail, parseAssetPage, parseFilePage, parseReferencePage, parseSourcePage } from '../schemas/assetSchema'
import { parseAssetSetup } from '../schemas/assetSetupSchema'
import type { AssetDetail, AssetFilters, AssetPage, AssetRelation, FilePage, ReferencePage, SourcePage } from '../model/types'

const base = '/assets'
const path = (id: number) => base + '/' + encodeURIComponent(id)

export function assetQueryPath(filters: AssetFilters) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === '') continue
    params.set(key, Array.isArray(value) ? value.join(',') : String(value))
  }
  return params.size ? base + '?' + params : base
}

export function assetService(client: ApiClient, target: StorageTarget) {
  return {
    setup(id: number, signal: AbortSignal) {
      return client.json('/equipment-setups/' + encodeURIComponent(id), { target, signal, parse: value => parseAssetSetup(value, id) })
    },
    list(query: AssetFilters, signal?: AbortSignal): Promise<AssetPage> {
      return client.json(assetQueryPath(query), { target, signal, parse: parseAssetPage })
    },
    detail(id: number, signal?: AbortSignal): Promise<AssetDetail> {
      return client.json(path(id), { target, signal, parse: value => parseAssetDetail(value, id) })
    },
    files(id: number, version: number, query: { after?: string; start_position?: number; limit?: number } = {}, signal?: AbortSignal): Promise<FilePage> {
      const params = new URLSearchParams({ expected_version: String(version) })
      for (const [key, value] of Object.entries(query)) if (value !== undefined) params.set(key, String(value))
      return client.json(path(id) + '/files?' + params, { target, signal, parse: value => parseFilePage(value, id, version) })
    },
    references(id: number, relation: AssetRelation, signal?: AbortSignal, after?: string): Promise<ReferencePage> {
      const params = new URLSearchParams({ relation })
      if (after) params.set('after', after)
      return client.json(path(id) + '/references?' + params, { target, signal, parse: value => parseReferencePage(value, id, relation) })
    },
    provenance(id: number, signal?: AbortSignal, after?: string): Promise<SourcePage> {
      return client.json(path(id) + '/provenance' + (after ? '?after=' + encodeURIComponent(after) : ''), { target, signal, parse: value => parseSourcePage(value, id) })
    },
    update(id: number, expectedVersion: number, changes: Record<string, unknown>, signal?: AbortSignal): Promise<AssetDetail> {
      return client.json(path(id), {
        target, signal, method: 'PATCH', body: { ...changes, expected_version: expectedVersion },
        parse: value => parseAssetDetail(value, id),
      })
    },
    setExcluded(id: number, fileId: number, expectedVersion: number, excluded: boolean, signal?: AbortSignal) {
      return client.json(path(id) + '/files/' + encodeURIComponent(fileId), {
        target, signal, method: 'PATCH', body: { expected_version: expectedVersion, excluded },
        parse(value) {
          if (!value || typeof value !== 'object') throw new TypeError('Invalid frame update')
          const result = value as Record<string, unknown>
          if (result.asset_id !== id || result.file_id !== fileId || !Number.isSafeInteger(result.row_version)
            || result.excluded !== excluded || !Number.isSafeInteger(result.excluded_count)) throw new TypeError('Invalid frame update')
          return result as { asset_id: number; file_id: number; row_version: number; excluded: boolean; excluded_count: number }
        },
      })
    },
  }
}
