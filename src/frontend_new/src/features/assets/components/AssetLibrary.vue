<script setup lang="ts">
import { operationMessage } from '@/runtime/feedback'
import { confirmKey } from '@/host/types'
import { inject, useTemplateRef, computed, nextTick, onActivated, onDeactivated, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { Button } from '@/shared/ui'
import type { AssetImportContext, AssetSummary, MediaType, Owner, Sync } from '../model/types'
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
  browser?(props: { library: ReturnType<typeof useAssetLibrary>; active: boolean; startImport: (context?: AssetImportContext) => void; importOpen: boolean }): unknown
}>()
const library = useAssetLibrary(props.owner, props.sync, active, !slots.browser)
const { selectedId: selected, currentDetail, currentFiles, selection } = library
const supported = computed(() => !!props.owner.availableStorageTarget('assets'))
const batchOpen = ref(false)
watch(library.instance, () => { batchOpen.value = false })
const importOpen = ref(false)
const context = ref<AssetImportContext>()
const appendTarget = ref<{ asset_id: number; expected_version: number }>()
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
const detachedReceipts = computed(() => fileReceipts.visible.value.filter(item => item.failed && (
  library.editing.value || currentDetail.value?.id !== item.assetId ||
  (item.frameId !== undefined && !currentFiles.value?.items.some(file => file.file_id === item.frameId))
)))
const pendingDelete = computed(() => fileReceipts.visible.value.some(item =>
  item.kind === 'delete' && item.assetId === selected.value))
const missing = computed(() => {
  const state = library.detail.value
  return state.phase === 'failed' && state.error instanceof ApiError
    && state.error.status === 404 && state.error.code === 'RESOURCE_NOT_FOUND'
})
const operationFailure = ref('')
const pendingCleanup = ref<string>()
function deleted(cleanup: boolean) {
  if (cleanup) pendingCleanup.value = currentDetail.value?.name
  library.back()
}
async function verifyDetached(item: (typeof fileReceipts.visible.value)[number]) {
  const result = await fileReceipts.verify(item)
  if (!result || props.owner.availableStorageTarget('tasks')?.instanceId !== item.instanceId) return
  if (result.status === 'queued' || result.status === 'running') return
  if (result.status === 'completed') {
    if (result.cleanup_pending) pendingCleanup.value = item.name
    if (result.kind === 'delete' && selected.value === item.assetId) library.back()
  } else if (result.status !== 'unconfirmed' && result.status !== 'paused') {
    operationFailure.value = [item.name, t('operationStatus_' + result.status), t('assetSeeTask', { id: result.operation_id })].join(' · ')
  }
  emit('operationAccepted', result.operation_id)
}
fileReceipts.follow(active, verifyDetached)
watch([missing, pendingDelete, active], ([removed, pending, visible]) => {
  // A missing detail cannot establish the outcome of an outstanding local write.
  if (removed && visible && supported.value && !pending && selected.value && !library.editing.value) {
    library.back()
    library.refresh()
  }
})

const detailElement = useTemplateRef('detailElement')
const detailHistory: { id: number; match: AssetSummary['match']; offset: number }[] = []
let restoreOffset = 0
function navigate(id: number) {
  if (!currentDetail.value || id === selected.value || !props.owner.availableStorageTarget('assets')) return
  restoreOffset = 0
  detailHistory.push({ id: currentDetail.value.id, match: library.selectedMatch.value, offset: detailElement.value?.scrollTop ?? 0 })
  library.open({ id, match: null })
}
const confirm = inject(confirmKey, undefined)
async function discardDraft() {
  if (library.saving.value) return
  const record = currentDetail.value
  const draft = library.draft.value
  if (library.dirty.value && !await confirm?.(record?.name ?? t('assetDetails'), t('discardAssetDraft'))) return
  if (library.draft.value === draft && !library.saving.value) library.clearEdit()
}
function back() {
  if (library.editing.value) return void discardDraft()
  const last = detailHistory.pop()
  if (!last) return library.back()
  restoreOffset = last.offset
  library.open({ id: last.id, match: last.match })
}
watch(selected, id => {
  if (!id) {
    detailHistory.length = 0
    restoreOffset = 0
  } else if (detailElement.value) detailElement.value.scrollTop = 0
})
watch(currentFiles, page => {
  if (!page || !restoreOffset) return
  const offset = restoreOffset
  restoreOffset = 0
  void nextTick(() => { if (detailElement.value && selected.value === page.asset_id) detailElement.value.scrollTop = offset })
})

const error = computed(() => {
  const error = library.saveError.value
  if (!error) return
  return t(operationMessage(error))
})

function resetImport() {
  context.value = undefined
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

function importAccepted(operationId: number, creatingSequence = false) {
  selection.finishSelection(creatingSequence ? operationId : undefined)
  closeImport()
  library.refresh()
  emit('operationAccepted', operationId)
}

function startImport(initial?: AssetImportContext) {
  resetImport()
  context.value = initial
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

function saveFrameAsImage(file: { file_id: number; name: string }) {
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
    <div v-if="operationFailure" role="alert" class="selection">
      {{ operationFailure }}
      <Button size="sm" variant="muted-textonly" @click="operationFailure = ''">{{ t('close') }}</Button>
    </div>
    <section v-for="item in detachedReceipts" :key="item.key" role="status" class="asset-intro">
      <p>{{ t('operation_' + item.kind) }} · {{ item.name }}</p>
      <p>{{ t('operationResultUnknown') }}</p>
      <Button size="sm" variant="secondary" :disabled="item.busy"
        @click="verifyDetached(item)">
        {{ t('checkOperationStatus') }}
      </Button>
    </section>
    <section v-if="slots.browser" v-show="!selected" class="flex min-h-0 flex-1 flex-col">
      <slot name="browser" :library :active="active && !selected" :startImport="startImport" :importOpen="importOpen" />
    </section>
    <AssetBrowser v-else :owner :sync :library :active="active && !batchOpen" :import-open @batch-edit="batchOpen = true" @start-import="startImport()" @combine-images="combineImages" />
    <section v-if="selected" ref="detailElement" class="detail-view ap-scroll-body">
      <ResourceDetailHeader :key="selected" :title="currentDetail?.name ?? t('assetDetails')" @back="back">
        <template v-if="currentDetail && !library.editing.value" #actions>
          <Button size="md" variant="secondary" :disabled="!library.canEdit.value" @click="library.edit()">{{ t('edit') }}</Button>
          <AssetManagementActions :asset="currentDetail" :files="currentFiles?.items ?? []" :owner :sync
            @deleted="deleted" @operation-accepted="emit('operationAccepted', $event)" />
        </template>
      </ResourceDetailHeader>
      <div v-if="library.detail.value.phase === 'failed' && !(missing && pendingDelete)" role="alert">
        {{ t('assetDetailFailure') }}
        <Button variant="secondary" size="sm" @click="library.retryDetail()">{{ t('retry') }}</Button>
        <RequestReference :error="library.detail.value.error" />
      </div>
      <p v-else-if="!currentDetail && !pendingDelete" role="status">{{ t(supported ? 'loadingAssets' : 'assetUnavailable') }}</p>
      <fieldset v-if="currentDetail && !library.editing.value" v-show="!!currentDetail" class="detail-body" :disabled="!currentDetail" :inert="!currentDetail">
        <AssetDetails :key="selected" :asset="currentDetail" :files="currentFiles" :library :owner :sync
          @append="appendFrames" @copy="saveFrameAsImage" @deleted="deleted" @navigate="navigate" @operation-accepted="emit('operationAccepted', $event)" />
        <p v-if="error" role="alert">{{ error }} <RequestReference :error="library.saveError.value" /></p>
      </fieldset>
      <AssetEditForm v-if="currentDetail && library.editing.value" :editor="library" :current-detail :error @cancel="discardDraft" />
    </section>
    </div>
    <AssetImportPage v-if="importOpen" :owner="props.owner" :sync="props.sync"
      :destination="context?.project" :append-target="appendTarget" :source-override="sourceOverride"
      :initial-media-type="initialMediaType" :source-summary="sourceSummary" @close="closeImport"
      @accepted="importAccepted" />
  </section>
</template>

<style scoped>
.library-content { display: contents; }
.selection { display: flex; align-items: center; justify-content: space-between; gap: .375rem; flex-wrap: wrap; padding-block: .5rem; flex: none; }
.asset-library { position: relative; container-type: inline-size; display: flex; flex-direction: column; min-height: 0; height: 100%; }
.asset-intro { padding: .75rem .25rem; line-height: 1.65; }
.asset-intro p { color: var(--muted-foreground); }
.detail-view { flex: 1; min-height: 0; overflow-y: auto; padding-bottom: 1rem; overflow-wrap: anywhere; }
.detail-body { display: contents; }
</style>
