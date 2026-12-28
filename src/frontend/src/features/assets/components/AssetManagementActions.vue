<script setup lang="ts">
import { operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { computed, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { knownRejection } from '@/api/errors'
import { Button, Input, Menu, type MenuItem } from '@/shared/ui'
import type { AssetDetail, AssetFile, Owner, Sync } from '../model/types'
import type { AssetDeletionImpactResponse, OperationDetailResponse, RepairPreview } from '@/api/media/mediaTypes'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import { createMediaService } from '@/api/media/mediaService'
import AssetDeletionSummary from './AssetDeletionSummary.vue'
import StorageActionDialog from '@/runtime/components/StorageActionDialog.vue'

const props = defineProps<{ asset: AssetDetail; files: AssetFile[]; owner: Owner; sync: Sync }>()
const emit = defineEmits<{ deleted: [cleanupPending: boolean]; operationAccepted: [operationId: number] }>()
const { t } = useI18n()
const busy = ref(false)
const storageAction = ref<'migration' | 'archive'>()
const actionFailure = ref<unknown>()
const impact = ref<AssetDeletionImpactResponse>()
const activeAction = ref<'delete' | 'repair'>()
const actionDialog = ref<HTMLDialogElement>()
const actions = ref<HTMLElement>()
const missingFiles = computed(() => props.files.filter(file => file.read_state === 'missing'))
const actionItems = computed<MenuItem[]>(() => {
  const actionEntries: MenuItem[] = []
  if (!props.owner.availableStorageTarget('tasks')) return actionEntries
  if (props.owner.availableStorageTarget('storage_management')) {
    actionEntries.push({ label: t('storageAction_migration'), command: () => { storageAction.value = 'migration' } })
    if (props.asset.media_type !== 'video' && props.asset.archived_frame_count !== props.asset.file_count)
      actionEntries.push({ label: t('storageAction_archive'), command: () => { storageAction.value = 'archive' } })
  }
  if (props.owner.availableStorageTarget('asset_repair') && missingFiles.value.length)
    actionEntries.push({ label: t('operation_repair'), icon: 'icon-[lucide--file-check]', command: () => begin('repair') })
  if (props.owner.availableStorageTarget('asset_delete')) {
    if (actionEntries.length) actionEntries.push({ separator: true })
    actionEntries.push({ label: t('deleteAsset'), icon: 'icon-[lucide--trash-2]', variant: 'destructive', command: () => begin('delete') })
  }
  return actionEntries
})
const repairPaths = ref<Record<number, string>>({})
const repairTarget = computed(() => props.owner.availableStorageTarget('asset_repair'))
const checked = shallowRef<{ preview: RepairPreview; path: string; key: string }>()
watch([repairTarget, () => props.asset.id, () => props.asset.row_version, repairPaths], () => {
  checked.value = undefined
}, { deep: true, flush: 'sync' })
const receipts = useAssetFileReceipts(props.owner, props.sync)
const pending = computed(() => receipts.visibleRequests.value.find(receiptRequest =>
  receiptRequest.assetId === props.asset.id && receiptRequest.frameId === undefined))
const blocked = computed(() => !!pending.value || receipts.visibleRequests.value.some(receiptRequest =>
  receiptRequest.assetId === props.asset.id && receiptRequest.operationKind === 'delete'))

function begin(actionKind: NonNullable<typeof activeAction.value>) {
  if (busy.value || blocked.value) return
  actionFailure.value = undefined
  activeAction.value = actionKind
  if (actionKind === 'delete') void inspectDelete()
}

function dismiss() {
  if (busy.value) return
  actionFailure.value = undefined
  activeAction.value = undefined
}

watch(activeAction, selectedAction => {
  if (selectedAction) actionDialog.value?.showModal()
  else {
    actionDialog.value?.close()
    impact.value = undefined
    checked.value = undefined
    actions.value?.querySelector<HTMLButtonElement>('.more-actions')?.focus()
  }
}, { flush: 'post' })

function getAssetsService() {
  const storageTarget = props.owner.availableStorageTarget('assets')
  if (!storageTarget) throw new Error('Asset storage is unavailable')
  return createMediaService(props.owner.client, storageTarget)
}

async function inspectDelete() {
  if (!props.owner.availableStorageTarget('asset_delete') || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value) return
  busy.value = true
  actionFailure.value = undefined
  impact.value = undefined
  try {
    impact.value = await getAssetsService().getAssetDeletionImpact(props.asset.id)
  } catch (cause) {
    actionFailure.value = cause
  } finally {
    busy.value = false
  }
}

async function deleteAsset() {
  const preview = impact.value
  const storageTarget = props.owner.availableStorageTarget('asset_delete')
  if (!storageTarget || !props.owner.availableStorageTarget('tasks') || blocked.value || !preview?.allowed
    || !preview.confirmation || busy.value || preview.asset_id !== props.asset.id || preview.row_version !== props.asset.row_version) return
  busy.value = true
  actionFailure.value = undefined
  const deleteRequest = receipts.begin(storageTarget, props.asset, 'delete')
  const { key } = deleteRequest
  try {
    const receipt = await createMediaService(props.owner.client, storageTarget).deleteAsset(props.asset.id, preview.row_version, preview.confirmation, key)
    activeAction.value = undefined
    if (!receipt.deleted) {
      impact.value = undefined
      receipts.finish(deleteRequest, receipt.operation_id)
      emit('operationAccepted', receipt.operation_id)
      return
    }
    receipts.finish(deleteRequest)
    impact.value = undefined
    emit('deleted', receipt.cleanup_pending)
    emit('operationAccepted', receipt.operation_id)
    props.sync.invalidateScope('library')
  } catch (cause) {
    actionFailure.value = cause
    impact.value = undefined
    if (!knownRejection(cause)) activeAction.value = undefined
    reconcile(await receipts.recover(deleteRequest, cause))
  } finally {
    busy.value = false
  }
}

async function inspectRepair(file: AssetFile) {
  const storageTarget = repairTarget.value
  const path = repairPaths.value[file.file_id]?.trim()
  if (!storageTarget || !props.owner.availableStorageTarget('tasks') || blocked.value || !path || busy.value) return
  busy.value = true
  actionFailure.value = undefined
  checked.value = undefined
  const key = crypto.randomUUID()
  try {
    const preview = await createMediaService(props.owner.client, storageTarget).previewRepair(
      props.asset.id, file.file_id, props.asset.row_version, path, key,
    )
    if (storageTarget !== repairTarget.value) return
    if (preview.asset_id !== props.asset.id || preview.expected_version !== props.asset.row_version || preview.file_id !== file.file_id)
      throw new TypeError('Unexpected repair target')
    checked.value = { preview, key, path }
  } catch (cause) {
    actionFailure.value = cause
  } finally {
    busy.value = false
  }
}

async function repair(file: AssetFile) {
  const storageTarget = repairTarget.value
  if (!storageTarget || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value
    || checked.value?.preview.file_id !== file.file_id || file.read_state !== 'missing') return
  const { key, preview, path } = checked.value
  checked.value = undefined
  busy.value = true
  actionFailure.value = undefined
  const repairRequest = receipts.begin(storageTarget, props.asset, 'repair', undefined, key)
  try {
    const accepted = await createMediaService(props.owner.client, storageTarget).repairFile(
      preview.asset_id, preview.file_id, preview.expected_version, path, key, preview.confirmation,
    )
    receipts.finish(repairRequest, accepted.operation_id)
    repairPaths.value = { ...repairPaths.value, [file.file_id]: '' }
    activeAction.value = undefined
    emit('operationAccepted', accepted.operation_id)
  } catch (cause) {
    actionFailure.value = cause
    if (!knownRejection(cause)) activeAction.value = undefined
    reconcile(await receipts.recover(repairRequest, cause))
  } finally {
    busy.value = false
  }
}

async function verifyPending() {
  const pendingRequest = pending.value
  if (!pendingRequest || busy.value) return
  actionFailure.value = undefined
  reconcile(await receipts.verify(pendingRequest))
}

function reconcile(operation?: OperationDetailResponse) {
  if (!operation) return
  actionFailure.value = undefined
  if (operation.kind === 'delete' && operation.status === 'completed') {
    emit('deleted', operation.cleanup_pending)
  } else if (operation.kind === 'repair') {
    repairPaths.value = {}
  }
  emit('operationAccepted', operation.operation_id)
}
</script>

<template>
  <section ref="actions" class="asset-management-actions">
    <StorageActionDialog v-if="storageAction" :owner :storage-action="storageAction" :selected-asset-ids="[asset.id]"
      :source-location-id="asset.storage_location_id" @close="storageAction = undefined" @operation-accepted="emit('operationAccepted', $event)" />
    <div v-if="actionItems.length" class="asset-action-row">
      <Menu :items="actionItems" align="end">
        <template #trigger>
          <Button type="button" class="more-actions" size="icon" :title="t('moreActions')" :aria-label="t('moreActions')" variant="muted-textonly" icon="icon-[lucide--ellipsis]"
            :disabled="busy || blocked" />
        </template>
      </Menu>
    </div>

    <dialog ref="actionDialog" class="action-dialog" :aria-label="activeAction && t('operation_' + activeAction)" @cancel.prevent="dismiss">
      <div v-if="activeAction" class="action-content">
        <header>
          <h2 class="ap-heading">{{ activeAction === 'delete' ? t('deleteAsset') : t('operation_' + activeAction) }}</h2>
          <p>{{ asset.name }}</p>
        </header>
        <template v-if="activeAction === 'repair'">
          <div v-for="file in missingFiles" :key="file.file_id" class="repair-item">
            <label>{{ t('repairFile', { name: file.name }) }}<Input v-model="repairPaths[file.file_id]" :disabled="busy" :placeholder="t('absoluteLocalFile')" /></label>
            <template v-if="checked?.preview.file_id === file.file_id">
              <p>{{ t('repairSource', { path: checked.path, name: checked.preview.filename }) }}</p>
              <p>{{ t('repairCompatibility', { ...checked.preview }) }}
                <span v-if="checked.preview.frame_count != null"> · {{ t('repairFrames', { count: checked.preview.frame_count }) }}</span>
              </p>
              <Button type="button" size="md" :disabled="busy" @click="repair(file)">{{ t('confirmRepair') }}</Button>
            </template>
            <Button v-else type="button" size="md" variant="secondary" :disabled="busy || !repairPaths[file.file_id]?.trim()" @click="inspectRepair(file)">{{ t('checkRepair') }}</Button>
          </div>
        </template>
        <template v-else-if="impact">
          <AssetDeletionSummary :impact />
          <p v-if="impact.row_version !== asset.row_version || impact.asset_id !== asset.id" role="alert">{{ t('staleData') }}</p>
          <p v-else-if="impact.allowed" role="alert">{{ t('permanentDeleteWarning') }}</p>
        </template>
        <p v-else-if="busy" role="status">{{ t('loading') }}</p>
        <p v-if="actionFailure" role="alert" class="asset-action-error">{{ t(operationMessage(actionFailure)) }} <RequestReference :error="actionFailure" /></p>
        <footer class="asset-action-row">
          <Button type="button" size="md" variant="muted-textonly" :disabled="busy" @click="dismiss">{{ t('cancel') }}</Button>
          <Button v-if="impact?.allowed && impact.confirmation" type="button" size="md" variant="destructive"
            :disabled="busy || impact.row_version !== asset.row_version || impact.asset_id !== asset.id" @click="deleteAsset">{{ t('confirmPermanentDelete') }}</Button>
          <Button v-else-if="activeAction === 'delete' && !impact && actionFailure" type="button" size="md" variant="secondary" :disabled="busy" @click="inspectDelete">{{ t('reviewAssetDelete') }}</Button>
        </footer>
      </div>
    </dialog>
    <div v-if="pending?.failed" class="asset-impact" role="alert">
      <p>{{ t('operationResultUnknown') }}</p>
      <Button type="button" size="sm" variant="secondary" :disabled="busy || pending.busy" @click="verifyPending">{{ t('checkOperationStatus') }}</Button>
    </div>
    <p v-if="actionFailure && !activeAction && !pending" role="alert" class="asset-action-error">{{ t(operationMessage(actionFailure)) }} <RequestReference :error="actionFailure" /></p>
  </section>
</template>

<style scoped>
.asset-management-actions { display: contents; }
.asset-management-actions > :is(p,.asset-impact) { flex-basis: 100%; overflow-wrap: anywhere; }
.asset-impact, .action-content, .repair-item, label { display: grid; grid-template-columns: minmax(0, 1fr); gap: .5rem; overflow-wrap: anywhere; }
.asset-action-row { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem; }
.asset-action-row :deep(button), .asset-impact :deep(button) { max-width: 100%; white-space: normal; height: auto; min-height: 2rem; }
.action-dialog { box-sizing: border-box; width: min(32rem, 100vw - 2rem); max-height: 85dvh; margin: auto; padding: 1rem; border: 1px solid var(--border); border-radius: .75rem; background: var(--background); color: inherit; }
.action-dialog::backdrop { background: rgb(0 0 0 / .45); }
.action-content { gap: 1rem; }
.action-content footer { justify-content: flex-end; }
.action-content p, .action-content ul { margin: 0; }
.action-content ul { padding-inline-start: 1.25rem; }
.asset-impact { padding: .5rem; border: 1px solid var(--border); border-radius: .5rem; }
.asset-action-error { color: var(--destructive); }
</style>
