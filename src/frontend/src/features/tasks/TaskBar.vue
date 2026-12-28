<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import ProgressBar from '@/shared/components/ProgressBar.vue'
import { modelTransferProgress } from '@/api/softwareProducts'
import { computed, inject, onUnmounted, ref, useId, useTemplateRef, watch } from 'vue'
import { confirmKey } from '@/host/types'
import { createMediaService } from '@/api/media/mediaService'
import type { OperationSummaryResponse } from '@/api/media/mediaTypes'
import { useI18n } from 'vue-i18n'
import { operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button } from '@/shared/ui'
import RetrySource from './components/RetrySource.vue'
import RetryStatus from './components/RetryStatus.vue'
import ResumeImportSources from './components/ResumeImportSources.vue'
import TaskDetailDialog from './components/TaskDetailDialog.vue'
import TaskListItem from './components/TaskListItem.vue'
import { useImportRetry } from './composables/useImportRetry'
import { useTaskDetail } from './composables/useTaskDetail'
import { useTaskList } from './composables/useTaskList'
import type { TaskBarProps } from './model/task'
import { canDismissTask } from './model/taskBarVisibility'

const props = defineProps<TaskBarProps>()
const emit = defineEmits<{ openImportedAsset: [assetId: number]; openStorage: [] }>()
const { t } = useI18n({ useScope: 'global' })
const confirmStorageChange = inject(confirmKey, undefined)
const continuationController = new AbortController()
onUnmounted(() => continuationController.abort())
const taskToggle = useTemplateRef('taskToggle')
const taskPanelId = useId()
const reselectOperation = ref<OperationSummaryResponse>()

function openImportedAsset(assetId: number) {
  closeDetail()
  open.value = false
  emit('openImportedAsset', assetId)
}
const taskList = useTaskList(props)
watch(taskList.taskTarget, () => { reselectOperation.value = undefined })
watch(taskList.open, isTaskPanelOpen => { if (!isTaskPanelOpen) reselectOperation.value = undefined })
const {
  open, busy, taskTarget, taskPage, listError, unavailable, summary, refresh, hasVisibilityError, dismissFinishedTask, dismissFinishedTasks,
} = taskList
const detail = useTaskDetail(props, taskList)
const {
  selected, receipt, detailError, isReselectingSource,
  showDetail, closeDetail, loadMoreReceipt, cancel, reconcileStorageOperation,
} = detail
const { importTarget, retryPending, retryMessage, retryImport, verifyRetry } = useImportRetry(props, taskList, detail)
const canDismissFinishedTasks = computed(() => {
  const visibleTaskPage = taskPage.value
  return !!visibleTaskPage && (visibleTaskPage.items.some(taskOperation =>
    taskOperation.operation_id !== retryPending.value?.originalOperationId && canDismissTask(taskOperation))
    || (!!visibleTaskPage.next_cursor && visibleTaskPage.total > visibleTaskPage.active_count))
})

const appendTarget = computed(() => {
  const row = receipt.value
  if (!row || !('added_count' in row) || typeof row.asset_id !== 'number' || typeof row.expected_version !== 'number') return
  return { asset_id: row.asset_id, expected_version: row.expected_version }
})

async function cancelImportTask(importOperation: OperationSummaryResponse) {
  const importLibrary = taskList.taskTarget.value
  if (importOperation.status === 'paused' && !await confirmStorageChange?.(t('cancel'), t('storageCancelPause'))) return
  if (importLibrary === taskList.taskTarget.value) await cancel(importOperation)
}

/** A lost response is reconciled against the original task rather than submitting a second import. */
async function submitPausedImport(importOperation: OperationSummaryResponse, replacementPreviewId?: string) {
  const importLibrary = taskList.taskTarget.value
  if (!importLibrary || !importOperation.can_resume || !importOperation.pause_version || !importOperation.media_type || busy.value) return
  if (importOperation.requires_selection && !replacementPreviewId) {
    reselectOperation.value = importOperation
    return
  }
  busy.value = true
  detailError.value = undefined
  const { signal } = continuationController
  const storageApi = createMediaService(props.owner.client, importLibrary)
  try {
    if (taskList.taskTarget.value !== importLibrary || signal.aborted) return
    const continuedReceipt = await storageApi.continueImport(importOperation.operation_id, importOperation.pause_version, crypto.randomUUID(), replacementPreviewId, signal)
    if (continuedReceipt.operation_id !== importOperation.operation_id) throw new TypeError('Unexpected import receipt')
    reselectOperation.value = undefined
  } catch (continuationError) {
    if (taskList.taskTarget.value === importLibrary && !signal.aborted) detailError.value = continuationError
  } finally {
    if (taskList.taskTarget.value === importLibrary && !signal.aborted) {
      busy.value = false
      await refresh()
    }
  }
}

function formatTaskError(taskError: unknown) {
  return t(operationMessage(taskError, 'taskReadFailed'))
}

function closeTaskPanel() {
  open.value = false
  taskToggle.value?.focus({ preventScroll: true })
}

function closeTaskPanelOnEscape(event: KeyboardEvent) {
  if (!open.value || selected.value || event.defaultPrevented || event.isComposing) return
  event.preventDefault()
  event.stopPropagation()
  closeTaskPanel()
}
</script>

<template>
  <footer class="task-footer" @keydown.esc="closeTaskPanelOnEscape">
    <div v-if="modelTransferProgress" role="status">
      {{ t('productTransfer') }}
      <ProgressBar :progress-label="t('productTransfer')" :completed-count="modelTransferProgress.received"
        :total-count="modelTransferProgress.total" />
    </div>
    <button ref="taskToggle" class="toggle" type="button" :disabled="unavailable" :aria-expanded="open"
      :aria-controls="open ? taskPanelId : undefined" @click="open = !open">
      <i :class="open ? 'icon-[lucide--chevron-down]' : 'icon-[lucide--chevron-right]'" aria-hidden="true" />
      {{ t('tasks') }}
      <span role="status">{{ summary }}</span>
    </button>
    <section v-if="open" :id="taskPanelId" class="task-panel" :aria-label="t('tasks')">
      <header class="task-panel-heading">
        <span>{{ t('tasks') }}</span>
        <Button type="button" size="sm" variant="muted-textonly" :aria-label="t('taskClearFinished')" :title="t('taskClearHint')"
          :disabled="busy || !canDismissFinishedTasks" @click="dismissFinishedTasks(retryPending?.originalOperationId)">{{ t('taskClear') }}</Button>
        <Button type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--refresh-cw]"
          :aria-label="t('refresh')" :title="t('refresh')" :disabled="busy" @click="refresh()" />
        <Button type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--x]"
          :aria-label="t('close')" :title="t('close')" @click="closeTaskPanel" />
      </header>
      <InlineFeedback v-if="hasVisibilityError" severity="error" :message="t('taskVisibilityError')" />
      <InlineFeedback v-if="listError" :severity="taskPage ? 'warning' : 'error'" :message="taskPage ? t('refreshStale') : formatTaskError(listError)"><RequestReference :error="listError" /></InlineFeedback>
      <InlineFeedback v-if="detailError && !selected" severity="error" :message="formatTaskError(detailError)"><RequestReference :error="detailError" /></InlineFeedback>
      <p v-if="busy && !taskPage && !listError" role="status">{{ t('loadingTasks') }}</p>
      <p v-else-if="taskPage && !taskPage.items.length" role="status">{{ t('noTasks') }}</p>
      <RetryStatus v-if="retryPending && !selected" :message="retryMessage" :busy="busy" @verify="verifyRetry" />
      <ul v-if="taskPage?.items.length" class="task-list">
        <template v-for="operation in taskPage.items" :key="operation.operation_id">
          <TaskListItem :operation :busy
            :can-dismiss="operation.operation_id !== retryPending?.originalOperationId && canDismissTask(operation)"
            @open="showDetail(operation)" @cancel="cancelImportTask(operation)" @dismiss="dismissFinishedTask(operation)"
            @continue-import="submitPausedImport(operation)" @open-storage="closeTaskPanel(); emit('openStorage')" />
          <li v-if="reselectOperation?.operation_id === operation.operation_id && operation.can_resume && taskTarget && operation.media_type">
            <ResumeImportSources :api-client="owner.client" :target="taskTarget" :media-type="operation.media_type" :busy
              @close="reselectOperation = undefined" @resume="submitPausedImport(operation, $event)" />
          </li>
        </template>
        <li v-if="taskPage.next_cursor">
          <Button type="button" variant="secondary" size="sm" :disabled="busy" @click="refresh(taskPage.next_cursor)">{{ t('loadMore') }}</Button>
        </li>
      </ul>
      <TaskDetailDialog
        :selected :receipt :busy
        :detail-error="detailError"
        @open-imported-asset="openImportedAsset" @close="closeDetail" @refresh="showDetail" @load-more="loadMoreReceipt"
        @reconcile-storage-operation="reconcileStorageOperation"
      >
        <template #pending>
          <RetryStatus v-if="retryPending" :message="retryMessage" :busy="busy" @verify="verifyRetry" />
        </template>
        <template #retry>
          <template v-if="selected?.kind === 'import' && selected.retryable_units.length">
            <Button v-if="!isReselectingSource" type="button" size="sm" variant="secondary" :disabled="busy || !!retryPending" @click="retryImport()">{{ t('retryFailedItems', { count: selected.retryable_units.length }) }}</Button>
            <template v-if="importTarget">
              <Button type="button" size="sm" variant="secondary" :disabled="busy || !!retryPending" @click="isReselectingSource = !isReselectingSource">
                {{ t(isReselectingSource ? 'back' : 'hostPaths') }}
              </Button>
              <RetrySource v-if="isReselectingSource" :key="selected.operation_id + ':' + selected.retryable_units.join(',')"
                :operation-id="selected.operation_id"
                :api-client="owner.client" :target="importTarget" :units="selected.retryable_units" :append-target="appendTarget" :busy="busy || !!retryPending"
                @retry="retryImport" />
            </template>
          </template>
        </template>
      </TaskDetailDialog>
    </section>
  </footer>
</template>

<style scoped>
.task-footer { position: relative; flex: none; border-top: 1px solid var(--border); }
.toggle { display: flex; width: 100%; padding: 0.5rem 1rem; min-height: 2.5rem; align-items: center; gap: 0.5rem; color: inherit; background: transparent; border: none; }
.toggle:not(:disabled) { cursor: pointer; }
.toggle span { margin-inline-start: auto; color: var(--muted-foreground); min-width: 0; overflow-wrap: anywhere; }
.task-panel {
  position: absolute;
  z-index: 30;
  inset-inline: 0;
  bottom: 100%;
  max-height: min(50vh, 24rem, calc(100cqh - 2.5rem));
  overflow-y: auto;
  scroll-padding-top: 3rem;
  border-top: 1px solid var(--border);
  background: var(--background);
  box-shadow: 0 -.5rem 1.5rem rgb(0 0 0 / .16);
}
/* Comfy-Org/ComfyUI_frontend fd07b733, src/platform/queue/components/QueueOverlayHeader.vue (GPL-3.0).
   Adapted 2026-12-26 for the sidebar's refresh and close actions. */
.task-panel-heading {
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  min-height: 3rem;
  gap: .5rem;
  padding-inline: 1rem .5rem;
  background: var(--background);
  border-bottom: 1px solid var(--border);
}
.task-panel-heading > span { flex: 1; min-width: 0; }
@container (width < 19rem) {
  .task-panel-heading { padding-inline: .5rem; gap: .25rem; }
}
.task-panel > p, .task-panel > .retry-pending { margin: .75rem 1rem; }
.task-list { display: grid; grid-template-columns: minmax(0, 1fr); gap: .25rem; margin: 0; padding: .5rem .75rem .75rem; list-style: none; }
</style>
