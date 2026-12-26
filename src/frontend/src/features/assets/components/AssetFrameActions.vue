<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { operationMessage, deletionBlocker } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import type { AssetDetail, AssetFile, Owner, Sync } from '../model/types'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import { createMediaService } from '@/api/media/mediaService'
import AssetDeletionSummary from './AssetDeletionSummary.vue'
import type { AssetDeletionImpactResponse, FrameDeletionImpactResponse, OperationDetailResponse } from '@/api/media/mediaTypes'

const props = defineProps<{ asset: AssetDetail; file: AssetFile; isFrameUpdatePending?: boolean; owner: Owner; sync: Sync }>()
const emit = defineEmits<{ deleted: [cleanupPending: boolean]; exclude: []; copy: []; operationAccepted: [operationId: number] }>()
const { t } = useI18n()
const busy = ref(false)
const actionError = ref<unknown>()
const frameImpact = ref<FrameDeletionImpactResponse>()
const assetImpact = ref<AssetDeletionImpactResponse>()
const deletionDialog = ref<HTMLDialogElement>()
const stale = computed(() => {
  const impact = assetImpact.value ?? frameImpact.value
  return impact && (impact.asset_id !== props.asset.id || impact.row_version !== props.asset.row_version
    || frameImpact.value?.file_id !== props.file.file_id)
})
const cleanupPending = ref(false)
const receipts = useAssetFileReceipts(props.owner, props.sync)
const pending = computed(() => receipts.visibleRequests.value.find(fileRequest =>
  fileRequest.assetId === props.asset.id && fileRequest.frameId === props.file.file_id))
const blocked = computed(() => !!pending.value || receipts.visibleRequests.value.some(fileRequest =>
  fileRequest.assetId === props.asset.id && fileRequest.operationKind === 'delete'))

watch(() => !!frameImpact.value && !pending.value, active => {
  if (active) deletionDialog.value?.showModal()
  else {
    deletionDialog.value?.close()
    frameImpact.value = undefined
    assetImpact.value = undefined
  }
}, { flush: 'post' })

function dismiss() {
  if (busy.value) return
  actionError.value = undefined
  frameImpact.value = undefined
}

function createAssetMediaService() {
  const assetTarget = props.owner.availableStorageTarget('assets')
  if (!assetTarget) throw new Error('Asset storage is unavailable')
  return createMediaService(props.owner.client, assetTarget)
}

async function inspectFrame() {
  if (!props.owner.availableStorageTarget('asset_frame_delete') || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value) return
  busy.value = true
  actionError.value = undefined
  frameImpact.value = undefined
  assetImpact.value = undefined
  try {
    frameImpact.value = await createAssetMediaService().getFrameDeletionImpact(props.asset.id, props.file.file_id)
  } catch (cause) {
    actionError.value = cause
  } finally {
    busy.value = false
  }
}

async function inspectAsset() {
  if (!props.owner.availableStorageTarget('asset_delete') || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value) return
  busy.value = true
  actionError.value = undefined
  try {
    assetImpact.value = await createAssetMediaService().getAssetDeletionImpact(props.asset.id)
  } catch (cause) {
    actionError.value = cause
  } finally {
    busy.value = false
  }
}

async function deleteFrame() {
  const impact = frameImpact.value
  const deletionTarget = props.owner.availableStorageTarget('asset_frame_delete')
  if (!deletionTarget || blocked.value || !props.owner.availableStorageTarget('tasks') || !impact?.allowed || impact.requires_asset_delete
    || !impact.confirmation || stale.value || busy.value) return
  busy.value = true
  actionError.value = undefined
  const deletionRequest = receipts.begin(deletionTarget, props.asset, 'delete_frame', props.file)
  const { key } = deletionRequest
  try {
    const receipt = await createMediaService(props.owner.client, deletionTarget).deleteFrame(props.asset.id, props.file.file_id, impact.row_version, impact.confirmation, key)
    receipts.finish(deletionRequest, receipt.operation_id)
    cleanupPending.value = receipt.cleanup_pending
    frameImpact.value = undefined
    emit('operationAccepted', receipt.operation_id)
  } catch (cause) {
    actionError.value = cause
    reconcile(await receipts.recover(deletionRequest, cause))
  } finally {
    busy.value = false
  }
}

async function deleteAsset() {
  const impact = assetImpact.value
  const deletionTarget = props.owner.availableStorageTarget('asset_delete')
  if (!deletionTarget || blocked.value || !props.owner.availableStorageTarget('tasks') || !impact?.allowed || !impact.confirmation
    || stale.value || busy.value) return
  busy.value = true
  actionError.value = undefined
  const deletionRequest = receipts.begin(deletionTarget, props.asset, 'delete', props.file)
  const { key } = deletionRequest
  try {
    const receipt = await createMediaService(props.owner.client, deletionTarget).deleteAsset(props.asset.id, impact.row_version, impact.confirmation, key)
    if (!receipt.deleted) {
      assetImpact.value = undefined
      receipts.finish(deletionRequest, receipt.operation_id)
      emit('operationAccepted', receipt.operation_id)
      return
    }
    receipts.finish(deletionRequest)
    cleanupPending.value = receipt.cleanup_pending
    assetImpact.value = undefined
    frameImpact.value = undefined
    props.sync.invalidateScope('library')
    emit('deleted', cleanupPending.value)
    emit('operationAccepted', receipt.operation_id)
  } catch (cause) {
    assetImpact.value = undefined
    actionError.value = cause
    reconcile(await receipts.recover(deletionRequest, cause))
  } finally {
    busy.value = false
  }
}

async function verifyPending() {
  const pendingRequest = pending.value
  if (!pendingRequest || busy.value) return
  actionError.value = undefined
  reconcile(await receipts.verify(pendingRequest))
}

function reconcile(operation?: OperationDetailResponse) {
  if (!operation) return
  actionError.value = undefined
  if (operation.status === 'completed') {
    cleanupPending.value = operation.cleanup_pending
    if (operation.kind === 'delete') emit('deleted', cleanupPending.value)
  }
  emit('operationAccepted', operation.operation_id)
}
const frameMenuItems = computed<MenuItem[]>(() => {
  const menuEntries: MenuItem[] = []
  const available = props.owner.availableStorageTarget
  if (available('asset_frame_exclusion'))
    menuEntries.push({ label: t(props.file.excluded ? 'restoreFrame' : 'excludeFrame'), command: () => emit('exclude') })
  if (available('asset_library_copy') && available('tasks'))
    menuEntries.push({ label: t('saveFrameAsImage'), command: () => emit('copy') })
  if (available('asset_frame_delete') && available('tasks')) {
    if (menuEntries.length) menuEntries.push({ separator: true })
    menuEntries.push({ label: t('deleteFrame'), variant: 'destructive', command: inspectFrame })
  }
  return menuEntries
})
</script>

<template>
  <Menu v-if="frameMenuItems.length" :items="frameMenuItems" align="end">
    <template #trigger>
      <Button type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--ellipsis]"
        :aria-label="t('moreActions') + ' · ' + file.name" :title="t('moreActions')" :disabled="busy || blocked || isFrameUpdatePending" />
    </template>
  </Menu>
  <dialog ref="deletionDialog" class="frame-dialog" :aria-label="t(assetImpact ? 'deleteAsset' : 'deleteFrame')" @cancel.prevent="dismiss">
    <section v-if="frameImpact && !pending" class="frame-content">
      <h2 class="ap-heading">{{ t(assetImpact ? 'deleteAsset' : 'deleteFrame') }} · {{ asset.name }}</h2>
      <template v-if="assetImpact">
        <AssetDeletionSummary :impact="assetImpact" />
        <p v-if="assetImpact.allowed" role="alert">{{ t('permanentDeleteWarning') }}</p>
      </template>
      <template v-else>
        <p>{{ t('deleteFrameImpact', { name: file.name, remaining: frameImpact.remaining_count }) }}</p>
        <ul v-if="frameImpact.blockers.length" role="alert"><li v-for="blockerCode in frameImpact.blockers" :key="blockerCode">{{ t(deletionBlocker(blockerCode)) }}</li></ul>
        <p v-if="frameImpact.requires_asset_delete" role="alert">{{ t('lastFrameRequiresAssetDelete') }}</p>
      </template>
      <p v-if="stale" role="alert">{{ t('staleData') }}</p>
      <p v-if="actionError" role="alert" class="error">{{ t(operationMessage(actionError)) }} <RequestReference :error="actionError" /></p>
      <footer>
        <Button type="button" size="md" variant="muted-textonly" :disabled="busy" @click="dismiss">{{ t('cancel') }}</Button>
        <template v-if="assetImpact">
          <Button v-if="assetImpact.allowed && assetImpact.confirmation" type="button" size="md" variant="destructive" :disabled="busy || stale" @click="deleteAsset">
            {{ t('confirmPermanentDelete') }}
          </Button>
        </template>
        <Button v-else-if="frameImpact.requires_asset_delete" type="button" size="md" variant="secondary"
          :disabled="busy || stale || !owner.availableStorageTarget('asset_delete') || !owner.availableStorageTarget('tasks')" @click="inspectAsset">
          {{ t('reviewAssetDelete') }}
        </Button>
        <Button v-else-if="frameImpact.allowed && frameImpact.confirmation" type="button" size="md" variant="destructive" :disabled="busy || stale" @click="deleteFrame">
          {{ t('confirmDeleteFrame') }}
        </Button>
      </footer>
    </section>
  </dialog>
  <section v-if="pending?.failed" class="frame-impact" role="alert">
    <p>{{ t('operationResultUnknown') }}</p>
    <Button type="button" size="sm" variant="secondary" :disabled="busy || pending.busy" @click="verifyPending">{{ t('checkOperationStatus') }}</Button>
  </section>
  <p v-if="cleanupPending" role="status">{{ t('cleanupPending') }}</p>
  <p v-if="actionError && !frameImpact && !pending" role="alert" class="error">{{ t(operationMessage(actionError)) }} <RequestReference :error="actionError" /></p>
</template>

<style scoped>
.frame-dialog { box-sizing: border-box; width: min(32rem, 100vw - 2rem); max-height: 85dvh; margin: auto; padding: 1rem; border: 1px solid var(--border); border-radius: .75rem; color: inherit; background: var(--background); }
.frame-dialog::backdrop { background: rgb(0 0 0 / .45); }
.frame-content, .frame-impact { display: grid; grid-template-columns: minmax(0, 1fr); gap: .75rem; overflow-wrap: anywhere; }
.frame-impact { flex-basis: 100%; }
.frame-content p, .frame-content ul { margin: 0; }
.frame-content ul { padding-inline-start: 1.25rem; }
.frame-content footer { display: flex; gap: .5rem; flex-wrap: wrap; justify-content: flex-end; }
.frame-content :deep(button), .frame-impact :deep(button) { max-width: 100%; white-space: normal; height: auto; min-height: 2rem; }
.error { color: var(--destructive); }
</style>
