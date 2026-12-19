import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { mediaService } from '@/api/media/mediaService'
import type { OperationPage } from '@/api/media/mediaTypes'
import type { StorageTarget, TaskBarProps } from '../model/task'

export function useTaskList(props: TaskBarProps) {
  const { t } = useI18n()
  const disposed = ref(false)
  const target = computed(() => disposed.value ? undefined : props.owner.availableStorageTarget('tasks'))
  const open = ref(false)
  const busy = ref(false)
  const page = shallowRef<OperationPage>()
  const listError = shallowRef<unknown>()
  let controller: AbortController | undefined
  let timer: ReturnType<typeof setInterval> | undefined

  const activeCount = computed(() => page.value?.active_count ?? 0)
  const unavailable = computed(() => !target.value)
  const summary = computed(() => {
    if (unavailable.value) return t('disabledCapability')
    if (page.value) return t('taskSummary', { count: activeCount.value, total: page.value.total })
    return listError.value ? t('taskReadFailed') : t('loadingTasks')
  })

  function stopPolling() {
    if (timer) clearInterval(timer)
    timer = undefined
  }

  async function refresh(after?: string) {
    const current = target.value
    if (!current || busy.value) return
    busy.value = true
    try {
      await readPage(current, after)
    } finally {
      if (current === target.value) busy.value = false
    }
  }

  // A write keeps controls locked while its detail and list are read back.
  async function readPage(current: StorageTarget, after?: string) {
    if (current !== target.value) return
    controller?.abort()
    const requestController = new AbortController()
    controller = requestController
    try {
      const api = mediaService(props.owner.client, current)
      const result = await api.operations({ view: 'all', limit: 50, ...(after ? { after } : {}) }, requestController.signal)
      if (controller === requestController && target.value === current) {
        listError.value = undefined
        const previous = page.value
        if (after && previous?.next_cursor === after) {
          const seen = new Set(previous.items.map(item => item.operation_id))
          page.value = { ...result, items: [...previous.items, ...result.items.filter(item => !seen.has(item.operation_id))] }
        } else if (!after && previous && previous.items.length > 50 && result.items.length === 50
          && previous.items[0]?.operation_id === result.items[0]?.operation_id) {
          // Only poll the newest page. Read older tasks again when the user opens them.
          page.value = { ...result, items: [...result.items, ...previous.items.slice(50)], next_cursor: previous.next_cursor }
        } else page.value = result
      }
    } catch (cause) {
      if (controller === requestController && target.value === current) {
        listError.value = cause
        if (cause instanceof ApiError && cause.code === 'TARGET_INSTANCE_MISMATCH') props.sync.checkIdentity()
      }
    } finally {
      if (controller === requestController) controller = undefined
    }
  }

  function schedule() {
    stopPolling()
    if (!target.value || document.visibilityState === 'hidden') return
    const delay = open.value ? 2500 : activeCount.value ? 10000 : 60000
    timer = setInterval(() => { void refresh() }, delay)
  }

  function visibilityChanged() {
    if (document.visibilityState === 'hidden') stopPolling()
    else {
      void refresh()
      schedule()
    }
  }

  watch([target, open], ([current], [previous]) => {
    if (current !== previous) {
      stopPolling()
      page.value = undefined
      listError.value = undefined
      controller?.abort()
      controller = undefined
      busy.value = false
    }
    if (!current) return
    void refresh()
    schedule()
  })
  watch(() => props.refreshKey, () => { void refresh() })
  watch(activeCount, schedule)
  onMounted(() => {
    document.addEventListener('visibilitychange', visibilityChanged)
    if (target.value) {
      void refresh()
      schedule()
    }
  })
  onUnmounted(() => {
    disposed.value = true
    stopPolling()
    controller?.abort()
    document.removeEventListener('visibilitychange', visibilityChanged)
  })

  return { target, open, busy, page, listError, unavailable, summary, refresh, readPage }
}
