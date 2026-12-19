import { onScopeDispose, shallowReactive, watch, type Ref } from 'vue'
import type { AssetSummary, FilePage, Owner, StorageTarget } from '../model/types'
import { assetService } from '../services/assetService'
import type { useAssetLibrary } from './useAssetLibrary'

interface Branch {
  version: number
  target: StorageTarget
  page?: FilePage
  request?: AbortController
  failed?: boolean
}

export function useSequenceTree(owner: Owner, library: ReturnType<typeof useAssetLibrary>, visible: Ref<boolean>) {
  const branches = shallowReactive(new Map<number, Branch>())

  async function load(id: number) {
    const branch = branches.get(id)
    if (!branch || branch.request || branch.page?.next_cursor === null) return
    const request = new AbortController()
    const after = branch.page?.next_cursor ?? undefined
    branches.set(id, { ...branch, request, failed: false })
    try {
      const page = await assetService(owner.client, branch.target).files(id, branch.version, { limit: 100, after }, request.signal)
      if (request.signal.aborted || owner.availableStorageTarget('assets') !== branch.target) return
      if (after && page.next_cursor === after) throw new Error('Repeated file cursor')
      branches.set(id, { ...branch, failed: false, page: { ...page, items: [...(branch.page?.items ?? []), ...page.items] } })
    } catch {
      if (!request.signal.aborted) branches.set(id, { ...branch, failed: true })
    }
  }

  watch(() => {
    const target = owner.availableStorageTarget('assets')
    const state = library.sections.get('sequence')?.value
    const keys = new Set(library.expanded.value)
    const items = visible.value && keys.has('sequence') && state?.phase === 'ready'
      ? state.data.items.filter(asset => keys.has('asset-' + asset.id)) : []
    return { target, items }
  }, ({ target, items }) => {
    const versions = new Map(items.map(asset => [asset.id, asset.row_version]))
    for (const [id, branch] of branches) {
      if (branch.target === target && branch.version === versions.get(id)) continue
      branch.request?.abort()
      branches.delete(id)
    }
    if (!target) return
    for (const asset of items) {
      if (branches.has(asset.id)) continue
      branches.set(asset.id, { version: asset.row_version, target })
      void load(asset.id)
    }
  }, { immediate: true })
  onScopeDispose(() => {
    for (const branch of branches.values()) branch.request?.abort()
    branches.clear()
  })

  function open(asset: AssetSummary, fileId: number) {
    const file = branches.get(asset.id)?.page?.items.find(item => item.file_id === fileId)
    if (!file) return
    const { file_id, position, name, stored_filename } = file
    library.open({ ...asset, match: { file_id, position, name, stored_filename } })
  }
  return { branches, load, open }
}
