<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { operationMessage } from '@/runtime/feedback'
import { confirmKey } from '@/host/types'
import { inject, useTemplateRef, computed, nextTick, onActivated, onDeactivated, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { Button } from '@/shared/ui'
import type { AssetFile, AssetSummary, MediaType, Owner, Sync } from '../model/types'
import type { ImportInput } from '@/api/media/mediaTypes'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import RequestReference from '@/runtime/components/RequestReference.vue'
import AssetDetails from './AssetDetails.vue'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import { useAssetLibrary } from '../composables/useAssetLibrary'
import AssetImportPage from './AssetImportPage.vue'
import AssetManagementActions from './AssetManagementActions.vue'
import AssetBrowser from './AssetBrowser.vue'
import AssetBatchEdit from './AssetBatchEdit.vue'
import AssetEditForm from './AssetEditForm.vue'

const props = defineProps<{ owner: Owner; sync: Sync }>()
const emit = defineEmits<{ operationAccepted: [operationId: number] }>()
const { t } = useI18n()
const active = ref(true)
onActivated(() => { active.value = true })
onDeactivated(() => { active.value = false })
const slots = defineSlots<{
  browser?(props: { library: ReturnType<typeof useAssetLibrary>; active: boolean; startImport: () => void; importOpen: boolean }): unknown
}>()
const library = useAssetLibrary(props.owner, props.sync, active, !slots.browser)
const { selectedId: selectedAssetId, currentDetail, currentFiles, selection } = library
const isAssetStorageAvailable = computed(() => !!props.owner.availableStorageTarget('assets'))
const batchOpen = ref(false)
watch(library.instance, () => { batchOpen.value = false })
const importOpen = ref(false)
const appendTarget = ref<ImportInput['append_to']>()
const sourceOverride = ref<ImportInput['source']>()
const initialMediaType = ref<MediaType>()
const sourceSummary = ref('')

watch(library.instance, () => {
  detailHistory.length = 0
  restoreOffset = 0
  pendingCleanup.value = undefined
  operationFailure.value = ''
  resetImport()
})

const fileReceipts = useAssetFileReceipts(props.owner, props.sync)
const detachedReceipts = computed(() => fileReceipts.visibleRequests.value.filter(fileRequest => fileRequest.failed && (
  library.editing.value || currentDetail.value?.id !== fileRequest.assetId ||
  (fileRequest.frameId !== undefined && !currentFiles.value?.items.some(file => file.file_id === fileRequest.frameId))
)))
const pendingDelete = computed(() => fileReceipts.visibleRequests.value.some(fileRequest =>
  fileRequest.operationKind === 'delete' && fileRequest.assetId === selectedAssetId.value))
const missing = computed(() => {
  const detailState = library.detail.value
  return detailState.phase === 'failed' && detailState.error instanceof ApiError
    && detailState.error.status === 404 && detailState.error.code === 'RESOURCE_NOT_FOUND'
})
const operationFailure = ref('')
const pendingCleanup = ref<string>()
function deleted(cleanupPending: boolean) {
  if (cleanupPending) pendingCleanup.value = currentDetail.value?.name
  library.back()
}
async function verifyDetached(fileRequest: (typeof fileReceipts.visibleRequests.value)[number]) {
  const operation = await fileReceipts.verify(fileRequest)
  if (!operation || props.owner.availableStorageTarget('tasks')?.instanceId !== fileRequest.instanceId) return
  if (operation.status === 'queued' || operation.status === 'running') return
  if (operation.status === 'completed') {
    if (operation.cleanup_pending) pendingCleanup.value = fileRequest.name
    if (operation.kind === 'delete' && selectedAssetId.value === fileRequest.assetId) library.back()
  } else if (operation.status !== 'unconfirmed' && operation.status !== 'paused') {
    operationFailure.value = [fileRequest.name, t('operationStatus_' + operation.status), t('assetSeeTask', { id: operation.operation_id })].join(' · ')
  }
  emit('operationAccepted', operation.operation_id)
}
fileReceipts.watchPendingReceipts(active, verifyDetached)
watch([missing, pendingDelete, active], ([removed, pending, visible]) => {
  // A missing detail cannot establish the outcome of an outstanding local write.
  if (removed && visible && isAssetStorageAvailable.value && !pending && selectedAssetId.value && !library.editing.value) {
    library.back()
    library.refresh()
  }
})

const detailElement = useTemplateRef('detailElement')
const isEditingMetadata = ref(false)
watch(isEditingMetadata, () => { if (detailElement.value) detailElement.value.scrollTop = 0 }, { flush: 'post' })
const detailHistory: { id: number; match: AssetSummary['match']; offset: number }[] = []
let restoreOffset = 0
function navigate(id: number) {
  if (!currentDetail.value || id === selectedAssetId.value || !props.owner.availableStorageTarget('assets')) return
  restoreOffset = 0
  detailHistory.push({ id: currentDetail.value.id, match: library.selectedMatch.value, offset: detailElement.value?.scrollTop ?? 0 })
  library.open({ id, match: null })
}
function openImportedAsset(assetId: number) {
  if (!isAssetStorageAvailable.value || importOpen.value || batchOpen.value || library.editing.value || library.saving.value) return false
  if (selectedAssetId.value && currentDetail.value) navigate(assetId)
  else library.open({ id: assetId, match: null })
  return true
}
defineExpose({ openImportedAsset })
const confirm = inject(confirmKey, undefined)
async function discardDraft() {
  if (library.saving.value) return
  const assetDetail = currentDetail.value
  const draft = library.draft.value
  if (library.dirty.value && !await confirm?.(assetDetail?.name ?? t('assetDetails'), t('discardAssetDraft'))) return
  if (library.draft.value === draft && !library.saving.value) library.clearEdit()
}
function back() {
  if (library.editing.value) return void discardDraft()
  const last = detailHistory.pop()
  if (!last) return library.back()
  restoreOffset = last.offset
  library.open({ id: last.id, match: last.match })
}
watch(selectedAssetId, id => {
  if (!id) {
    detailHistory.length = 0
    restoreOffset = 0
  } else if (detailElement.value) detailElement.value.scrollTop = 0
})
watch(currentFiles, filePage => {
  if (!filePage || !restoreOffset) return
  const offset = restoreOffset
  restoreOffset = 0
  void nextTick(() => { if (detailElement.value && selectedAssetId.value === filePage.asset_id) detailElement.value.scrollTop = offset })
})

const saveErrorMessage = computed(() => {
  const saveError = library.saveError.value
  if (!saveError) return
  return t(operationMessage(saveError))
})

function resetImport() {
  appendTarget.value = undefined
  sourceOverride.value = undefined
  initialMediaType.value = undefined
  sourceSummary.value = ''
}

let returnFocus: HTMLElement | undefined
watch(importOpen, open => {
  if (open) returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : undefined
  else void nextTick(() => { if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true }) })
}, { flush: 'sync' })

function closeImport() {
  importOpen.value = false
  resetImport()
}

function importAccepted(operationId: number, isCreatingSequence = false) {
  selection.finishSelection(isCreatingSequence ? operationId : undefined)
  closeImport()
  emit('operationAccepted', operationId)
}

function startImport() {
  resetImport()
  importOpen.value = true
}

function appendFrames() {
  if (!currentDetail.value || currentDetail.value.media_type !== 'sequence') return
  resetImport()
  initialMediaType.value = 'sequence'
  appendTarget.value = { asset_id: currentDetail.value.id, expected_version: currentDetail.value.row_version }
  importOpen.value = true
}

function combineImages() {
  if (!selection.canCopy.value || !selection.selectedImages.value.length) return
  resetImport()
  initialMediaType.value = 'sequence'
  sourceOverride.value = selection.imageSource.value
  sourceSummary.value = t('combineSelectedImages', { count: sourceOverride.value.items.length })
  importOpen.value = true
}

function saveFrameAsImage(file: Pick<AssetFile, 'file_id' | 'name'>) {
  if (!currentDetail.value || currentDetail.value.media_type !== 'sequence') return
  resetImport()
  initialMediaType.value = 'image'
  sourceOverride.value = {
    kind: 'sequence_frame', asset_id: currentDetail.value.id, expected_version: currentDetail.value.row_version, file_id: file.file_id,
  }
  sourceSummary.value = t('copyFrameToImage', { name: file.name })
  importOpen.value = true
}
</script>

<template>
  <section class="asset-library">
    <AssetBatchEdit v-if="batchOpen" :owner :sync @close="batchOpen = false" />
    <div v-show="!importOpen && !batchOpen" class="library-content">
    <div v-if="pendingCleanup" class="selection">
      <span role="status">{{ pendingCleanup }} · {{ t('cleanupPending') }}</span>
      <Button size="sm" variant="muted-textonly" @click="pendingCleanup = undefined">{{ t('close') }}</Button>
    </div>
    <InlineFeedback v-if="operationFailure" severity="error" :message="operationFailure">
      <Button size="sm" variant="muted-textonly" @click="operationFailure = ''">{{ t('close') }}</Button>
    </InlineFeedback>
    <section v-for="receipt in detachedReceipts" :key="receipt.key" role="status" class="asset-intro">
      <p>{{ t('operation_' + receipt.operationKind) }} · {{ receipt.name }}</p>
      <p>{{ t('operationResultUnknown') }}</p>
      <Button size="sm" variant="secondary" :disabled="receipt.busy"
        @click="verifyDetached(receipt)">
        {{ t('checkOperationStatus') }}
      </Button>
    </section>
    <section v-if="slots.browser" v-show="!selectedAssetId" class="flex min-h-0 flex-1 flex-col">
      <slot name="browser" :library :active="active && !selectedAssetId" :startImport="startImport" :importOpen="importOpen" />
    </section>
    <AssetBrowser v-else :owner :sync :library :active="active && !batchOpen" :import-open @open-batch-editor="batchOpen = true" @start-import="startImport()" @combine-images="combineImages" />
    <section v-if="selectedAssetId" ref="detailElement" class="detail-view ap-scroll-body">
      <ResourceDetailHeader v-if="!isEditingMetadata" :key="selectedAssetId" :title="currentDetail?.name ?? t('assetDetails')" @back="back">
        <template v-if="currentDetail && !library.editing.value" #actions>
          <Button size="md" variant="secondary" :disabled="!library.canEdit.value" @click="library.edit()">{{ t('edit') }}</Button>
          <AssetManagementActions :asset="currentDetail" :files="currentFiles?.items ?? []" :owner :sync
            @deleted="deleted" @operation-accepted="emit('operationAccepted', $event)" />
        </template>
      </ResourceDetailHeader>
      <InlineFeedback v-if="library.detail.value.phase === 'failed' && !(missing && pendingDelete)" severity="error" :message="t('assetDetailFailure')">
        <Button variant="secondary" size="sm" @click="library.retryDetail()">{{ t('retry') }}</Button>
        <RequestReference :error="library.detail.value.error" />
      </InlineFeedback>
      <p v-else-if="!currentDetail && !pendingDelete" role="status">{{ t(isAssetStorageAvailable ? 'loadingAssets' : 'assetUnavailable') }}</p>
      <fieldset v-if="currentDetail && !library.editing.value" v-show="!!currentDetail" class="detail-body" :disabled="!currentDetail" :inert="!currentDetail">
        <AssetDetails :key="selectedAssetId" :asset="currentDetail" :files="currentFiles" :library :owner :sync
          @append="appendFrames" @copy="saveFrameAsImage" @deleted="deleted" @navigate="navigate" @operation-accepted="emit('operationAccepted', $event)" />
        <InlineFeedback v-if="saveErrorMessage" severity="error" :message="saveErrorMessage"><RequestReference :error="library.saveError.value" /></InlineFeedback>
      </fieldset>
      <AssetEditForm v-if="currentDetail && library.editing.value" v-model:editing="isEditingMetadata" :editor="library" :current-detail :error="saveErrorMessage" @cancel="discardDraft" />
    </section>
    </div>
    <AssetImportPage v-if="importOpen" :owner="props.owner" :sync="props.sync"
      :append-target="appendTarget" :source-override="sourceOverride"
      :initial-media-type="initialMediaType" :source-summary="sourceSummary" @close="closeImport"
      @accepted="importAccepted" />
  </section>
</template>

<style scoped>
.library-content { display: contents; }
.asset-library { position: relative; container-type: inline-size; display: flex; flex-direction: column; min-height: 0; height: 100%; }
.asset-intro { padding: .75rem .25rem; line-height: 1.65; }
.asset-intro p { color: var(--muted-foreground); }
.detail-view { flex: 1; min-height: 0; overflow-y: auto; padding-bottom: 1rem; overflow-wrap: anywhere; }
.detail-body { display: contents; }
</style>
