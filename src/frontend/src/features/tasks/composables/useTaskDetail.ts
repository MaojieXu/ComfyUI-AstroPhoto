import { ref, shallowRef, watch } from 'vue'
import { createMediaService } from '@/api/media/mediaService'
import type { OperationDetailResponse, OperationSummaryResponse } from '@/api/media/mediaTypes'
import { isImportReceipt, type StorageTarget, type TaskBarProps, type TaskReceipt } from '../model/task'
import type { useTaskList } from './useTaskList'

export function useTaskDetail(taskBarProps: TaskBarProps, taskList: ReturnType<typeof useTaskList>) {
  const { taskTarget, busy, open, readTaskPage } = taskList
  const selected = shallowRef<OperationDetailResponse>()
  const receipt = shallowRef<TaskReceipt>()
  const isReselectingSource = ref(false)
  const detailError = shallowRef<unknown>()
  let detailGeneration = 0

  watch(taskTarget, closeDetail)
  watch(open, visible => {
    if (!visible) closeDetail()
  })

  function closeDetail() {
    detailGeneration++
    isReselectingSource.value = false
    selected.value = undefined
    receipt.value = undefined
    detailError.value = undefined
  }

  async function showDetail(operation: OperationSummaryResponse) {
    const generation = ++detailGeneration
    const current = taskTarget.value
    if (!current) return
    if (selected.value?.operation_id !== operation.operation_id) {
      isReselectingSource.value = false
      selected.value = undefined
      receipt.value = undefined
    }
    detailError.value = undefined
    try {
      const api = createMediaService(taskBarProps.owner.client, current)
      let detail: OperationDetailResponse
      let operationReceipt: TaskReceipt
      if (operation.kind === 'import') {
        operationReceipt = await api.importReceipt(operation.operation_id)
        detail = operationReceipt
      } else {
        detail = await api.getOperation(operation.operation_id)
        operationReceipt = detail.result ?? undefined
      }
      if (generation !== detailGeneration || current !== taskTarget.value) return
      if (detail.kind !== operation.kind || detail.operation_id !== operation.operation_id) throw new TypeError('Unexpected operation')
      selected.value = detail
      receipt.value = operationReceipt
    } catch (cause) {
      if (generation === detailGeneration && current === taskTarget.value) detailError.value = cause
    }
  }

  async function loadMoreReceipt() {
    const current = taskTarget.value
    const operation = selected.value
    const existing = receipt.value
    if (!current || !operation || operation.kind !== 'import' || !isImportReceipt(existing)
      || !existing.next_cursor || busy.value) return
    busy.value = true
    detailError.value = undefined
    try {
      const next = await createMediaService(taskBarProps.owner.client, current).importReceipt(operation.operation_id, existing.next_cursor)
      if (taskTarget.value !== current || selected.value !== operation) return
      if (next.kind !== operation.kind || next.operation_id !== operation.operation_id || !isImportReceipt(next))
        throw new TypeError('Unexpected import page')
      selected.value = next
      receipt.value = {
        ...next,
        created: [...existing.created, ...next.created],
        failed: [...existing.failed, ...next.failed],
        remaining: [...existing.remaining, ...next.remaining],
      }
    } catch (cause) {
      if (taskTarget.value === current && selected.value === operation) detailError.value = cause
    } finally {
      if (current === taskTarget.value) busy.value = false
    }
  }

  async function reloadOperation(current: StorageTarget, operation: OperationSummaryResponse) {
    if (taskTarget.value !== current) return
    closeDetail()
    if (open.value) await showDetail(operation)
    await readTaskPage(current)
  }

  async function cancel(operation: OperationSummaryResponse) {
    const current = taskTarget.value
    if (!current || busy.value || !operation.cancellable || operation.kind === 'export') return
    const api = createMediaService(taskBarProps.owner.client, current)
    detailError.value = undefined
    busy.value = true
    try {
      if (operation.kind === 'import') await api.cancelImport(operation.operation_id)
      else await api.cancelStorageOperation(operation.operation_id)
      await reloadOperation(current, operation)
    } catch (cause) {
      if (current === taskTarget.value) detailError.value = cause
    } finally {
      if (current === taskTarget.value) busy.value = false
    }
  }

  async function reconcileStorageOperation(operation: OperationSummaryResponse) {
    const current = taskTarget.value
    if (!current || busy.value || !['restore', 'migration', 'archive'].includes(operation.kind)) return
    busy.value = true
    detailError.value = undefined
    try {
      const reconciledOperation = await createMediaService(taskBarProps.owner.client, current).reconcileStorageOperation(operation.operation_id)
      if (current === taskTarget.value && selected.value?.operation_id === operation.operation_id)
        await reloadOperation(current, reconciledOperation)
    } catch (cause) {
      if (current === taskTarget.value) detailError.value = cause
    } finally {
      if (current === taskTarget.value) busy.value = false
    }
  }

  return {
    selected, receipt, detailError, isReselectingSource,
    showDetail, closeDetail, reloadOperation, loadMoreReceipt, cancel, reconcileStorageOperation,
  }
}
