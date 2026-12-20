import { computed, onActivated, onDeactivated, onScopeDispose, ref, shallowReactive, shallowRef, watch } from 'vue'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { projectService } from '../services/projectService'
import type { ProjectDetail, ProjectFilters, ProjectQuery } from '../model/projects'

export type Owner = ReturnType<typeof useRuntimeStatus>
export type Sync = ReturnType<typeof useRuntimeSync>

export function useProjects(owner: Owner, sync: Sync) {
  const active = ref(true)
  onActivated(() => { active.value = true })
  onDeactivated(() => { active.value = false })
  const instance = ref(owner.state.value.snapshot?.storage?.instance_id)
  const target = computed(() => owner.availableStorageTarget('projects'))
  const selected = ref<number>()
  const search = ref('')
  const term = ref('')
  const filters = ref<ProjectFilters>({})
  const sort = ref<ProjectQuery['sort']>('updated')
  const direction = ref<ProjectQuery['direction']>('desc')
  const query = computed(() => ({ ...filters.value, q: term.value, sort: sort.value, direction: direction.value }))
  const morePending = ref(false)
  const moreError = shallowRef<unknown>()
  let request: AbortController | undefined
  const options = { capability: 'projects' }
  const list = sync.observe('library', (bound, signal) =>
    projectService(owner.client, bound).list(query.value, signal), options)
  const page = computed(() => list.state.value.phase === 'ready' ? list.state.value.data : undefined)
  const expanded = ref<string[]>([])
  const details = shallowReactive(new Map<number, ReturnType<typeof sync.observe<ProjectDetail>>>())
  const requested = computed(() => {
    const keys = new Set(expanded.value)
    const ids = new Set(page.value?.items.filter(row => keys.has('project/' + row.id)).map(row => row.id))
    if (selected.value) ids.add(selected.value)
    return ids
  })
  const state = computed(() => selected.value ? details.get(selected.value)?.state.value : list.state.value)
  function record(id: number) {
    const current = details.get(id)?.state.value
    return current && current.phase !== 'unavailable' ? current.data : undefined
  }
  function ready(id: number) {
    return !!target.value && details.get(id)?.state.value.phase === 'ready'
  }

  function resetMore() {
    request?.abort()
    request = undefined
    morePending.value = false
    moreError.value = undefined
  }

  async function more() {
    const bound = target.value
    const current = page.value
    if (!bound || !current?.next_cursor || request) return
    const controller = new AbortController()
    request = controller
    morePending.value = true
    moreError.value = undefined
    try {
      const next = await projectService(owner.client, bound).list(query.value, controller.signal, current.next_cursor)
      if (request === controller && current === page.value && target.value === bound)
        list.accept({ ...next, items: [...current.items, ...next.items] })
    } catch (error) {
      if (request === controller && target.value === bound) moreError.value = error
    } finally {
      if (request === controller) {
        morePending.value = false
        request = undefined
      }
    }
  }

  watch(page, resetMore, { flush: 'sync' })
  watch(query, () => {
    resetMore()
    list.setVisible(false)
    list.refresh()
    list.setVisible(active.value)
  })
  watch(active, visible => list.setVisible(visible, true), { immediate: true })
  watch([requested, active], ([ids, visible]) => {
    for (const [id, reader] of details) {
      if (ids.has(id) || (!term.value && list.state.value.phase === 'loading')) continue
      reader.dispose()
      details.delete(id)
    }
    for (const id of ids) {
      if (!details.has(id)) details.set(id, sync.observe('library', (bound, signal) =>
        projectService(owner.client, bound).get(id, signal), options))
    }
    for (const reader of details.values()) reader.setVisible(visible, true)
  }, { immediate: true })

  watch(() => owner.state.value.snapshot?.storage?.instance_id, next => {
    if (!next || next === instance.value) return
    instance.value = next
    selected.value = undefined
    expanded.value = []
    search.value = term.value = ''
    filters.value = {}
    sort.value = 'updated'
    direction.value = 'desc'
  }, { flush: 'sync' })

  onScopeDispose(() => {
    resetMore()
    list.dispose()
    for (const reader of details.values()) reader.dispose()
  })
  function retry() {
    if (selected.value) details.get(selected.value)?.refresh()
    else list.refresh()
  }
  return { active, selected, search, term, filters, sort, direction, page, state, record, target, instance, ready, expanded, details, more, morePending, moreError, retry }
}
