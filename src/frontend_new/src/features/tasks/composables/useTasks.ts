import { computed, onMounted, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'
import type { ApiClient } from '@/api/client'
import { fetchTasks } from '../services/taskService'

export function useTasks(client: ApiClient, enabled: Ref<boolean>) {
  const jobs = shallowRef<Awaited<ReturnType<typeof fetchTasks>>>([])
  const active = computed(() => jobs.value.filter(job => job.active).length)
  const status = ref<'loading' | 'ready' | 'failed'>('loading')
  let timer: ReturnType<typeof setTimeout> | undefined
  let request: AbortController | undefined

  function stop() {
    clearTimeout(timer)
    request?.abort()
    request = undefined
  }

  async function refresh() {
    clearTimeout(timer)
    if (!enabled.value || document.hidden) return stop()
    if (request) return
    request = new AbortController()
    const { signal } = request
    try {
      const result = await fetchTasks(client, signal)
      if (signal.aborted) return
      jobs.value = result
      status.value = 'ready'
    } catch {
      if (!signal.aborted) status.value = 'failed'
    } finally {
      if (!signal.aborted) {
        request = undefined
        // Recent operations include completed history. Only poll rapidly for active imports.
        timer = setTimeout(refresh, status.value === 'ready' && active.value ? 2000 : 30000)
      }
    }
  }

  watch(enabled, available => {
    if (available) void refresh()
    else {
      stop()
      jobs.value = []
    }
  })
  onMounted(() => {
    document.addEventListener('visibilitychange', refresh)
    void refresh()
  })
  onScopeDispose(() => {
    document.removeEventListener('visibilitychange', refresh)
    stop()
  })
  return { jobs, status, active, refresh }
}
