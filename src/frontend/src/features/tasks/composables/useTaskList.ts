import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { createMediaService } from '@/api/media/mediaService'
import type { OperationPageResponse, OperationSummaryResponse } from '@/api/media/mediaTypes'
import type { StorageTarget, TaskBarProps } from '../model/task'
import {
  canDismissTask, readDismissedTaskVersions, saveDismissedTaskVersions, selectVisibleTaskPage,
  buildTaskVisibilityKey, type DismissedTaskVersions,
} from '../model/taskBarVisibility'

const taskPageSize = 50
const historyPageSize = 200

export function useTaskList(taskBarProps: TaskBarProps) {
  const { t } = useI18n()
  const isDisposed = ref(false)
  const taskTarget = computed(() => isDisposed.value ? undefined : taskBarProps.owner.availableStorageTarget('tasks'))
  const open = ref(false)
  const busy = ref(false)
  const taskPage = shallowRef<OperationPageResponse>()
  const dismissedVersions = shallowRef<DismissedTaskVersions>(new Map())
  const hasVisibilityError = ref(false)
  const visibleTaskPage = computed(() => taskPage.value && selectVisibleTaskPage(taskPage.value, dismissedVersions.value))
  const listError = shallowRef<unknown>()
  let listController: AbortController | undefined
  let timer: ReturnType<typeof setInterval> | undefined

  const activeCount = computed(() => taskPage.value?.active_count ?? 0)
  const unavailable = computed(() => !taskTarget.value)
  const summary = computed(() => {
    if (unavailable.value) return t('disabledCapability')
    if (visibleTaskPage.value) return t('taskSummary', { count: activeCount.value, total: visibleTaskPage.value.total })
    return listError.value ? t('taskReadFailed') : t('loadingTasks')
  })

  function loadTaskVisibility() {
    const libraryId = taskTarget.value?.instanceId
    try {
      dismissedVersions.value = libraryId ? readDismissedTaskVersions(libraryId) : new Map()
      hasVisibilityError.value = false
    } catch {
      dismissedVersions.value = new Map()
      hasVisibilityError.value = true
    }
  }

  function reloadTaskVisibility(event: StorageEvent) {
    const libraryId = taskTarget.value?.instanceId
    if (!libraryId || (event.key && event.key !== buildTaskVisibilityKey(libraryId))) return
    loadTaskVisibility()
    void refresh()
  }

  function saveTaskVisibility(libraryTarget: StorageTarget, finishedTaskVersions: DismissedTaskVersions) {
    if (taskTarget.value !== libraryTarget) return
    try {
      const updatedVersions = new Map(dismissedVersions.value)
      for (const [operationId, receiptVersion] of finishedTaskVersions) updatedVersions.set(operationId, receiptVersion)
      saveDismissedTaskVersions(libraryTarget.instanceId, updatedVersions)
      dismissedVersions.value = updatedVersions
      hasVisibilityError.value = false
    } catch {
      hasVisibilityError.value = true
    }
  }

  function dismissFinishedTask(operation: OperationSummaryResponse) {
    const libraryTarget = taskTarget.value
    if (!libraryTarget || busy.value || !canDismissTask(operation) || !visibleTaskPage.value?.items.includes(operation)) return
    saveTaskVisibility(libraryTarget, new Map([[operation.operation_id, operation.updated_at_utc]]))
    const remainingPage = visibleTaskPage.value
    if (!remainingPage.items.length && remainingPage.next_cursor) void refresh(remainingPage.next_cursor)
  }

  async function dismissFinishedTasks(retrySourceOperationId?: number) {
    const libraryTarget = taskTarget.value
    const firstTaskPage = visibleTaskPage.value
    if (!libraryTarget || busy.value || !firstTaskPage) return
    busy.value = true
    const dismissalController = new AbortController()
    listController = dismissalController
    try {
      const taskService = createMediaService(taskBarProps.owner.client, libraryTarget)
      const finishedTaskVersions: DismissedTaskVersions = new Map()
      const visitedTaskCursors = new Set<string>()
      let historyPage = firstTaskPage
      while (true) {
        for (const taskOperation of historyPage.items) {
          if (taskOperation.operation_id !== retrySourceOperationId && canDismissTask(taskOperation))
            finishedTaskVersions.set(taskOperation.operation_id, taskOperation.updated_at_utc)
        }
        const nextCursor = historyPage.next_cursor
        if (!nextCursor) break
        if (visitedTaskCursors.has(nextCursor)) throw new TypeError('Repeated task history cursor')
        visitedTaskCursors.add(nextCursor)
        historyPage = await taskService.listOperations(
          { operationView: 'all', after: nextCursor, limit: historyPageSize }, dismissalController.signal,
        )
        if (dismissalController.signal.aborted || taskTarget.value !== libraryTarget) return
      }
      // Hide task versions only after every page has been read successfully.
      saveTaskVisibility(libraryTarget, finishedTaskVersions)
      if (firstTaskPage.next_cursor) await readTaskPage(libraryTarget)
    } catch (cause) {
      if (taskTarget.value === libraryTarget && !dismissalController.signal.aborted) listError.value = cause
    } finally {
      if (listController === dismissalController) listController = undefined
      if (taskTarget.value === libraryTarget) busy.value = false
    }
  }

  function stopPolling() {
    if (timer) clearInterval(timer)
    timer = undefined
  }

  async function refresh(after?: string) {
    const current = taskTarget.value
    if (!current || busy.value) return
    busy.value = true
    try {
      await readTaskPage(current, after)
    } finally {
      if (current === taskTarget.value) busy.value = false
    }
  }

  // A write keeps controls locked while its detail and list are read back.
  async function readTaskPage(current: StorageTarget, after?: string) {
    if (current !== taskTarget.value) return
    listController?.abort()
    const requestController = new AbortController()
    listController = requestController
    try {
      const api = createMediaService(taskBarProps.owner.client, current)
      let responsePage = await api.listOperations({ operationView: 'all', limit: taskPageSize, ...(after ? { after } : {}) }, requestController.signal)
      // A page of dismissed history must not hide the next visible task or an older running job.
      const seenCursors = new Set<string>()
      while (dismissedVersions.value.size && responsePage.next_cursor) {
        const visiblePage = selectVisibleTaskPage(responsePage, dismissedVersions.value)
        const loadedCount = after ? visibleTaskPage.value?.items.length ?? 0 : 0
        if (visiblePage.items.length || visiblePage.total <= loadedCount) break
        if (seenCursors.has(responsePage.next_cursor)) throw new TypeError('Repeated task history cursor')
        seenCursors.add(responsePage.next_cursor)
        requestController.signal.throwIfAborted()
        responsePage = await api.listOperations(
          { operationView: 'all', limit: historyPageSize, after: responsePage.next_cursor }, requestController.signal,
        )
      }
      if (listController === requestController && taskTarget.value === current) {
        listError.value = undefined
        const previous = taskPage.value
        if (after && previous?.next_cursor === after) {
          const seenOperationIds = new Set(previous.items.map(operation => operation.operation_id))
          taskPage.value = { ...responsePage, items: [...previous.items, ...responsePage.items.filter(operation => !seenOperationIds.has(operation.operation_id))] }
        } else if (!after && previous && previous.items.length > taskPageSize && responsePage.items.length === taskPageSize
          && previous.items[0]?.operation_id === responsePage.items[0]?.operation_id) {
          // Only poll the newest page. Read older tasks again when the user opens them.
          taskPage.value = { ...responsePage, items: [...responsePage.items, ...previous.items.slice(taskPageSize)], next_cursor: previous.next_cursor }
        } else taskPage.value = responsePage
      }
    } catch (cause) {
      if (listController === requestController && taskTarget.value === current) {
        listError.value = cause
        if (cause instanceof ApiError && cause.code === 'TARGET_INSTANCE_MISMATCH') taskBarProps.sync.checkIdentity()
      }
    } finally {
      if (listController === requestController) listController = undefined
    }
  }

  function schedule() {
    stopPolling()
    if (!taskTarget.value || document.visibilityState === 'hidden') return
    const pollingDelayMs = open.value ? 2500 : activeCount.value ? 10000 : 60000
    timer = setInterval(() => { void refresh() }, pollingDelayMs)
  }

  function updatePollingForVisibility() {
    if (document.visibilityState === 'hidden') stopPolling()
    else {
      void refresh()
      schedule()
    }
  }

  watch([taskTarget, open], ([current], [previous]) => {
    if (current !== previous) {
      stopPolling()
      taskPage.value = undefined
      loadTaskVisibility()
      listError.value = undefined
      listController?.abort()
      listController = undefined
      busy.value = false
    }
    if (!current) return
    void refresh()
    schedule()
  })
  watch(() => taskBarProps.refreshKey, () => { void refresh() })
  watch(activeCount, schedule)
  onMounted(() => {
    loadTaskVisibility()
    window.addEventListener('storage', reloadTaskVisibility)
    document.addEventListener('visibilitychange', updatePollingForVisibility)
    if (taskTarget.value) {
      void refresh()
      schedule()
    }
  })
  onUnmounted(() => {
    isDisposed.value = true
    window.removeEventListener('storage', reloadTaskVisibility)
    stopPolling()
    listController?.abort()
    document.removeEventListener('visibilitychange', updatePollingForVisibility)
  })

  return {
    taskTarget, open, busy, taskPage: visibleTaskPage, listError, unavailable, summary, refresh, readTaskPage,
    hasVisibilityError, dismissFinishedTask, dismissFinishedTasks,
  }
}
