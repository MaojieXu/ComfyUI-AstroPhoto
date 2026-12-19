<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import type { AssetDetail, AssetFile, Owner, Sync } from '../model/types'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import { mediaService } from '@/api/media/mediaService'
import type { AssetDeletionImpact, FrameDeletionImpact, OperationDetail } from '@/api/media/mediaTypes'

const props = defineProps<{ asset: AssetDetail; file: AssetFile; excluding?: boolean; owner: Owner; sync: Sync }>()
const emit = defineEmits<{ deleted: [cleanupPending: boolean]; exclude: []; copy: []; operationAccepted: [operationId: number] }>()
const { t } = useI18n()
const busy = ref(false)
const error = ref<unknown>()
const frameImpact = ref<FrameDeletionImpact>()
const assetImpact = ref<AssetDeletionImpact>()
const dialog = ref<HTMLDialogElement>()
const stale = computed(() => {
  const impact = assetImpact.value ?? frameImpact.value
  return impact && (impact.asset_id !== props.asset.id || impact.row_version !== props.asset.row_version
    || frameImpact.value?.file_id !== props.file.file_id)
})
const cleanupPending = ref(false)
const receipts = useAssetFileReceipts(props.owner, props.sync)
const pending = computed(() => receipts.visible.value.find(item =>
  item.assetId === props.asset.id && item.frameId === props.file.file_id))
const blocked = computed(() => !!pending.value || receipts.visible.value.some(item =>
  item.assetId === props.asset.id && item.kind === 'delete'))

watch(() => !!frameImpact.value && !pending.value, active => {
  if (active) dialog.value?.showModal()
  else {
    dialog.value?.close()
    frameImpact.value = undefined
    assetImpact.value = undefined
  }
}, { flush: 'post' })

function dismiss() {
  if (busy.value) return
  error.value = undefined
  frameImpact.value = undefined
}

function api() {
  const target = props.owner.availableStorageTarget('assets')
  if (!target) throw new Error('Asset storage is unavailable')
  return mediaService(props.owner.client, target)
}

function message(value: unknown) {
  return value instanceof ApiError ? value.code : t('assetRequestFailed')
}

async function inspectFrame() {
  if (!props.owner.availableStorageTarget('asset_frame_delete') || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value) return
  busy.value = true
  error.value = undefined
  frameImpact.value = undefined
  assetImpact.value = undefined
  try {
    frameImpact.value = await api().frameDeletionImpact(props.asset.id, props.file.file_id)
  } catch (cause) {
    error.value = cause
  } finally {
    busy.value = false
  }
}

async function inspectAsset() {
  if (!props.owner.availableStorageTarget('asset_delete') || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value) return
  busy.value = true
  error.value = undefined
  try {
    assetImpact.value = await api().deletionImpact(props.asset.id)
  } catch (cause) {
    error.value = cause
  } finally {
    busy.value = false
  }
}

async function deleteFrame() {
  const impact = frameImpact.value
  const target = props.owner.availableStorageTarget('asset_frame_delete')
  if (!target || blocked.value || !props.owner.availableStorageTarget('tasks') || !impact?.allowed || impact.requires_asset_delete
    || !impact.confirmation || stale.value || busy.value) return
  busy.value = true
  error.value = undefined
  const request = receipts.begin(target, props.asset, 'delete_frame', props.file)
  const { key } = request
  try {
    const receipt = await mediaService(props.owner.client, target).deleteFrame(props.asset.id, props.file.file_id, impact.row_version, impact.confirmation, key)
    receipts.finish(request)
    cleanupPending.value = receipt.cleanup_pending
    frameImpact.value = undefined
    props.sync.invalidateScope('library')
    emit('operationAccepted', receipt.operation_id)
  } catch (cause) {
    error.value = cause
    reconcile(await receipts.recover(request, cause))
  } finally {
    busy.value = false
  }
}

async function deleteAsset() {
  const impact = assetImpact.value
  const target = props.owner.availableStorageTarget('asset_delete')
  if (!target || blocked.value || !props.owner.availableStorageTarget('tasks') || !impact?.allowed || !impact.confirmation
    || stale.value || busy.value) return
  busy.value = true
  error.value = undefined
  const request = receipts.begin(target, props.asset, 'delete', props.file)
  const { key } = request
  try {
    const receipt = await mediaService(props.owner.client, target).deleteAsset(props.asset.id, impact.row_version, impact.confirmation, key)
    if (!receipt.deleted) {
      assetImpact.value = undefined
      receipts.finish(request, receipt.operation_id)
      emit('operationAccepted', receipt.operation_id)
      return
    }
    receipts.finish(request)
    cleanupPending.value = receipt.cleanup_pending
    assetImpact.value = undefined
    frameImpact.value = undefined
    props.sync.invalidateScope('library')
    emit('deleted', cleanupPending.value)
    emit('operationAccepted', receipt.operation_id)
  } catch (cause) {
    error.value = cause
    reconcile(await receipts.recover(request, cause))
  } finally {
    busy.value = false
  }
}

async function verifyPending() {
  const request = pending.value
  if (!request || busy.value) return
  error.value = undefined
  reconcile(await receipts.verify(request))
}

function reconcile(operation?: OperationDetail) {
  if (!operation) return
  error.value = undefined
  if (operation.status === 'completed') {
    cleanupPending.value = operation.cleanup_pending
    if (operation.kind === 'delete') emit('deleted', cleanupPending.value)
  }
  emit('operationAccepted', operation.operation_id)
}
const items = computed<MenuItem[]>(() => {
  const entries: MenuItem[] = []
  const available = props.owner.availableStorageTarget
  if (available('asset_frame_exclusion'))
    entries.push({ label: t(props.file.excluded ? 'restoreFrame' : 'excludeFrame'), command: () => emit('exclude') })
  if (available('asset_library_copy') && available('tasks'))
    entries.push({ label: t('saveFrameAsImage'), command: () => emit('copy') })
  if (available('asset_frame_delete') && available('tasks')) {
    if (entries.length) entries.push({ separator: true })
    entries.push({ label: t('deleteFrame'), variant: 'destructive', command: inspectFrame })
  }
  return entries
})
</script>

<template>
  <Menu v-if="items.length" :items align="end">
    <template #trigger>
      <Button type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--ellipsis]"
        :aria-label="t('moreActions') + ' · ' + file.name" :title="t('moreActions')" :disabled="busy || blocked || excluding" />
    </template>
  </Menu>
  <dialog ref="dialog" class="frame-dialog" :aria-label="t(assetImpact ? 'deleteAsset' : 'deleteFrame')" @cancel.prevent="dismiss">
    <section v-if="frameImpact && !pending" class="frame-content">
      <h2 class="ap-heading">{{ t(assetImpact ? 'deleteAsset' : 'deleteFrame') }} · {{ asset.name }}</h2>
      <template v-if="assetImpact">
        <p>{{ t('deleteImpactSummary', { files: assetImpact.managed_file_count, bytes: assetImpact.estimated_bytes }) }}</p>
        <ul v-if="assetImpact.blockers.length" role="alert"><li v-for="blocker in assetImpact.blockers" :key="blocker">{{ blocker }}</li></ul>
        <template v-if="assetImpact.references.length">
          <p>{{ t('affectedReferences', { count: assetImpact.references.length }) }}</p>
          <ul><li v-for="item in assetImpact.references" :key="item.relation + item.id">{{ item.name }}</li></ul>
        </template>
        <p v-if="assetImpact.allowed" role="alert">{{ t('permanentDeleteWarning') }}</p>
      </template>
      <template v-else>
        <p>{{ t('deleteFrameImpact', { name: file.name, remaining: frameImpact.remaining_count }) }}</p>
        <ul v-if="frameImpact.blockers.length" role="alert"><li v-for="blocker in frameImpact.blockers" :key="blocker">{{ blocker }}</li></ul>
        <p v-if="frameImpact.requires_asset_delete" role="alert">{{ t('lastFrameRequiresAssetDelete') }}</p>
      </template>
      <p v-if="stale" role="alert">{{ t('staleData') }}</p>
      <p v-if="error" role="alert" class="error">{{ message(error) }}</p>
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
  <section v-if="pending" class="frame-impact" role="alert">
    <p v-if="pending.operationId && pending.status">{{ t('operationStillActive', { id: pending.operationId, status: t('operationStatus_' + pending.status) }) }}</p>
    <p v-else-if="pending.operationId">{{ t('operationAcceptedNeedsCheck', { id: pending.operationId }) }}</p>
    <p v-else>{{ t('operationResultUnknown') }}</p>
    <p v-if="pending.failed" role="alert">{{ t('assetRequestFailed') }}</p>
    <Button type="button" size="sm" variant="secondary" :disabled="busy || pending.busy" @click="verifyPending">{{ t('checkOperationStatus') }}</Button>
  </section>
  <p v-if="cleanupPending" role="status">{{ t('cleanupPending') }}</p>
  <p v-if="error && !frameImpact" role="alert" class="error">{{ message(error) }}</p>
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
