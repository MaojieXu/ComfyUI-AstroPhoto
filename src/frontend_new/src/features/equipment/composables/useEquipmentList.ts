import { onScopeDispose, ref, shallowRef, watch } from 'vue'
import type { ApiClient } from '@/api/client'
import { equipmentService } from '../services/equipmentService'
import { opticalTrainService } from '../services/opticalTrainService'
import type { ListQuery, Page } from '../model/types'

// The catalog API paginates across categories. Finish the current query before showing totals.
function useCollection<T>(fetchPage: (query: ListQuery, signal: AbortSignal) => Promise<Page<T>>) {
  const items = shallowRef<T[]>([])
  const loading = ref(false)
  const failure = shallowRef<unknown>()
  let current: AbortController | undefined

  async function load(q: string) {
    current?.abort()
    current = new AbortController()
    const { signal } = current
    loading.value = true
    failure.value = undefined
    items.value = []
    const cursors = new Set<string>()
    const rows: T[] = []
    let after: string | undefined
    try {
      do {
        const page = await fetchPage({ q, after, limit: 100 }, signal)
        if (signal.aborted) return
        rows.push(...page.items)
        if (!page.next) break
        if (cursors.has(page.next)) throw new Error('Repeated equipment cursor')
        cursors.add(page.next)
        after = page.next
      } while (after)
      items.value = rows
    } catch (error) {
      if (!signal.aborted) failure.value = error
    } finally {
      if (!signal.aborted) loading.value = false
    }
  }

  const stop = () => current?.abort()
  onScopeDispose(stop)
  return { items, failure, loading, load, stop }
}

export function useEquipmentList(client: ApiClient, trainsAvailable: boolean, devicesAvailable = true) {
  const devices = useCollection(equipmentService(client).list)
  const trains = useCollection(opticalTrainService(client).list)
  const query = ref('')
  let paused = false
  let interrupted = false

  function refresh() {
    if (paused) {
      interrupted = true
      return
    }
    const search = query.value.trim()
    return Promise.all([devicesAvailable && devices.load(search), trainsAvailable && trains.load(search)])
  }
  function pause() {
    paused = true
    interrupted = devices.loading.value || trains.loading.value
    devices.stop()
    trains.stop()
  }
  function resume() {
    paused = false
    if (interrupted) void refresh()
    interrupted = false
  }
  watch(query, refresh, { immediate: true })
  return { query, devices, trains, refresh, pause, resume }
}
