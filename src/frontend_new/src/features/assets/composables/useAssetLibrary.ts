import { computed, ref, watch, type Ref } from 'vue'
import type { AssetSummary, Owner, Sync } from '../model/types'
import { assetService } from '../services/assetService'
import { useAssetBrowse } from './useAssetBrowse'
import { useAssetDetail } from './useAssetDetail'
import { useAssetEdit } from './useAssetEdit'
import { useAssetSelection } from './useAssetSelection'

export function useAssetLibrary(owner: Owner, sync: Sync, active: Ref<boolean>, browseMedia = true) {
  const browse = useAssetBrowse(owner, sync, active, browseMedia)
  const details = useAssetDetail(owner, sync, active)
  const { selectedId, selectedMatch, currentDetail } = details
  const selectedInstance = ref<string>()
  const editor = useAssetEdit(owner, sync, active, selectedInstance, details)
  const browsing = computed(() => active.value && selectedId.value === undefined)
  const selection = useAssetSelection(owner, browse, browsing, open)
  const instance = ref(owner.state.value.snapshot?.storage?.instance_id)
  const frameBusyId = ref<number>()

  function open(asset: Pick<AssetSummary, 'id' | 'match'>) {
    editor.clearEdit()
    selectedInstance.value = owner.availableStorageTarget('assets')?.instanceId
    selectedMatch.value = asset.match
    selectedId.value = asset.id
  }

  function back() {
    editor.clearEdit()
    selectedInstance.value = undefined
    selectedMatch.value = null
    selectedId.value = undefined
  }

  watch(() => owner.state.value.snapshot?.storage?.instance_id, current => {
    if (!current || current === instance.value) return
    instance.value = current
    if (selectedInstance.value && current !== selectedInstance.value) back()
    selection.resetSelection()
    browse.clearSearch()
  }, { flush: 'sync' })

  async function setExcluded(fileId: number, excluded: boolean) {
    const current = currentDetail.value
    const target = owner.availableStorageTarget('asset_frame_exclusion')
    if (!target || !current || frameBusyId.value !== undefined) return
    frameBusyId.value = fileId
    try {
      const result = await assetService(owner.client, target).setExcluded(current.id, fileId, current.row_version, excluded)
      if (owner.availableStorageTarget('asset_frame_exclusion') !== target) return
      sync.invalidateScope('library')
      return result
    } catch (error) {
      if (owner.availableStorageTarget('asset_frame_exclusion') === target && currentDetail.value?.id === current.id)
        editor.saveError.value = error
    } finally {
      frameBusyId.value = undefined
    }
  }

  return { ...browse, ...details, ...editor, selection, instance, frameBusyId, setExcluded, open, back }
}
