import { computed, onScopeDispose, ref, shallowReactive, watch, type Ref } from 'vue'
import { ApiError } from '@/api/errors'
import { groups, type Group, type Section } from '../model/equipmentTree'
import type { Device, EquipmentSetup, ListQuery, Owner, Page, SetupDetail, Sync } from '../model/types'
import { equipmentService } from '../services/equipmentService'
import { equipmentSetupService } from '../services/equipmentSetupService'

type Rows = Page<Device | EquipmentSetup>
const allGroups = () => Object.fromEntries(groups.map(group => [group, true]))

export function useEquipmentList(owner: Owner, sync: Sync, visible: Ref<boolean>, covered?: Ref<boolean>) {
  const query = ref('')
  const status = ref<NonNullable<ListQuery['status']>>('active')
  const sort = ref<'created' | 'name'>('created')
  const direction = ref<'asc' | 'desc'>('desc')
  const filters = ref(allGroups())
  const manual = ref<string[]>([])
  const matches = ref<string[]>([])
  const expanded = computed({
    get: () => query.value ? matches.value : manual.value,
    set: keys => { (query.value ? matches : manual).value = keys },
  })
  function find(text: string) {
    query.value = text.trim()
    if (query.value) matches.value = [...groups]
  }
  let instance = owner.state.value.snapshot?.storage.instance_id
  watch(() => owner.state.value.snapshot?.storage.instance_id, id => {
    if (!id || instance === id) return
    if (instance) {
      find('')
      status.value = 'active'
      filters.value = allGroups()
      manual.value = []
      matches.value = []
    }
    instance = id
  })

  function collection(group: Group) {
    let append: Rows | undefined
    const observer = sync.observe<Rows>('equipment', async (target, signal) => {
      // Only an explicit load-more action may use a cursor. Notifications always restart the query.
      const previous = append
      append = undefined
      const params: ListQuery = { q: query.value, status: status.value,
        sort: sort.value, direction: direction.value }
      const load = (after?: string): Promise<Rows> => group === 'combinations'
        ? equipmentSetupService(owner.client, target).list({ ...params, after }, signal)
        : equipmentService(owner.client, target).list({ ...params, after, type: group }, signal)
      failedAppend = false
      if (!previous?.next_cursor || appendGeneration !== sync.changeCount('equipment')) return load()
      try {
        const page = await load(previous.next_cursor)
        if (page.next_cursor === previous.next_cursor) throw new TypeError('Repeated equipment cursor')
        const rows = new Map(previous.items.map(item => [item.id, item]))
        for (const item of page.items) rows.set(item.id, item)
        return { ...page, items: [...rows.values()] }
      } catch (error) {
        if (error instanceof ApiError && error.status === 422 && error.fields?.after === 'invalid_cursor')
          return load()
        failedAppend = true
        throw error
      }
    }, { capability: group === 'combinations' ? 'equipment_setups' : 'equipment' })
    const changed = ref(false)
    let failedAppend = false
    let appendGeneration = 0
    const section = computed<Section>(() => {
      const state = observer.state.value
      return { group, loading: state.phase === 'loading',
        page: state.phase === 'failed' && !changed.value && !failedAppend && state.data
          ? { ...state.data, next_cursor: null }
          : state.phase === 'unavailable' || (changed.value && state.phase !== 'ready') ? undefined : state.data,
        error: state.phase === 'failed' ? state.error : undefined }
    })
    watch(observer.state, state => {
      if (state.phase === 'ready') changed.value = failedAppend = false
      if (state.phase === 'unavailable' || state.phase === 'stale') {
        append = undefined
        failedAppend = false
      }
    }, { flush: 'sync' })
    watch([query, status, sort, direction, visible, () => filters.value[group], () => covered?.value], (next, before) => {
      const same = before.length > 0 && next.slice(0, 6).every((value, i) => value === before[i])
      if (next.slice(0, 4).some((value, i) => value !== before[i])) changed.value = true
      append = undefined
      failedAppend = false
      observer.setVisible(false)
      if (!same && covered?.value) observer.refresh()
      observer.setVisible(visible.value && filters.value[group] && !covered?.value, same)
    }, { immediate: true })
    onScopeDispose(observer.dispose)
    function load(more = false) {
      if (section.value.loading || (more && !section.value.page?.next_cursor)) return
      append = more || failedAppend ? section.value.page : undefined
      appendGeneration = sync.changeCount('equipment')
      observer.refresh()
    }
    return { group, section, load, refresh: observer.refresh }
  }

  const collections = groups.map(collection)
  const sections = computed(() => collections.filter(c => filters.value[c.group]).map(c => c.section.value))
  function load(group: Group, more = false) {
    collections.find(c => c.group === group)?.load(more)
  }
  function refresh() {
    for (const c of collections) c.refresh()
  }
  return { sections, query, filters, status, sort, direction, expanded, find, load, refresh }
}

export function useSetupDetails(owner: Owner, sync: Sync, ids: Ref<number[]>, visible: Ref<boolean>, foreground: Ref<number | null | undefined>) {
  function observe(id: number) {
    return sync.observe<SetupDetail>('equipment',
      (target, signal) => equipmentSetupService(owner.client, target).detail(id, signal),
      { capability: 'equipment_setups' })
  }
  const entries = shallowReactive(new Map<number, ReturnType<typeof observe>>())
  watch([ids, visible, foreground], ([wanted, active, current], previous) => {
    const keep = new Set(wanted)
    for (const [id, observer] of entries) {
      if (keep.has(id)) continue
      observer.dispose()
      entries.delete(id)
    }
    for (const id of keep) {
      if (!entries.has(id)) entries.set(id, observe(id))
      const observer = entries.get(id)!
      observer.setVisible(active && (current === null || current === id), previous[1] === active)
      if (!active) observer.refresh()
    }
  }, { immediate: true })
  onScopeDispose(() => entries.forEach(entry => entry.dispose()))
  function accept(record: SetupDetail) {
    const entry = entries.get(record.id) ?? observe(record.id)
    entries.set(record.id, entry)
    entry.setVisible(visible.value)
    entry.accept(record)
  }
  function get(id: number) {
    const state = entries.get(id)?.state.value
    if (state?.phase === 'failed' && (!state.data || (state.error instanceof ApiError && state.error.status === 404)))
      return 'failed'
    if (state && state.phase !== 'unavailable') return state.data
  }
  function error(id: number) {
    const state = entries.get(id)?.state.value
    return state?.phase === 'failed' ? state.error : undefined
  }
  function ready(id: number) {
    return entries.get(id)?.state.value.phase === 'ready'
  }
  function refreshMember(deviceId: number) {
    for (const [id, observer] of entries) {
      const setup = get(id)
      if (setup && setup !== 'failed' && setup.components.some(item => item.equipment.id === deviceId))
        observer.refresh()
    }
  }
  return { get, ready, error, accept, refreshMember, retry: (id: number) => entries.get(id)?.refresh() }
}
