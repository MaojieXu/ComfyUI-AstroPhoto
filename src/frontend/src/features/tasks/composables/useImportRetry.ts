import { computed, shallowReactive, toRaw } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, knownRejection } from '@/api/errors'
import { mediaService } from '@/api/media/mediaService'
import type { OperationSummary } from '@/api/media/mediaTypes'
import type { StorageTarget, TaskBarProps } from '../model/task'
import type { useTaskDetail } from './useTaskDetail'
import type { useTaskList } from './useTaskList'

interface PendingRetry {
  originalOperationId: number
  key: string
  status?: OperationSummary['status']
}

// Keep only lookup facts across task bar remounts, never source paths or preview tokens.
const retriesByOwner = new WeakMap<TaskBarProps['owner'], Map<string, PendingRetry>>()

export function useImportRetry(
  props: TaskBarProps,
  list: ReturnType<typeof useTaskList>,
  detail: ReturnType<typeof useTaskDetail>,
) {
  const { t } = useI18n()
  const { target, busy } = list
  const { selected, error, reselect, reloadOperation } = detail
  const importTarget = computed(() => props.owner.availableStorageTarget('asset_import'))
  const runtime = toRaw(props.owner)
  const retries = retriesByOwner.get(runtime) ?? shallowReactive(new Map<string, PendingRetry>())
  retriesByOwner.set(runtime, retries)
  const retryPending = computed(() => target.value && retries.get(target.value.instanceId))
  const retryMessage = computed(() => {
    const pending = retryPending.value
    if (!pending) return ''
    return pending.status
      ? t('operationStillActive', { id: pending.originalOperationId, status: t('operationStatus_' + pending.status) })
      : t('retryRequestUnknown', { id: pending.originalOperationId })
  })

  async function retryImport(source?: { unit: number; previewId: string }) {
    const current = target.value
    const operation = selected.value
    if (!current || !operation || operation.kind !== 'import' || !operation.retryable_units.length || retryPending.value || busy.value) return
    if (source && (current !== importTarget.value || !operation.retryable_units.includes(source.unit))) return
    const request: PendingRetry = { originalOperationId: operation.operation_id, key: crypto.randomUUID() }
    const units = source ? [source.unit] : operation.retryable_units
    const api = mediaService(props.owner.client, current)
    busy.value = true
    error.value = undefined
    // The response can be lost during a target change. Reserve the original key before sending.
    retries.set(current.instanceId, request)
    try {
      const accepted = source
        ? await api.retryImport(operation.operation_id, units, request.key, source.previewId)
        : await api.retryImport(operation.operation_id, units, request.key)
      if (accepted.kind !== 'import' || accepted.operation_id !== operation.operation_id)
        throw new TypeError('Unexpected import retry receipt')
      if (current !== target.value || retries.get(current.instanceId) !== request) return
      retries.delete(current.instanceId)
      await reloadOperation(current, operation)
    } catch (cause) {
      if (retries.get(current.instanceId) !== request) return
      if (knownRejection(cause)) {
        retries.delete(current.instanceId)
        if (current !== target.value) return
        error.value = cause
        if (source) void api.cancelPreview(source.previewId).catch(() => { /* Already consumed or expired. */ })
        if (!source && cause instanceof ApiError && cause.code === 'INVALID_REQUEST') reselect.value = true
      } else if (current === target.value) {
        await checkRetry(request, current)
      }
    } finally {
      if (current === target.value) busy.value = false
    }
  }

  async function checkRetry(request: PendingRetry, current: StorageTarget) {
    const api = mediaService(props.owner.client, current)
    try {
      const operation = request.status
        ? await api.operation(request.originalOperationId)
        : await api.lookup('import', request.key, request.originalOperationId)
      if (target.value !== current || retries.get(current.instanceId) !== request) return
      if (operation.kind !== 'import' || operation.operation_id !== request.originalOperationId)
        throw new TypeError('Unexpected import retry lookup')
      if (['completed', 'failed', 'partial', 'blocked', 'cancelled'].includes(operation.status))
        retries.delete(current.instanceId)
      else retries.set(current.instanceId, { ...request, status: operation.status })
      await reloadOperation(current, operation)
    } catch (cause) {
      if (current === target.value) error.value = cause
    }
  }

  async function verifyRetry() {
    const request = retryPending.value
    const current = target.value
    if (!request || !current || busy.value) return
    busy.value = true
    error.value = undefined
    try {
      await checkRetry(request, current)
    } finally {
      if (current === target.value) busy.value = false
    }
  }

  return { importTarget, retryPending, retryMessage, retryImport, verifyRetry }
}
