import { computed, shallowReactive, toRaw } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, knownRejection } from '@/api/errors'
import { createMediaService } from '@/api/media/mediaService'
import type { OperationSummaryResponse } from '@/api/media/mediaTypes'
import type { StorageTarget, TaskBarProps } from '../model/task'
import type { useTaskDetail } from './useTaskDetail'
import type { useTaskList } from './useTaskList'

interface PendingRetry {
  originalOperationId: number
  key: string
  operationStatus?: OperationSummaryResponse['status']
}

// Keep only lookup facts across task bar remounts, never source paths or preview tokens.
const retriesByOwner = new WeakMap<TaskBarProps['owner'], Map<string, PendingRetry>>()

export function useImportRetry(
  taskBarProps: TaskBarProps,
  taskList: ReturnType<typeof useTaskList>,
  detail: ReturnType<typeof useTaskDetail>,
) {
  const { t } = useI18n()
  const { taskTarget, busy } = taskList
  const { selected, detailError, isReselectingSource, reloadOperation } = detail
  const importTarget = computed(() => taskBarProps.owner.availableStorageTarget('asset_import'))
  const runtime = toRaw(taskBarProps.owner)
  const retries = retriesByOwner.get(runtime) ?? shallowReactive(new Map<string, PendingRetry>())
  retriesByOwner.set(runtime, retries)
  const retryPending = computed(() => taskTarget.value && retries.get(taskTarget.value.instanceId))
  const retryMessage = computed(() => {
    const pending = retryPending.value
    if (!pending) return ''
    return pending.operationStatus
      ? t('operationStillActive', { id: pending.originalOperationId, status: t('operationStatus_' + pending.operationStatus) })
      : t('retryRequestUnknown', { id: pending.originalOperationId })
  })

  async function retryImport(replacementPlan?: { unit: number; previewId: string }) {
    const current = taskTarget.value
    const operation = selected.value
    if (!current || !operation || operation.kind !== 'import' || !operation.retryable_units.length || retryPending.value || busy.value) return
    if (replacementPlan && (current !== importTarget.value || !operation.retryable_units.includes(replacementPlan.unit))) return
    const retryRequest: PendingRetry = { originalOperationId: operation.operation_id, key: crypto.randomUUID() }
    const units = replacementPlan ? [replacementPlan.unit] : operation.retryable_units
    const api = createMediaService(taskBarProps.owner.client, current)
    busy.value = true
    detailError.value = undefined
    // The response can be lost during a target change. Reserve the original key before sending.
    retries.set(current.instanceId, retryRequest)
    try {
      const accepted = replacementPlan
        ? await api.retryImport(operation.operation_id, units, retryRequest.key, replacementPlan.previewId)
        : await api.retryImport(operation.operation_id, units, retryRequest.key)
      if (accepted.kind !== 'import' || accepted.operation_id !== operation.operation_id)
        throw new TypeError('Unexpected import retry receipt')
      if (current !== taskTarget.value || retries.get(current.instanceId) !== retryRequest) return
      retries.delete(current.instanceId)
      await reloadOperation(current, operation)
    } catch (cause) {
      if (retries.get(current.instanceId) !== retryRequest) return
      if (knownRejection(cause)) {
        retries.delete(current.instanceId)
        if (current !== taskTarget.value) return
        detailError.value = cause
        if (replacementPlan) void api.cancelPreview(replacementPlan.previewId).catch(() => { /* Already consumed or expired. */ })
        if (!replacementPlan && cause instanceof ApiError && cause.code === 'INVALID_REQUEST') isReselectingSource.value = true
      } else if (current === taskTarget.value) {
        await checkRetry(retryRequest, current)
      }
    } finally {
      if (current === taskTarget.value) busy.value = false
    }
  }

  async function checkRetry(retryRequest: PendingRetry, current: StorageTarget) {
    const api = createMediaService(taskBarProps.owner.client, current)
    try {
      const operation = retryRequest.operationStatus
        ? await api.getOperation(retryRequest.originalOperationId)
        : await api.lookup('import', retryRequest.key, retryRequest.originalOperationId)
      if (taskTarget.value !== current || retries.get(current.instanceId) !== retryRequest) return
      if (operation.kind !== 'import' || operation.operation_id !== retryRequest.originalOperationId)
        throw new TypeError('Unexpected import retry lookup')
      if (['completed', 'failed', 'partial', 'blocked', 'cancelled'].includes(operation.status))
        retries.delete(current.instanceId)
      else retries.set(current.instanceId, { ...retryRequest, operationStatus: operation.status })
      await reloadOperation(current, operation)
    } catch (cause) {
      if (current === taskTarget.value) detailError.value = cause
    }
  }

  async function verifyRetry() {
    const retryRequest = retryPending.value
    const current = taskTarget.value
    if (!retryRequest || !current || busy.value) return
    busy.value = true
    detailError.value = undefined
    try {
      await checkRetry(retryRequest, current)
    } finally {
      if (current === taskTarget.value) busy.value = false
    }
  }

  return { importTarget, retryPending, retryMessage, retryImport, verifyRetry }
}
