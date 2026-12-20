<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button } from '@/shared/ui'
import RetrySource from './components/RetrySource.vue'
import RetryStatus from './components/RetryStatus.vue'
import TaskDetailDialog from './components/TaskDetailDialog.vue'
import { useImportRetry } from './composables/useImportRetry'
import { useTaskDetail } from './composables/useTaskDetail'
import { useTaskList } from './composables/useTaskList'
import type { TaskBarProps } from './model/task'

const props = defineProps<TaskBarProps>()
const { t } = useI18n()
const list = useTaskList(props)
const { open, busy, page, listError, unavailable, summary, refresh } = list
const detail = useTaskDetail(props, list)
const {
  selected, receipt, error, reselect, exportTarget, exportVerificationPath,
  showDetail, closeDetail, verifyExportResult, loadMoreReceipt, cancel,
} = detail
const { importTarget, retryPending, retryMessage, retryImport, verifyRetry } = useImportRetry(props, list, detail)

const appendTarget = computed(() => {
  const row = receipt.value
  if (!row || !('added_count' in row) || typeof row.asset_id !== 'number' || typeof row.expected_version !== 'number') return
  return { asset_id: row.asset_id, expected_version: row.expected_version }
})

function message(value: unknown) {
  return t(operationMessage(value, 'taskReadFailed'))
}
</script>

<template>
  <footer class="task-footer">
    <button class="toggle" type="button" :disabled="unavailable" :aria-expanded="open" @click="open = !open">
      <i :class="open ? 'icon-[lucide--chevron-down]' : 'icon-[lucide--chevron-right]'" aria-hidden="true" />
      {{ t('tasks') }}
      <span role="status">{{ summary }}</span>
    </button>
    <section v-if="open" class="task-panel" :aria-label="t('tasks')">
      <header class="task-panel-heading">
        <strong>{{ t('tasks') }}</strong>
        <Button type="button" size="icon" variant="muted-textonly" :aria-label="t('refresh')" :disabled="busy" @click="refresh()">
          <i class="icon-[lucide--refresh-cw]" aria-hidden="true" />
        </Button>
      </header>
      <p v-if="listError" role="alert" class="task-error">{{ page ? t('refreshStale') : message(listError) }} <RequestReference :error="listError" /></p>
      <p v-if="error && !selected" role="alert" class="task-error">{{ message(error) }} <RequestReference :error /></p>
      <p v-if="busy && !page && !listError" role="status">{{ t('loadingTasks') }}</p>
      <p v-else-if="page && !page.items.length" role="status">{{ t('noTasks') }}</p>
      <RetryStatus v-if="retryPending && !selected" :message="retryMessage" :busy="busy" @verify="verifyRetry" />
      <ul v-if="page?.items.length" class="task-list">
        <li v-for="item in page.items" :key="item.operation_id" class="task-item">
          <button type="button" class="task-open" aria-haspopup="dialog" @click="showDetail(item)">
            <strong>{{ t('operation_' + item.kind) }} #{{ item.operation_id }}</strong>
            <span :class="{ 'task-error': item.error }">{{ t('operationStatus_' + item.status) }}</span>
            <span v-if="item.total !== null" class="task-progress">{{ item.processed }} / {{ item.total }}</span>
          </button>
          <Button v-if="item.cancellable && (item.kind === 'import' || item.kind === 'export')" type="button" size="sm" variant="muted-textonly" :disabled="busy" @click="cancel(item)">{{ t('cancel') }}</Button>
        </li>
        <li v-if="page.next_cursor">
          <Button type="button" variant="secondary" size="sm" :disabled="busy" @click="refresh(page.next_cursor)">{{ t('loadMore') }}</Button>
        </li>
      </ul>
      <TaskDetailDialog
        v-model:export-verification-path="exportVerificationPath"
        :selected :receipt :busy :can-verify-export="!!exportTarget"
        :error
        @close="closeDetail" @refresh="showDetail" @load-more="loadMoreReceipt" @verify-export="verifyExportResult"
      >
        <template #pending>
          <RetryStatus v-if="retryPending" :message="retryMessage" :busy="busy" @verify="verifyRetry" />
        </template>
        <template #retry>
          <template v-if="selected?.kind === 'import' && selected.retryable_units.length">
            <Button v-if="!reselect" type="button" size="sm" variant="secondary" :disabled="busy || !!retryPending" @click="retryImport()">{{ t('retryFailedItems', { count: selected.retryable_units.length }) }}</Button>
            <template v-if="importTarget">
              <Button type="button" size="sm" variant="secondary" :disabled="busy || !!retryPending" @click="reselect = !reselect">
                {{ t(reselect ? 'back' : 'hostPaths') }}
              </Button>
              <RetrySource v-if="reselect" :key="selected.operation_id + ':' + selected.retryable_units.join(',')"
                :operation-id="selected.operation_id"
                :client="owner.client" :target="importTarget" :units="selected.retryable_units" :append-target="appendTarget" :busy="busy || !!retryPending"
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
.task-panel { position: absolute; z-index: 30; inset-inline: 0; bottom: 100%; max-height: min(50vh, 24rem); overflow: auto; padding: 0.75rem; border-top: 1px solid var(--border); background: var(--background); box-shadow: 0 -0.5rem 1.5rem rgb(0 0 0 / 0.16); }
.task-panel-heading, .task-item { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.task-list { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0.375rem; padding: 0; list-style: none; }
.task-open { display: flex; flex-wrap: wrap; align-items: baseline; flex: 1; gap: .125rem .5rem; min-width: 0; padding: .5rem; text-align: start; color: inherit; background: transparent; border: 0; cursor: pointer; border-radius: .375rem; overflow-wrap: anywhere; }
.task-open:hover { background: var(--muted); }
.task-open strong { font-weight: 500; }
.task-progress { margin-inline-start: auto; font-variant-numeric: tabular-nums; color: var(--muted-foreground); }
.task-error { color: var(--destructive); }
</style>
