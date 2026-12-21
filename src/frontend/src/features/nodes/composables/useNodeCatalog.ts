import { available } from '@/api/software'
import { computed, inject, onActivated, onDeactivated, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { catalogKey, type CatalogNode } from '@/host/nodeCatalog'
import { buildTree, collectFolderKeys } from '../model/nodeTree'
import type { NodeLibraryItem } from '../model/types'
import zhCategories from '../../../../../../locales/zh/main.json'
import zhDefinitions from '../../../../../../locales/zh/nodeDefs.json'

const categories: Record<string, string> = zhCategories.nodeCategories
const labels: Record<string, { display_name?: string }> = zhDefinitions
const originalCategories = new Map(Object.entries(categories).map(([key, label]) => [label, key]))
const sortKey = 'AstroPhoto.NodeLibrary.SortBy'
const source = (node: CatalogNode) => node.categories[0] ?? 'AstroPhoto'

export function useNodeCatalog() {
  const { locale } = useI18n()
  const catalog = inject(catalogKey)!
  const nodes = shallowRef<CatalogNode[]>([])
  const loading = ref(false)
  const initialLoad = computed(() => loading.value && !nodes.value.length)
  const failed = ref(false)
  const searchQuery = ref('')
  const expanded = ref<string[]>([])
  const matches = ref<string[]>([])
  const nodeFilters = ref<Record<string, boolean>>({})
  const sortOrder = ref<'original' | 'name'>(localStorage.getItem(sortKey) === 'name' ? 'name' : 'original')
  const direction = ref<'asc' | 'desc'>(localStorage.getItem(sortKey + '.direction') === 'desc' ? 'desc' : 'asc')
  watch([sortOrder, direction], ([field, order]) => {
    localStorage.setItem(sortKey, field)
    localStorage.setItem(sortKey + '.direction', order)
  })
  let current: AbortController | undefined
  let active = false

  function apply(data: CatalogNode[]) {
    // ComfyUI may localize categories before delivering the registration hook.
    nodes.value = data.map(node => ({
      ...node, categories: node.categories.map(key => originalCategories.get(key) ?? key),
    }))
    const sources = new Set(nodes.value.map(source))
    const filtered = Object.keys(nodeFilters.value).filter(key => nodeFilters.value[key] && sources.has(key))
    const all = Object.values(nodeFilters.value).every(Boolean) || !filtered.length
    nodeFilters.value = Object.fromEntries([...sources].map(key => [key, all || filtered.includes(key)]))
    failed.value = false
  }

  async function refresh() {
    if (loading.value) return
    current = new AbortController()
    const { signal } = current
    loading.value = true
    failed.value = false
    try {
      const data = await catalog.load(signal)
      if (signal.aborted) return
      current = undefined
      catalog.snapshot.value = data
    } catch {
      if (!signal.aborted) failed.value = true
    } finally {
      if (!signal.aborted) loading.value = false
    }
  }

  const categoryLabel = (key: string) => locale.value === 'zh' ? categories[key] ?? key : key
  const nodeFilterLabels = computed(() => Object.fromEntries(Object.keys(nodeFilters.value).map(key => [key, categoryLabel(key)])))
  const visible = computed<NodeLibraryItem[]>(() => {
    const term = searchQuery.value.trim().toLowerCase()
    return nodes.value.flatMap(node => {
      if (!available(node.id) || !nodeFilters.value[source(node)]) return []
      const label = locale.value === 'zh' ? labels[node.id]?.display_name || node.title : node.title
      const path = node.categories.map(categoryLabel)
      if (term && ![label, node.title, node.id, ...path, ...node.categories, ...node.aliases]
        .some(value => value.toLowerCase().includes(term))) return []
      return [{ ...node, label }]
    })
  })
  const root = computed(() =>
    buildTree(visible.value, 'all', sortOrder.value === 'name' ? direction.value : undefined, categoryLabel),
  )
  watch(root, tree => { matches.value = collectFolderKeys(tree) })
  const expandedKeys = computed({
    get: () => searchQuery.value.trim() ? matches.value : expanded.value,
    set: value => { (searchQuery.value.trim() ? matches : expanded).value = value },
  })
  function stop() {
    current?.abort()
    current = undefined
    loading.value = false
  }
  watch(catalog.snapshot, data => {
    stop()
    if (data) apply(data)
    else {
      nodes.value = []
      if (active) void refresh()
    }
  }, { immediate: true, flush: 'sync' })
  onActivated(() => {
    active = true
    if (!catalog.snapshot.value) void refresh()
  })
  onDeactivated(() => {
    active = false
    stop()
  })
  onScopeDispose(stop)

  return {
    initialLoad, failed, refresh, searchQuery, nodeFilters, nodeFilterLabels,
    sortOrder, direction, visible, root, expandedKeys,
  }
}
