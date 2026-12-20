<script setup lang="ts">
import { operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { AppendReceipt, ExportReceipt, OperationSummary } from '@/api/media/mediaTypes'
import { Button, Input } from '@/shared/ui'
import { isImportReceipt, type TaskReceipt } from '../model/task'

const props = defineProps<{
  selected?: OperationSummary
  receipt?: TaskReceipt
  busy: boolean
  error?: unknown
  canVerifyExport: boolean
}>()
const emit = defineEmits<{
  close: []
  verifyExport: []
  loadMore: []
  refresh: [operation: OperationSummary]
}>()
const exportVerificationPath = defineModel<string>('exportVerificationPath', { required: true })
const { t } = useI18n()
const dialog = ref<HTMLDialogElement>()

watch(() => props.selected, item => {
  if (!item) dialog.value?.close()
  else if (!dialog.value?.open) dialog.value?.showModal()
}, { flush: 'post' })

function isAppendReceipt(value: unknown): value is AppendReceipt {
  return !!value && typeof value === 'object' && 'added_count' in value && 'asset_id' in value
    && 'file_count' in value && 'row_version' in value
}

function isExportReceipt(value: unknown): value is ExportReceipt {
  return !!value && typeof value === 'object' && 'copied_count' in value && 'verified_bytes' in value && 'file_count' in value
}
</script>

<template>
  <dialog ref="dialog" class="task-dialog" :aria-label="selected && t('operation_' + selected.kind) + ' #' + selected.operation_id"
    @cancel.prevent="!busy && emit('close')">
    <section v-if="selected" class="task-detail" aria-live="polite">
      <header class="task-panel-heading">
        <h2 class="ap-heading">{{ t('operation_' + selected.kind) }} #{{ selected.operation_id }}</h2>
        <Button type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--x]" :aria-label="t('close')" :disabled="busy" @click="emit('close')" />
      </header>
      <p>{{ t('operationStatus_' + selected.status) }}<span v-if="selected.total !== null"> · {{ selected.processed }} / {{ selected.total }}</span></p>
      <p v-if="error" role="alert" class="task-error">{{ t(operationMessage(error, 'taskReadFailed')) }} <RequestReference :error /></p>
      <p v-else-if="selected.error" role="alert">{{ t(operationMessage(selected.error.code, 'taskProblem')) }}</p>
      <p v-if="selected.cleanup_pending" role="status">{{ t('cleanupPending') }}</p>
      <p v-if="isImportReceipt(receipt)" role="status">{{ t('importReceiptSummary', { created: receipt.created_count, failed: receipt.failed_count, remaining: receipt.remaining_count }) }}</p>
      <p v-if="isImportReceipt(receipt) && receipt.project_skipped_count" role="alert">{{ t('projectSkipped', { count: receipt.project_skipped_count }) }}</p>
      <p v-else-if="isAppendReceipt(receipt) && receipt.added_count !== null && receipt.file_count !== null" role="status">{{ t('appendReceiptSummary', { added: receipt.added_count, asset: receipt.asset_id, files: receipt.file_count }) }}</p>
      <p v-else-if="isExportReceipt(receipt)" role="status">{{ t('exportReceiptSummary', { copied: receipt.copied_count, files: receipt.file_count, bytes: receipt.verified_bytes }) }}</p>
      <slot name="pending" />
      <section v-if="selected.kind === 'export' && selected.status === 'unconfirmed' && selected.can_verify_export && canVerifyExport" class="export-verification">
        <p>{{ t('exportVerificationHelp') }}</p>
        <label>{{ t('verifyExportDirectory') }}<Input v-model="exportVerificationPath" :placeholder="t('absoluteLocalDirectory')" /></label>
        <Button type="button" size="sm" variant="secondary" :disabled="busy || !exportVerificationPath.trim()" @click="emit('verifyExport')">
          {{ t('verifyExportResult') }}
        </Button>
      </section>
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
.export-verification { display: grid; gap: 0.5rem; margin-block: 0.75rem; }
.export-verification label { display: grid; gap: 0.25rem; }
.task-detail pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: var(--text-xs, 0.75rem); }
</style>
