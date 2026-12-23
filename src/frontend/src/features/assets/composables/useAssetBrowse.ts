import { onScopeDispose, ref, watch, type ComputedRef, type Ref } from 'vue'
import type { ReadState } from '@/runtime/composables/useRuntimeSync'
import type { AssetSort, AssetFilters, AssetPage, MediaType, Owner, Role, Sync } from '../model/types'
import { assetService } from '../services/assetService'

const categories: MediaType[] = ['sequence', 'image', 'video']

export function useAssetBrowse(owner: Owner, sync: Sync, active: Ref<boolean>, browseMedia = true) {
  const query = ref('')
  const sort = ref<AssetSort>('created')
  const direction = ref<'asc' | 'desc'>('desc')
  const frameTypes = ref<string[]>([])
  const roles = ref<Role[]>([])
  const origin = ref<AssetFilters['origin']>()
  const cameraId = ref<number>()
  const primaryOpticsId = ref<number>()
  const setupId = ref<number>()
  const filterIds = ref<number[]>([])
  const parameters = ref<Pick<AssetFilters, 'exposure_s' | 'gain' | 'temperature_c' | 'bin'>>({})
  const capturedFrom = ref<string>()
  const capturedBefore = ref<string>()
  const calibrationStates = ref<string[]>([])
  const visibleTypes = ref<MediaType[]>([])
  const loadMoreBusy = ref<MediaType | null>(null)
  const loadMoreError = ref<Partial<Record<MediaType, unknown>>>({})
  let listRequest: AbortController | undefined
  const listCursors = new Map<MediaType, Set<string>>()
  function resetListPage(kind: MediaType) {
    if (loadMoreBusy.value === kind) {
      listRequest?.abort()
      listRequest = undefined
      loadMoreBusy.value = null
    }
    delete loadMoreError.value[kind]
    listCursors.delete(kind)
  }
  onScopeDispose(() => listRequest?.abort())

  const expanded = ref<string[]>(['sequence'])
  let beforeSearch: string[] | undefined
  const revealed = new Set<MediaType>()
  watch(() => query.value.trim(), term => {
    revealed.clear()
    if (term) {
      beforeSearch ??= [...expanded.value]
      expanded.value = [...beforeSearch]
    } else if (beforeSearch) {
      expanded.value = beforeSearch
      beforeSearch = undefined
    }
  }, { flush: 'sync' })
  const categoriesState = new Map<MediaType, ReturnType<typeof sync.observe<AssetPage>>>()

  function filters(mediaType?: MediaType, after?: string): AssetFilters {
    return {
      ...(mediaType ? { media_type: [mediaType] } : {}), q: query.value.trim(),
      ...(frameTypes.value.length ? { frame_type: [...frameTypes.value] as AssetFilters['frame_type'] } : {}),
      ...(roles.value.length ? { role: [...roles.value] } : {}),
      ...(origin.value ? { origin: origin.value } : {}),
      ...(cameraId.value ? { camera_id: cameraId.value } : {}),
      ...(primaryOpticsId.value ? { primary_optics_id: primaryOpticsId.value } : {}),
      ...(setupId.value ? { equipment_setup_id: setupId.value } : {}),
      ...(filterIds.value.length ? { filter_id: [...filterIds.value] } : {}),
      ...(capturedFrom.value ? { captured_from: capturedFrom.value } : {}),
      ...(capturedBefore.value ? { captured_before: capturedBefore.value } : {}),
      ...(calibrationStates.value.length ? { calibration_state: [...calibrationStates.value] as AssetFilters['calibration_state'] } : {}),
      ...parameters.value,
      sort: sort.value,
      direction: direction.value, limit: 50, ...(after ? { after } : {}),
    }
  }

  const sections = new Map<MediaType, ComputedRef<ReadState<AssetPage>>>()
  const pageFilters = new Map<MediaType, string>()
  let searchTimer: ReturnType<typeof setTimeout> | undefined
  for (const mediaType of browseMedia ? categories : []) {
    const observer = sync.observe<AssetPage>('library', (target, signal) => {
      const query = filters(mediaType)
      pageFilters.set(mediaType, JSON.stringify(query))
      return assetService(owner.client, target).list(query, signal)
    }, { capability: 'assets', mediaType })
    categoriesState.set(mediaType, observer)
    sections.set(mediaType, observer.state)
    watch(observer.state, state => {
      if (state.phase !== 'ready') resetListPage(mediaType)
      else if (state.data.total && query.value.trim() && !revealed.has(mediaType)
        && pageFilters.get(mediaType) === JSON.stringify(filters(mediaType))) {
        // Reveal each matching group once so paging and refresh respect a manual collapse.
        revealed.add(mediaType)
        if (!expanded.value.includes(mediaType)) expanded.value = [...expanded.value, mediaType]
      }
    }, { flush: 'sync' })
    watch(active, (visible, wasVisible) => observer.setVisible(visible, wasVisible === false), { immediate: true })
    onScopeDispose(observer.dispose)
  }
  watch([query, parameters, frameTypes, roles, origin, cameraId, primaryOpticsId, setupId, filterIds, capturedFrom, capturedBefore, calibrationStates], () => {
    if (searchTimer) clearTimeout(searchTimer)
    if (active.value) searchTimer = setTimeout(() => {
      searchTimer = undefined
      refresh()
    }, 180)
  }, { deep: true })
  watch([sort, direction], () => {
    if (searchTimer) clearTimeout(searchTimer)
    if (active.value) refresh()
  })
  onScopeDispose(() => { if (searchTimer) clearTimeout(searchTimer) })

  const data = (kind: MediaType) => {
    const state = sections.get(kind)?.value
    return state?.phase === 'ready' || state?.phase === 'loading' || state?.phase === 'stale' ? state.data : undefined
  }

  function refresh() {
    for (const observer of categoriesState.values()) observer.refresh()
  }

  function clearSearch() {
    query.value = ''
    visibleTypes.value = []
    clearFilters()
  }

  function clearFilters() {
    frameTypes.value = []
    roles.value = []
    origin.value = undefined
    cameraId.value = undefined
    primaryOpticsId.value = undefined
    setupId.value = undefined
    filterIds.value = []
    parameters.value = {}
    capturedFrom.value = undefined
    capturedBefore.value = undefined
    calibrationStates.value = []
  }

  async function loadMore(kind: MediaType) {
    const observer = categoriesState.get(kind)
    const state = sections.get(kind)?.value
    const target = owner.availableStorageTarget('assets')
    if (!active.value || !expanded.value.includes(kind) || !target || !observer || state?.phase !== 'ready' || loadMoreBusy.value || loadMoreError.value[kind]) return
    const current = state.data
    const after = current.next_cursor
    const requestKey = pageFilters.get(kind)
    if (!after || requestKey !== JSON.stringify(filters(kind))) return
    const controller = new AbortController()
    const stillCurrent = () => !controller.signal.aborted && sections.get(kind)?.value === state
      && target === owner.availableStorageTarget('assets') && requestKey === JSON.stringify(filters(kind))
    listRequest = controller
    loadMoreBusy.value = kind
    try {
      const page = await assetService(owner.client, target).list(filters(kind, after), controller.signal)
      if (!stillCurrent()) return
      const seen = listCursors.get(kind) ?? new Set<string>()
      if (page.next_cursor && (page.next_cursor === after || seen.has(page.next_cursor))) throw new TypeError('Repeated asset cursor')
      listCursors.set(kind, seen.add(after))
      const items = new Map(current.items.map(item => [item.id, item]))
      for (const item of page.items) items.set(item.id, item)
      observer.accept({ ...page, items: [...items.values()] })
    } catch (error) {
      if (stillCurrent()) loadMoreError.value[kind] = error
    } finally {
      if (listRequest === controller) {
        listRequest = undefined
        loadMoreBusy.value = null
      }
    }
  }

  function retryLoadMore(kind: MediaType) {
    if (loadMoreBusy.value) return
    delete loadMoreError.value[kind]
    return loadMore(kind)
  }

  // Selection temporarily changes the browser. Restore search expansion as well as the visible rows.
  function snapshot() {
    const fields = [parameters, query, sort, direction, cameraId, setupId, primaryOpticsId, capturedFrom, capturedBefore,
      origin, filterIds, frameTypes, calibrationStates, roles, expanded, visibleTypes]
    const restore = fields.map(field => {
      const original = field.value
      return () => { field.value = original }
    })
    const previous = beforeSearch
    const groups = [...revealed]
    return () => {
      restore.forEach(reset => reset())
      beforeSearch = previous
      revealed.clear()
      for (const group of groups) revealed.add(group)
    }
  }

  return {
    parameters, categories, sections, expanded, visibleTypes, query, sort, direction, frameTypes, roles, origin, filters,
    cameraId, primaryOpticsId, setupId, filterIds, capturedFrom, capturedBefore, calibrationStates,
    snapshot, data, refresh, clearSearch, clearFilters, loadMore, loadMoreBusy, loadMoreError, retryLoadMore,
    retrySection: (kind: MediaType) => categoriesState.get(kind)?.refresh(),
  }
}
