<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, knownRejection } from '@/api/errors'
import { Button, Input, Menu, type MenuItem } from '@/shared/ui'
import type { AssetDetail, AssetFile, Owner, Sync } from '../model/types'
import type { AssetDeletionImpact, OperationDetail } from '@/api/media/mediaTypes'
import { useAssetFileReceipts } from '../composables/useAssetFileReceipts'
import { mediaService } from '@/api/media/mediaService'

const props = defineProps<{ asset: AssetDetail; files: AssetFile[]; owner: Owner; sync: Sync }>()
const emit = defineEmits<{ deleted: [cleanupPending: boolean]; operationAccepted: [operationId: number] }>()
const { t } = useI18n()
const busy = ref(false)
const failure = ref<unknown>()
const folderMessage = ref('')
const impact = ref<AssetDeletionImpact>()
const action = ref<'delete' | 'export' | 'repair'>()
const dialog = ref<HTMLDialogElement>()
const actions = ref<HTMLElement>()
const missingFiles = computed(() => props.files.filter(file => file.read_state === 'missing'))
const items = computed<MenuItem[]>(() => {
  const entries: MenuItem[] = []
  if (props.owner.availableStorageTarget('asset_open_folder'))
    entries.push({ label: t('openFolder'), icon: 'icon-[lucide--folder-open]', command: openFolder })
  if (!props.owner.availableStorageTarget('tasks')) return entries
  if (props.owner.availableStorageTarget('asset_export'))
    entries.push({ label: t('assetExport_' + props.asset.media_type), icon: 'icon-[lucide--folder-output]', command: () => begin('export') })
  if (props.owner.availableStorageTarget('asset_repair') && missingFiles.value.length)
    entries.push({ label: t('operation_repair'), icon: 'icon-[lucide--file-check]', command: () => begin('repair') })
  if (props.owner.availableStorageTarget('asset_delete')) {
    if (entries.length) entries.push({ separator: true })
    entries.push({ label: t('deleteAsset'), icon: 'icon-[lucide--trash-2]', variant: 'destructive', command: () => begin('delete') })
  }
  return entries
})
const exportPath = ref('')
const destination = ref<{ destination: string; display_name: string; expires_at_utc: string }>()
const repairPath = ref<Record<number, string>>({})
const receipts = useAssetFileReceipts(props.owner, props.sync)
const pending = computed(() => receipts.visible.value.find(item =>
  item.assetId === props.asset.id && item.frameId === undefined))
const blocked = computed(() => !!pending.value || receipts.visible.value.some(item =>
  item.assetId === props.asset.id && item.kind === 'delete'))

function begin(kind: NonNullable<typeof action.value>) {
  if (busy.value || blocked.value) return
  failure.value = undefined
  folderMessage.value = ''
  action.value = kind
  if (kind === 'delete') void inspectDelete()
}

function dismiss() {
  if (busy.value) return
  failure.value = undefined
  action.value = undefined
}

watch(action, value => {
  if (value) dialog.value?.showModal()
  else {
    dialog.value?.close()
    impact.value = undefined
    destination.value = undefined
    actions.value?.querySelector<HTMLButtonElement>('.more-actions')?.focus()
  }
}, { flush: 'post' })

function api() {
  const target = props.owner.availableStorageTarget('assets')
  if (!target) throw new Error('Asset storage is unavailable')
  return mediaService(props.owner.client, target)
}

function errorText(value: unknown) {
  if (value instanceof ApiError) return value.code
  return t('assetRequestFailed')
}

async function openFolder() {
  if (!props.owner.availableStorageTarget('asset_open_folder') || busy.value) return
  busy.value = true
  failure.value = undefined
  folderMessage.value = ''
  try {
    const result = await api().openFolder(props.asset.id)
    folderMessage.value = result.opened ? t('folderOpened') : t('folderUnavailable')
  } catch (cause) {
    failure.value = cause
  } finally {
    busy.value = false
  }
}

async function inspectDelete() {
  if (!props.owner.availableStorageTarget('asset_delete') || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value) return
  busy.value = true
  failure.value = undefined
  impact.value = undefined
  try {
    impact.value = await api().deletionImpact(props.asset.id)
  } catch (cause) {
    failure.value = cause
  } finally {
    busy.value = false
  }
}

async function deleteAsset() {
  const preview = impact.value
  const target = props.owner.availableStorageTarget('asset_delete')
  if (!target || !props.owner.availableStorageTarget('tasks') || blocked.value || !preview?.allowed
    || !preview.confirmation || busy.value || preview.asset_id !== props.asset.id || preview.row_version !== props.asset.row_version) return
  busy.value = true
  failure.value = undefined
  const request = receipts.begin(target, props.asset, 'delete')
  const { key } = request
  try {
    const receipt = await mediaService(props.owner.client, target).deleteAsset(props.asset.id, preview.row_version, preview.confirmation, key)
    action.value = undefined
    if (!receipt.deleted) {
      impact.value = undefined
      receipts.finish(request, receipt.operation_id)
      emit('operationAccepted', receipt.operation_id)
      return
    }
    receipts.finish(request)
    impact.value = undefined
    emit('deleted', receipt.cleanup_pending)
    emit('operationAccepted', receipt.operation_id)
    props.sync.invalidateScope('library')
  } catch (cause) {
    failure.value = cause
    if (!knownRejection(cause)) action.value = undefined
    reconcile(await receipts.recover(request, cause))
  } finally {
    busy.value = false
  }
}

async function prepareDestination() {
  if (!props.owner.availableStorageTarget('asset_export') || !props.owner.availableStorageTarget('tasks') || blocked.value || busy.value || !exportPath.value.trim()) return
  busy.value = true
  failure.value = undefined
  destination.value = undefined
  try {
    destination.value = await api().exportDestination(exportPath.value.trim())
  } catch (cause) {
    failure.value = cause
  } finally {
    busy.value = false
  }
}

async function exportAsset() {
  const target = props.owner.availableStorageTarget('asset_export')
  if (!target || !props.owner.availableStorageTarget('tasks') || blocked.value || !destination.value || busy.value) return
  busy.value = true
  failure.value = undefined
  const request = receipts.begin(target, props.asset, 'export')
  const { key } = request
  try {
    const accepted = await mediaService(props.owner.client, target).exportAsset(
      props.asset.id, props.asset.row_version, destination.value.destination, key,
    )
    receipts.finish(request)
    destination.value = undefined
    exportPath.value = ''
    action.value = undefined
    emit('operationAccepted', accepted.operation_id)
  } catch (cause) {
    failure.value = cause
    if (!knownRejection(cause)) action.value = undefined
    reconcile(await receipts.recover(request, cause))
  } finally {
    busy.value = false
  }
}

async function repair(file: AssetFile) {
  const target = props.owner.availableStorageTarget('asset_repair')
  const path = repairPath.value[file.file_id]?.trim()
  if (!target || !props.owner.availableStorageTarget('tasks') || blocked.value || !path || busy.value) return
  busy.value = true
  failure.value = undefined
  const request = receipts.begin(target, props.asset, 'repair')
  const { key } = request
  try {
    const accepted = await mediaService(props.owner.client, target).repairFile(
      props.asset.id, file.file_id, props.asset.row_version, path, key,
    )
    receipts.finish(request)
    repairPath.value = { ...repairPath.value, [file.file_id]: '' }
    action.value = undefined
    emit('operationAccepted', accepted.operation_id)
  } catch (cause) {
    failure.value = cause
    if (!knownRejection(cause)) action.value = undefined
    reconcile(await receipts.recover(request, cause))
  } finally {
    busy.value = false
  }
}

async function verifyPending() {
  const request = pending.value
  if (!request || busy.value) return
  failure.value = undefined
  reconcile(await receipts.verify(request))
}

function reconcile(operation?: OperationDetail) {
  if (!operation) return
  failure.value = undefined
  if (operation.kind === 'delete' && operation.status === 'completed') {
    emit('deleted', operation.cleanup_pending)
  } else if (operation.kind === 'export') {
    exportPath.value = ''
  } else if (operation.kind === 'repair') {
    repairPath.value = {}
  }
  emit('operationAccepted', operation.operation_id)
}
</script>

<template>
  <section ref="actions" class="asset-management-actions">
    <div v-if="items.length" class="asset-action-row">
      <Menu :items align="end">
        <template #trigger>
          <Button type="button" class="more-actions" size="icon" :title="t('moreActions')" :aria-label="t('moreActions')" variant="muted-textonly" icon="icon-[lucide--ellipsis]"
            :disabled="busy || blocked" />
        </template>
      </Menu>
    </div>

    <dialog ref="dialog" class="action-dialog" :aria-label="action && t('operation_' + action)" @cancel.prevent="dismiss">
      <div v-if="action" class="action-content">
        <header>
          <h2 class="ap-heading">{{ action === 'delete' ? t('deleteAsset') : t('operation_' + action) }}</h2>
          <p>{{ asset.name }}</p>
        </header>
        <template v-if="action === 'export'">
          <p v-if="destination">{{ t('exportToDirectory', { name: destination.display_name }) }}</p>
          <label v-else>{{ t('exportDirectory') }}<Input v-model="exportPath" :disabled="busy" :placeholder="t('absoluteLocalDirectory')" /></label>
        </template>
        <template v-else-if="action === 'repair'">
          <div v-for="file in missingFiles" :key="file.file_id" class="repair-item">
            <label>{{ t('repairFile', { name: file.name }) }}<Input v-model="repairPath[file.file_id]" :disabled="busy" :placeholder="t('absoluteLocalFile')" /></label>
            <Button type="button" size="md" variant="secondary" :disabled="busy || !repairPath[file.file_id]?.trim()" @click="repair(file)">{{ t('checkAndRepair') }}</Button>
          </div>
        </template>
        <template v-else-if="impact">
          <p>{{ t('deleteImpactSummary', { files: impact.managed_file_count, bytes: impact.estimated_bytes }) }}</p>
          <ul v-if="impact.blockers.length" role="alert"><li v-for="blocker in impact.blockers" :key="blocker">{{ blocker }}</li></ul>
          <template v-if="impact.references.length">
            <p>{{ t('affectedReferences', { count: impact.references.length }) }}</p>
            <ul><li v-for="item in impact.references" :key="item.relation + item.id">{{ item.name }}</li></ul>
          </template>
          <p v-if="impact.row_version !== asset.row_version || impact.asset_id !== asset.id" role="alert">{{ t('staleData') }}</p>
          <p v-else-if="impact.allowed" role="alert">{{ t('permanentDeleteWarning') }}</p>
        </template>
        <p v-else-if="busy" role="status">{{ t('loading') }}</p>
        <p v-if="failure" role="alert" class="asset-action-error">{{ errorText(failure) }}</p>
        <footer class="asset-action-row">
          <Button type="button" size="md" variant="muted-textonly" :disabled="busy" @click="dismiss">{{ t('cancel') }}</Button>
          <template v-if="action === 'export'">
            <Button v-if="destination" type="button" size="md" :disabled="busy" @click="exportAsset">{{ t('confirmExport') }}</Button>
            <Button v-else type="button" size="md" :disabled="busy || !exportPath.trim()" @click="prepareDestination">{{ t('checkExportDirectory') }}</Button>
          </template>
          <Button v-else-if="impact?.allowed && impact.confirmation" type="button" size="md" variant="destructive"
            :disabled="busy || impact.row_version !== asset.row_version || impact.asset_id !== asset.id" @click="deleteAsset">{{ t('confirmPermanentDelete') }}</Button>
        </footer>
      </div>
    </dialog>
    <div v-if="pending" class="asset-impact" role="alert">
      <p v-if="pending.operationId && pending.status">{{ t('operationStillActive', { id: pending.operationId, status: t('operationStatus_' + pending.status) }) }}</p>
      <p v-else-if="pending.operationId">{{ t('operationAcceptedNeedsCheck', { id: pending.operationId }) }}</p>
      <p v-else>{{ t('operationResultUnknown') }}</p>
      <p v-if="pending.failed" role="alert">{{ t('assetRequestFailed') }}</p>
      <Button type="button" size="sm" variant="secondary" :disabled="busy || pending.busy" @click="verifyPending">{{ t('checkOperationStatus') }}</Button>
    </div>
    <p v-if="folderMessage" role="status">{{ folderMessage }}</p>
    <p v-if="failure && !action" role="alert" class="asset-action-error">{{ errorText(failure) }}</p>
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
