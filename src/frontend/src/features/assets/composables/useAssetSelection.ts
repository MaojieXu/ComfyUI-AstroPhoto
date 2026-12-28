import { computed, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'
import { createMediaService } from '@/api/media/mediaService'
import type { AssetSummary, Owner } from '../model/types'
import type { useAssetBrowse } from './useAssetBrowse'

export function useAssetSelection(
  owner: Owner, browse: ReturnType<typeof useAssetBrowse>, isBrowsingAssets: Ref<boolean>,
  open: (asset: Pick<AssetSummary, 'id' | 'match'>) => void,
) {
  const isSelectingImages = ref(false)
  const selectedImages = ref<AssetSummary[]>([])
  let restoreBrowse: (() => void) | undefined
  const sequenceOperation = ref<number>()
  const resultReadController = shallowRef<AbortController>()
  const resultBusy = computed(() => !!resultReadController.value)
  const shouldShowResultHint = ref(false)
  const canCopy = computed(() => !!owner.availableStorageTarget('asset_library_copy') && !!owner.availableStorageTarget('tasks'))
  const hiddenCount = computed(() => {
    const visibleImageIds = new Set(browse.data('image')?.items.map(image => image.id))
    return selectedImages.value.filter(image => !visibleImageIds.has(image.id)).length
  })
  const imageSource = computed(() => ({
    kind: 'images' as const,
    items: selectedImages.value.map(asset => ({ asset_id: asset.id, expected_version: asset.row_version })),
  }))

  function beginSelection() {
    restoreBrowse = browse.snapshot()
    browse.expanded.value = ['image']
    isSelectingImages.value = true
  }

  function toggleImageSelection(asset: AssetSummary, checked?: boolean | 'indeterminate') {
    const selectedImagesById = new Map(selectedImages.value.map(image => [image.id, image]))
    if (checked === 'indeterminate' || checked === selectedImagesById.has(asset.id)) return
    if (selectedImagesById.has(asset.id)) selectedImagesById.delete(asset.id)
    else selectedImagesById.set(asset.id, asset)
    selectedImages.value = [...selectedImagesById.values()]
  }

  function finishSelection(operationId?: number) {
    if (operationId) {
      sequenceOperation.value = operationId
      shouldShowResultHint.value = false
    }
    restoreBrowse?.()
    restoreBrowse = undefined
    isSelectingImages.value = false
    selectedImages.value = []
  }

  function resetSelection() {
    restoreBrowse = undefined
    sequenceOperation.value = undefined
    shouldShowResultHint.value = false
    finishSelection()
  }

  function cancelResultRead() {
    resultReadController.value?.abort()
    resultReadController.value = undefined
  }
  watch([isBrowsingAssets, isSelectingImages, sequenceOperation], cancelResultRead, { flush: 'sync' })
  onScopeDispose(cancelResultRead)

  async function openSequenceResult() {
    const taskTarget = owner.availableStorageTarget('tasks')
    const id = sequenceOperation.value
    if (!taskTarget || !id || !isBrowsingAssets.value || isSelectingImages.value || resultBusy.value) return
    const receiptController = new AbortController()
    resultReadController.value = receiptController
    const isCurrentReceiptRead = () => resultReadController.value === receiptController && owner.availableStorageTarget('tasks') === taskTarget
    try {
      const receipt = await createMediaService(owner.client, taskTarget).importReceipt(id, undefined, receiptController.signal)
      if (!isCurrentReceiptRead()) return
      const created = 'created' in receipt && receipt.created.find(row => row.media_type === 'sequence')
      if (created && created.asset_id) {
        open({ id: created.asset_id, match: null })
        sequenceOperation.value = undefined
        browse.refresh()
      } else shouldShowResultHint.value = true
    } catch {
      if (isCurrentReceiptRead()) shouldShowResultHint.value = true
    } finally {
      if (resultReadController.value === receiptController) resultReadController.value = undefined
    }
  }

  return {
    selectingImages: isSelectingImages, selectedImages, imageSource, hiddenCount, canCopy, beginSelection, finishSelection, resetSelection,
    toggleImageSelection, sequenceOperation, resultBusy, resultHint: shouldShowResultHint, showResult: openSequenceResult,
  }
}
