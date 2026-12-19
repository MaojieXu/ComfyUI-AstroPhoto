import { computed, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'
import { mediaService } from '@/api/media/mediaService'
import type { AssetSummary, Owner } from '../model/types'
import type { useAssetBrowse } from './useAssetBrowse'

export function useAssetSelection(
  owner: Owner, browse: ReturnType<typeof useAssetBrowse>, browsing: Ref<boolean>,
  open: (asset: Pick<AssetSummary, 'id' | 'match'>) => void,
) {
  const selectingImages = ref(false)
  const selectedImages = ref<AssetSummary[]>([])
  let restoreBrowse: (() => void) | undefined
  const sequenceOperation = ref<number>()
  const resultRequest = shallowRef<AbortController>()
  const resultBusy = computed(() => !!resultRequest.value)
  const resultHint = ref(false)
  const canCopy = computed(() => !!owner.availableStorageTarget('asset_library_copy') && !!owner.availableStorageTarget('tasks'))
  const hiddenCount = computed(() => {
    const visible = new Set(browse.data('image')?.items.map(item => item.id))
    return selectedImages.value.filter(item => !visible.has(item.id)).length
  })
  const imageSource = computed(() => ({
    kind: 'images' as const,
    items: selectedImages.value.map(asset => ({ asset_id: asset.id, expected_version: asset.row_version })),
  }))

  function beginSelection() {
    restoreBrowse = browse.snapshot()
    browse.expanded.value = ['image']
    selectingImages.value = true
  }

  function toggleImageSelection(asset: AssetSummary) {
    const selected = new Map(selectedImages.value.map(item => [item.id, item]))
    if (selected.has(asset.id)) selected.delete(asset.id)
    else selected.set(asset.id, asset)
    selectedImages.value = [...selected.values()]
  }

  function finishSelection(operationId?: number) {
    if (operationId) {
      sequenceOperation.value = operationId
      resultHint.value = false
    }
    restoreBrowse?.()
    restoreBrowse = undefined
    selectingImages.value = false
    selectedImages.value = []
  }

  function resetSelection() {
    restoreBrowse = undefined
    sequenceOperation.value = undefined
    resultHint.value = false
    finishSelection()
  }

  function cancelResultRead() {
    resultRequest.value?.abort()
    resultRequest.value = undefined
  }
  watch([browsing, selectingImages, sequenceOperation], cancelResultRead, { flush: 'sync' })
  onScopeDispose(cancelResultRead)

  async function showResult() {
    const target = owner.availableStorageTarget('tasks')
    const id = sequenceOperation.value
    if (!target || !id || !browsing.value || selectingImages.value || resultBusy.value) return
    const request = new AbortController()
    resultRequest.value = request
    const current = () => resultRequest.value === request && owner.availableStorageTarget('tasks') === target
    try {
      const receipt = await mediaService(owner.client, target).importReceipt(id, undefined, request.signal)
      if (!current()) return
      const created = 'created' in receipt && receipt.created.find(row => row.media_type === 'sequence')
      if (created && created.asset_id) {
        open({ id: created.asset_id, match: null })
        sequenceOperation.value = undefined
        browse.refresh()
      } else resultHint.value = true
    } catch {
      if (current()) resultHint.value = true
    } finally {
      if (resultRequest.value === request) resultRequest.value = undefined
    }
  }

  return {
    selectingImages, selectedImages, imageSource, hiddenCount, canCopy, beginSelection, finishSelection, resetSelection,
    toggleImageSelection, sequenceOperation, resultBusy, resultHint, showResult,
  }
}
