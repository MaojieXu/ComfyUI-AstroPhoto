import { computed, onScopeDispose, shallowReactive, watch, type Ref } from 'vue'
import type { AssetSummary, FilePage, Owner, StorageTarget } from '../model/types'
import { assetService } from '../services/assetService'
import type { useAssetLibrary } from './useAssetLibrary'

interface Branch {
  id: number
  version: number
  target: StorageTarget
  page?: FilePage
  request?: AbortController
  failed?: boolean
}

export function useSequenceBranches<K extends string | number>(
  owner: Owner, library: ReturnType<typeof useAssetLibrary>, expanded: Ref<Map<K, AssetSummary>>,
) {
  const branches = shallowReactive(new Map<K, Branch>())

  async function load(key: K) {
    const branch = branches.get(key)
    if (!branch || branch.request || branch.page?.next_cursor === null) return
    const request = new AbortController()
    const after = branch.page?.next_cursor ?? undefined
    branches.set(key, { ...branch, request, failed: false })
    try {
      const page = await assetService(owner.client, branch.target).files(branch.id, branch.version, { limit: 100, after }, request.signal)
      if (request.signal.aborted || owner.availableStorageTarget('assets') !== branch.target) return
      if (after && page.next_cursor === after) throw new Error('Repeated file cursor')
      branches.set(key, { ...branch, failed: false, page: { ...page, items: [...(branch.page?.items ?? []), ...page.items] } })
    } catch {
      if (!request.signal.aborted) branches.set(key, { ...branch, failed: true })
    }
  }

  watch([() => owner.availableStorageTarget('assets'), expanded], ([target, items]) => {
    for (const [key, branch] of branches) {
      if (branch.target === target && branch.version === items.get(key)?.row_version) continue
      branch.request?.abort()
      branches.delete(key)
    }
    if (!target) return
    for (const [key, asset] of items) {
      if (branches.has(key)) continue
      branches.set(key, { id: asset.id, version: asset.row_version, target })
      void load(key)
    }
  }, { immediate: true })
  onScopeDispose(() => {
    for (const branch of branches.values()) branch.request?.abort()
    branches.clear()
  })

  function open(key: K, fileId: number) {
    const asset = expanded.value.get(key)
    const file = branches.get(key)?.page?.items.find(item => item.file_id === fileId)
    if (!file || !asset) return
    const { file_id, position, name, stored_filename } = file
    library.open({ ...asset, match: { file_id, position, name, stored_filename } })
  }
  return { branches, load, open }
}

export function useSequenceTree(owner: Owner, library: ReturnType<typeof useAssetLibrary>, visible: Ref<boolean>) {
  const items = computed(() => {
    const state = library.sections.get('sequence')?.value
    const keys = new Set(library.expanded.value)
    const assets = visible.value && keys.has('sequence') && state?.phase === 'ready'
      ? state.data.items.filter(asset => keys.has('asset-' + asset.id)) : []
    return new Map(assets.map(asset => [asset.id, asset]))
  })
  const tree = useSequenceBranches(owner, library, items)
  return { ...tree, open: (asset: AssetSummary, fileId: number) => tree.open(asset.id, fileId) }
}
