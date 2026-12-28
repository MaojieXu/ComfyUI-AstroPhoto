<script setup lang="ts">
import DisclosureRow from '@/shared/components/DisclosureRow.vue'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { operationMessage, mediaReason } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { computed } from 'vue'
import ResourceDialog from '@/shared/components/ResourceDialog.vue'
import ProgressBar from '@/shared/components/ProgressBar.vue'
import { isRecord } from '@/api/errors'
import { useI18n } from 'vue-i18n'
import type { AppendReceipt, OperationSummaryResponse } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import { getTaskProgressCount, isImportReceipt, type TaskReceipt } from '../model/task'

const props = defineProps<{
  selected?: OperationSummaryResponse
  receipt?: TaskReceipt
  busy: boolean
  detailError?: unknown
}>()
const emit = defineEmits<{
  openImportedAsset: [assetId: number]
  close: []
  loadMore: []
  refresh: [operation: OperationSummaryResponse]
  reconcileStorageOperation: [operation: OperationSummaryResponse]
}>()
const { t, te } = useI18n({ useScope: 'global' })
const storageResultFields = computed<Record<string, unknown>>(() => isRecord(props.receipt) ? props.receipt : {})

const taskCompletedCount = computed(() => props.selected && getTaskProgressCount(props.selected))

function isAppendReceipt(receipt: unknown): receipt is AppendReceipt {
  return !!receipt && typeof receipt === 'object' && 'added_count' in receipt && 'asset_id' in receipt
    && 'file_count' in receipt && 'row_version' in receipt
}

</script>

<template>
  <ResourceDialog v-if="selected" open :title="t('operation_' + selected.kind) + ' #' + selected.operation_id"
    :close-label="t('close')" :is-close-disabled="busy" @close="emit('close')">
    <section class="task-detail" aria-live="polite">
      <p>{{ t('operationStatus_' + selected.status) }}<span v-if="selected.total"> · {{ taskCompletedCount }} / {{ selected.total }}</span></p>
      <ProgressBar v-if="selected.status === 'running' || (selected.status === 'paused' && selected.total)"
        :progress-label="t('operation_' + selected.kind)" :completed-count="taskCompletedCount" :total-count="selected.total" />
      <InlineFeedback v-if="detailError" severity="error" :message="t(operationMessage(detailError, 'taskReadFailed'))"><RequestReference :error="detailError" /></InlineFeedback>
      <InlineFeedback v-else-if="selected.error" severity="error" :message="t(operationMessage(selected.error.code, 'taskProblem'))" />
      <p v-if="selected.cleanup_pending" role="status">{{ t('cleanupPending') }}</p>
      <p v-if="isImportReceipt(receipt)" role="status">{{ t('importReceiptSummary', { created: receipt.created_count, failed: receipt.failed_count, remaining: receipt.remaining_count }) }}</p>
      <p v-else-if="isAppendReceipt(receipt) && receipt.added_count !== null && receipt.file_count !== null" role="status">{{ t('appendReceiptSummary', { added: receipt.added_count, asset: receipt.asset_id, files: receipt.file_count }) }}</p>
      <template v-if="isImportReceipt(receipt)">
        <p v-if="selected.status === 'cancelled'">{{ t('taskCancelledCount', { count: receipt.remaining_count }) }}</p>
        <Button v-if="receipt.created.length === 1 && receipt.created[0]?.asset_id" variant="secondary"
          @click="emit('openImportedAsset', receipt.created[0].asset_id)">{{ t('taskViewImport') }}</Button>
        <details v-else-if="receipt.created.length">
          <DisclosureRow>{{ t('taskViewImport') }}</DisclosureRow>
          <template v-for="createdAsset in receipt.created" :key="createdAsset.unit_index">
            <Button v-if="createdAsset.asset_id" variant="secondary" size="sm" @click="emit('openImportedAsset', createdAsset.asset_id)">
              {{ t('taskOpenAsset', { id: createdAsset.asset_id }) }}
            </Button>
          </template>
        </details>
        <details v-if="receipt.failed.length">
          <DisclosureRow :count="receipt.failed.length">{{ t('taskFailedFiles') }}</DisclosureRow>
          <p v-for="failedFile in receipt.failed" :key="failedFile.unit_index">
            {{ failedFile.filename || '#' + (failedFile.unit_index + 1) }} · {{ failedFile.reason_code ? t(mediaReason(failedFile.reason_code, te)) : t(operationMessage(failedFile.code || '', 'taskProblem')) }}
          </p>
        </details>
      </template>
      <p v-if="selected.kind === 'migration' && Array.isArray(storageResultFields.moved_ids)">
        {{ t('storageMigrationResult', {
          moved: storageResultFields.moved_ids.length,
          remaining: Math.max(0, (selected.total ?? 0) - storageResultFields.moved_ids.length),
          pending: Array.isArray(storageResultFields.pending_ids) ? storageResultFields.pending_ids.length : 0,
        }) }}
      </p>
      <template v-if="selected.kind === 'archive' && typeof storageResultFields.archived_count === 'number'">
        <p>{{ t('archiveResult', { completed: storageResultFields.archived_count, remaining: storageResultFields.remaining_count ?? 0 }) }}</p>
        <p v-if="Array.isArray(storageResultFields.failed_files)">{{ storageResultFields.failed_files.join(', ') }}</p>
      </template>
      <p v-if="selected.kind === 'restore' && storageResultFields.verified && typeof storageResultFields.restored_path === 'string'">
        {{ t('backupDirectoryResult') }} · {{ storageResultFields.restored_path }}
      </p>
      <p v-else-if="selected.kind === 'restore' && ['blocked', 'unconfirmed'].includes(selected.status) && typeof storageResultFields.restored_path === 'string'">
        {{ t('backupRecoveryUnconfirmed') }} · {{ storageResultFields.restored_path }}
      </p>
      <Button v-if="selected.kind === 'restore' && selected.status === 'unconfirmed'" type="button" size="sm"
        variant="secondary" :disabled="busy" @click="emit('reconcileStorageOperation', selected)">{{ t('backupRecoveryVerify') }}</Button>
      <Button v-if="['migration', 'archive'].includes(selected.kind) && !['running', 'queued'].includes(selected.status)
        && (selected.cleanup_pending || selected.status === 'unconfirmed')" type="button" size="sm"
        variant="secondary" :disabled="busy" @click="emit('reconcileStorageOperation', selected)">{{ t('storageRecheckCleanup') }}</Button>
      <slot name="pending" />
      <Button v-if="selected.kind === 'import' && isImportReceipt(receipt) && receipt.next_cursor" type="button" size="sm" variant="secondary" :disabled="busy" @click="emit('loadMore')">{{ t('loadMore') }}</Button>
      <slot name="retry" />
      <Button type="button" size="sm" variant="secondary" :disabled="busy" @click="emit('refresh', selected)">{{ t('refresh') }}</Button>
      <details :key="selected.operation_id">
        <DisclosureRow>{{ t('assetDiagnostics') }}</DisclosureRow>
        <pre>{{ JSON.stringify({ ...selected, ...receipt, error: selected.error }, null, 2) }}</pre>
      </details>
    </section>
  </ResourceDialog>
</template>

<style scoped>
.task-detail { display: grid; grid-template-columns: minmax(0, 1fr); gap: .75rem; overflow-wrap: anywhere; }
.task-detail p { margin: 0; }
.task-detail pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: var(--text-xs, 0.75rem); }
</style>
