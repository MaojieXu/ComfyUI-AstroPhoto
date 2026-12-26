<script setup lang="ts">
import { operationMessage, mediaReason } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { AppendReceipt, OperationSummaryResponse } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import { isImportReceipt, type TaskReceipt } from '../model/task'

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
}>()
const { t, te } = useI18n({ useScope: 'global' })
const taskDialog = ref<HTMLDialogElement>()

watch(() => props.selected, operation => {
  if (!operation) taskDialog.value?.close()
  else if (!taskDialog.value?.open) taskDialog.value?.showModal()
}, { flush: 'post' })

function isAppendReceipt(receipt: unknown): receipt is AppendReceipt {
  return !!receipt && typeof receipt === 'object' && 'added_count' in receipt && 'asset_id' in receipt
    && 'file_count' in receipt && 'row_version' in receipt
}

</script>

<template>
  <dialog ref="taskDialog" class="task-dialog" :aria-label="selected && t('operation_' + selected.kind) + ' #' + selected.operation_id"
    @cancel.prevent="!busy && emit('close')">
    <section v-if="selected" class="task-detail" aria-live="polite">
      <header class="task-panel-heading">
        <h2 class="ap-heading">{{ t('operation_' + selected.kind) }} #{{ selected.operation_id }}</h2>
        <Button type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--x]" :aria-label="t('close')" :disabled="busy" @click="emit('close')" />
      </header>
      <p>{{ t('operationStatus_' + selected.status) }}<span v-if="selected.total !== null"> · {{ selected.processed }} / {{ selected.total }}</span></p>
      <p v-if="detailError" role="alert" class="task-error">{{ t(operationMessage(detailError, 'taskReadFailed')) }} <RequestReference :error="detailError" /></p>
      <p v-else-if="selected.error" role="alert">{{ t(operationMessage(selected.error.code, 'taskProblem')) }}</p>
      <p v-if="selected.cleanup_pending" role="status">{{ t('cleanupPending') }}</p>
      <p v-if="isImportReceipt(receipt)" role="status">{{ t('importReceiptSummary', { created: receipt.created_count, failed: receipt.failed_count, remaining: receipt.remaining_count }) }}</p>
      <p v-else-if="isAppendReceipt(receipt) && receipt.added_count !== null && receipt.file_count !== null" role="status">{{ t('appendReceiptSummary', { added: receipt.added_count, asset: receipt.asset_id, files: receipt.file_count }) }}</p>
      <template v-if="isImportReceipt(receipt)">
        <p v-if="selected.status === 'cancelled'">{{ t('taskCancelledCount', { count: receipt.remaining_count }) }}</p>
        <Button v-if="receipt.created.length === 1 && receipt.created[0]?.asset_id" variant="secondary"
          @click="emit('openImportedAsset', receipt.created[0].asset_id)">{{ t('taskViewImport') }}</Button>
        <details v-else-if="receipt.created.length">
          <summary>{{ t('taskViewImport') }}</summary>
          <template v-for="createdAsset in receipt.created" :key="createdAsset.unit_index">
            <Button v-if="createdAsset.asset_id" variant="secondary" size="sm" @click="emit('openImportedAsset', createdAsset.asset_id)">
              {{ t('taskOpenAsset', { id: createdAsset.asset_id }) }}
            </Button>
          </template>
        </details>
        <details v-if="receipt.failed.length">
          <summary>{{ t('taskFailedFiles') }} ({{ receipt.failed.length }})</summary>
          <p v-for="failedFile in receipt.failed" :key="failedFile.unit_index">
            {{ failedFile.filename || '#' + (failedFile.unit_index + 1) }} · {{ failedFile.reason_code ? t(mediaReason(failedFile.reason_code, te)) : t(operationMessage(failedFile.code || '', 'taskProblem')) }}
          </p>
        </details>
      </template>
      <slot name="pending" />
      <Button v-if="selected.kind === 'import' && isImportReceipt(receipt) && receipt.next_cursor" type="button" size="sm" variant="secondary" :disabled="busy" @click="emit('loadMore')">{{ t('loadMore') }}</Button>
      <slot name="retry" />
      <Button type="button" size="sm" variant="secondary" :disabled="busy" @click="emit('refresh', selected)">{{ t('refresh') }}</Button>
      <details :key="selected.operation_id">
        <summary>{{ t('assetDiagnostics') }}</summary>
        <pre>{{ JSON.stringify({ ...selected, ...receipt, error: selected.error }, null, 2) }}</pre>
      </details>
    </section>
  </dialog>
</template>

<style scoped>
.task-panel-heading { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.task-error { color: var(--destructive); }
.task-dialog { box-sizing: border-box; width: min(32rem, 100vw - 2rem); max-height: 85dvh; margin: auto; padding: 1rem; border: 1px solid var(--border); border-radius: .75rem; color: inherit; background: var(--background); }
.task-dialog::backdrop { background: rgb(0 0 0 / .45); }
.task-detail { display: grid; grid-template-columns: minmax(0, 1fr); gap: .75rem; overflow-wrap: anywhere; }
.task-detail p { margin: 0; }
.task-detail summary { cursor: pointer; color: var(--muted-foreground); }
.task-detail pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: var(--text-xs, 0.75rem); }
</style>
