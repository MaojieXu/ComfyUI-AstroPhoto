import { computed, ref, shallowRef, watch } from 'vue'
import { mediaService } from '@/api/media/mediaService'
import type { ExportReceipt, OperationDetail, OperationSummary } from '@/api/media/mediaTypes'
import { isImportReceipt, type StorageTarget, type TaskBarProps, type TaskReceipt } from '../model/task'
import type { useTaskList } from './useTaskList'

export function useTaskDetail(props: TaskBarProps, list: ReturnType<typeof useTaskList>) {
  const { target, busy, open, readPage } = list
  const exportTarget = computed(() => props.owner.availableStorageTarget('asset_export'))
  const exportVerificationPath = ref('')
  const selected = shallowRef<OperationDetail | ExportReceipt>()
  const receipt = shallowRef<TaskReceipt>()
  const reselect = ref(false)
  const error = shallowRef<unknown>()
  let detailGeneration = 0

  watch(target, closeDetail)
  watch(open, visible => {
    if (!visible) closeDetail()
  })

  function closeDetail() {
    detailGeneration++
    reselect.value = false
    selected.value = undefined
    receipt.value = undefined
    exportVerificationPath.value = ''
    error.value = undefined
  }

  async function showDetail(item: OperationSummary) {
    const generation = ++detailGeneration
    const current = target.value
    if (!current) return
    if (selected.value?.operation_id !== item.operation_id) {
      reselect.value = false
      selected.value = undefined
      receipt.value = undefined
      exportVerificationPath.value = ''
    }
    error.value = undefined
    try {
      const api = mediaService(props.owner.client, current)
      let detail: OperationDetail | ExportReceipt
      let result: TaskReceipt
      if (item.kind === 'import') {
        result = await api.importReceipt(item.operation_id)
        detail = result
      } else if (item.kind === 'export') {
        result = await api.exportOperation(item.operation_id)
        detail = result
      } else {
        detail = await api.operation(item.operation_id)
        result = detail.result ?? undefined
      }
      if (generation !== detailGeneration || current !== target.value) return
      if (detail.kind !== item.kind || detail.operation_id !== item.operation_id) throw new TypeError('Unexpected operation')
      if (!detail.can_verify_export) exportVerificationPath.value = ''
      selected.value = detail
      receipt.value = result
    } catch (cause) {
      if (generation === detailGeneration && current === target.value) error.value = cause
    }
  }

  async function verifyExportResult() {
    const operation = selected.value
    const current = exportTarget.value
    const directory = exportVerificationPath.value.trim()
    if (!operation || operation.kind !== 'export' || operation.status !== 'unconfirmed' || !operation.can_verify_export
      || !current || !directory || busy.value) return
    busy.value = true
    error.value = undefined
    try {
      const api = mediaService(props.owner.client, current)
      const destination = await api.exportDestination(directory)
      if (current !== target.value || current !== exportTarget.value || selected.value !== operation) return
      const result = await api.verifyExport(operation.operation_id, destination.destination)
      if (result.operation_id !== operation.operation_id || result.kind !== 'export'
        || !['queued', 'completed', 'unconfirmed'].includes(result.status))
        throw new TypeError('Invalid export verification receipt')
      await reloadOperation(current, operation)
    } catch (cause) {
      if (current === target.value) error.value = cause
    } finally {
      if (current === target.value) busy.value = false
    }
  }

  async function loadMoreReceipt() {
    const current = target.value
    const operation = selected.value
    const existing = receipt.value
    if (!current || !operation || operation.kind !== 'import' || !isImportReceipt(existing)
      || !existing.next_cursor || busy.value) return
    busy.value = true
    error.value = undefined
    try {
      const next = await mediaService(props.owner.client, current).importReceipt(operation.operation_id, existing.next_cursor)
      if (target.value !== current || selected.value !== operation) return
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
      if (target.value === current && selected.value === operation) error.value = cause
    } finally {
      if (current === target.value) busy.value = false
    }
  }

  async function reloadOperation(current: StorageTarget, item: OperationSummary) {
    if (target.value !== current) return
    closeDetail()
    if (open.value) await showDetail(item)
    await readPage(current)
  }

  async function cancel(item: OperationSummary) {
    const current = target.value
    if (!current || busy.value || !item.cancellable) return
    const api = mediaService(props.owner.client, current)
    error.value = undefined
    busy.value = true
    try {
      if (item.kind === 'import') await api.cancelImport(item.operation_id)
      else if (item.kind === 'export') await api.cancelExport(item.operation_id)
      else return
      await reloadOperation(current, item)
    } catch (cause) {
      if (current === target.value) error.value = cause
    } finally {
      if (current === target.value) busy.value = false
    }
  }

  return {
    selected, receipt, error, reselect, exportTarget, exportVerificationPath,
    showDetail, closeDetail, reloadOperation, verifyExportResult, loadMoreReceipt, cancel,
  }
}
