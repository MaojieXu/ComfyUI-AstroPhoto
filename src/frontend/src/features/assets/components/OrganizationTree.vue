<script lang="ts">
import type { AssetFilters, AssetSummary, Owner, Sync } from '../model/types'
import type { useAssetLibrary } from '../composables/useAssetLibrary'

export interface OrganizationGroup {
  key: string
  label: string
  pending?: boolean
  retry?: () => void
  count?: number
  // A project displays distinct assets across its subtree but queries only direct members.
  directCount?: number
  filters?: AssetFilters
  children?: OrganizationGroup[]
}
</script>

<script setup lang="ts">
import { computed, nextTick, onScopeDispose, ref, shallowReactive, shallowRef, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import ResourcePreview from '@/shared/components/comfyui/ResourcePreview.vue'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'
import { useSequenceBranches } from '../composables/useSequenceTree'
import type { AssetFile, AssetPage } from '../model/types'
import { assetService } from '../services/assetService'
import AssetPreviewCard from './AssetPreviewCard.vue'

const props = defineProps<{
  owner: Owner
  sync: Sync
  library: ReturnType<typeof useAssetLibrary>
  active: boolean
  previewDisabled?: boolean
  groups: OrganizationGroup[]
  treeLabel?: string
}>()
const slots = defineSlots<{
  groupPreview?(props: { group: OrganizationGroup }): unknown
  groupActions?(props: { group: OrganizationGroup }): unknown
  assetActions?(props: { group: OrganizationGroup; asset: AssetSummary; open: () => void }): unknown
}>()
const { t } = useI18n()
const { library, owner, sync } = props
const expanded = defineModel<string[]>('expanded', { default: () => [] })
const keys = computed(() => new Set(expanded.value))
const supported = computed(() => !!owner.availableStorageTarget('assets'))

function observeGroup(filters: AssetFilters) {
  const query = { limit: 50, ...filters }
  const observer = sync.observe<AssetPage>('library', (target, signal) =>
    assetService(owner.client, target).list(query, signal), { capability: 'assets' })
  const request = shallowRef<AbortController>()
  const failed = ref(false)
  const cursors = new Set<string>()
  function cancel() {
    request.value?.abort()
    request.value = undefined
    failed.value = false
    cursors.clear()
  }
  const stop = watch(observer.state, state => {
    if (state.phase !== 'ready') cancel()
  }, { flush: 'sync' })
  async function more() {
    const state = observer.state.value
    const target = owner.availableStorageTarget('assets')
    if (state.phase !== 'ready' || !state.data.next_cursor || !target || request.value) return
    const after = state.data.next_cursor
    const controller = new AbortController()
    request.value = controller
    failed.value = false
    try {
      const page = await assetService(owner.client, target).list({ ...query, after }, controller.signal)
      if (controller.signal.aborted || target !== owner.availableStorageTarget('assets')) return
      if (page.next_cursor && (page.next_cursor === after || cursors.has(page.next_cursor))) throw new Error('Repeated asset cursor')
      cursors.add(after)
      const items = new Map(state.data.items.map(asset => [asset.id, asset]))
      for (const item of page.items) items.set(item.id, item)
      observer.accept({ ...page, items: [...items.values()] })
    } catch {
      if (!controller.signal.aborted) failed.value = true
    } finally {
      if (request.value === controller) request.value = undefined
    }
  }
  return {
    ...observer, request, failed, more, signature: JSON.stringify(filters),
    dispose() { stop(); cancel(); observer.dispose() },
  }
}

const branchesByGroup = shallowReactive(new Map<string, ReturnType<typeof observeGroup>>())
function memberQuery(group: OrganizationGroup) {
  return (group.directCount ?? group.count) === 0 ? undefined : group.filters
}
const queries = computed(() => {
  const result = new Map<string, AssetFilters>()
  function visit(group: OrganizationGroup) {
    if (!keys.value.has(group.key)) return
    const filters = memberQuery(group)
    if (filters) result.set(group.key, { ...filters })
    group.children?.forEach(visit)
  }
  props.groups.forEach(visit)
  return result
})
watch([queries, () => props.active], ([queries, active]) => {
  for (const [key, branch] of branchesByGroup) {
    if (branch.signature === JSON.stringify(queries.get(key))) continue
    branch.dispose()
    branchesByGroup.delete(key)
  }
  for (const [key, filters] of queries) {
    const branch = branchesByGroup.get(key) ?? observeGroup(filters)
    branchesByGroup.set(key, branch)
    branch.setVisible(active, true)
  }
}, { immediate: true })
onScopeDispose(() => { for (const branch of branchesByGroup.values()) branch.dispose() })

function assetKey(group: string, id: number) { return group + '/asset/' + id }
const sequences = useSequenceBranches(owner, library, computed(() => {
  const items = new Map<string, AssetSummary>()
  for (const [group, branch] of branchesByGroup) {
    const state = branch.state.value
    if (state.phase === 'unavailable') continue
    for (const asset of state.data?.items ?? []) {
      const key = assetKey(group, asset.id)
      if (asset.media_type === 'sequence' && keys.value.has(key)) items.set(key, asset)
    }
  }
  return items
}))

interface Row {
  group?: OrganizationGroup
  asset?: AssetSummary
  count?: number
  frame?: { file: AssetFile; ordinal: number }
  action?: () => void
}
type Node = TreeEntry<Row>
const icons = { sequence: 'icon-[lucide--images]', image: 'icon-[lucide--image]', video: 'icon-[lucide--film]' }
function status(key: string, label: string, action?: () => void): Node {
  return { key: key + '/status', label: t(label), icon: 'icon-[lucide--ellipsis]', type: 'node', data: { action } }
}
function frames(key: string, asset: AssetSummary): Node[] {
  const branch = sequences.branches.get(key)
  const rows: Node[] = (branch?.page?.items ?? []).map((file, index) => ({
    key: key + '/frame/' + file.file_id, label: file.name, type: 'node', icon: icons.image,
    data: { asset, frame: { file, ordinal: index + 1 }, action: () => sequences.open(key, file.file_id) },
  }))
  if (!branch || branch.request) rows.push(status(key, 'loadingAssets'))
  else if (branch.failed || branch.page?.next_cursor)
    rows.push(status(key, branch.failed ? 'retry' : 'loadMore', () => sequences.load(key)))
  else if (!rows.length) rows.push(status(key, 'noAssets'))
  return rows
}
function folder(group: OrganizationGroup): Node {
  const { key, label } = group
  const children = group.children?.map(folder) ?? []
  const filters = memberQuery(group)
  const branch = filters ? branchesByGroup.get(key) : undefined
  const state = branch?.state.value
  const page = state && state.phase !== 'unavailable' ? state.data : undefined
  for (const asset of page?.items ?? []) {
    const id = assetKey(key, asset.id)
    const sequence = asset.media_type === 'sequence'
    children.push({
      key: id, type: 'node', label: asset.name, icon: icons[asset.media_type],
      data: { asset, group, count: sequence ? asset.file_count : undefined, action: () => library.open(asset) },
      children: sequence ? frames(id, asset) : undefined,
    })
  }
  if (group.pending) children.push(status(key, group.retry ? 'retry' : 'loadingAssets', group.retry))
  if (filters) {
    if (!branch || state?.phase === 'loading' || branch.request.value) children.push(status(key, 'loadingAssets'))
    else if (state?.phase === 'unavailable') children.push(status(key, 'assetUnavailable'))
    else if (state?.phase === 'failed') children.push(status(key, 'retry', branch.refresh))
    else if (page?.next_cursor) children.push(status(key, branch.failed.value ? 'retry' : 'loadMore', branch.more))
  }
  return { key, label, type: 'folder', icon: 'icon-[lucide--folder]', children, data: { group, count: group.count ?? page?.total } }
}
const root = computed<Node>(() => ({
  key: 'organization', label: t('assetLibrary'), icon: 'icon-[lucide--folder]', type: 'folder', children: props.groups.map(folder),
}))

const preview = shallowRef<{ anchor: HTMLElement; panel?: HTMLElement; asset?: AssetSummary; group?: OrganizationGroup; frame?: Row['frame'] }>()
function updatePreview(node: Node | undefined, anchor: EventTarget | null) {
  if (!node && preview.value?.anchor !== anchor) return
  const asset = node?.data?.asset
  const group = slots.groupPreview && !asset ? node?.data?.group : undefined
  preview.value = (asset || group) && anchor instanceof HTMLElement && props.active && !props.previewDisabled && supported.value
    ? { anchor, panel: anchor.closest<HTMLElement>('.ap-panel') ?? undefined, asset, group, frame: node?.data?.frame }
    : undefined
}
watch([root, expanded, () => props.active, () => props.previewDisabled], () => { preview.value = undefined })
const list = useTemplateRef('list')
let origin: { key: string; offset: number } | undefined
let pendingFocus: string | undefined
function activate(node: Node) {
  pendingFocus = undefined
  if (node.data?.asset) origin = { key: node.key, offset: list.value?.scrollTop ?? 0 }
  node.data?.action?.()
}
watch(library.instance, () => {
  origin = undefined
  pendingFocus = undefined
  expanded.value = []
})
// The virtualizer can mount the saved row after the list becomes visible.
function restoreFocus(key: string) {
  if (pendingFocus !== key || !props.active || library.selectedId.value) return
  const label = list.value?.querySelector<HTMLElement>('[data-asset-key="' + CSS.escape(key) + '"]')
  const row = label?.closest<HTMLElement>('[role="treeitem"]')
  if (!row) return
  pendingFocus = undefined
  row.focus({ preventScroll: true })
}
watch(library.selectedId, async id => {
  if (id || !origin) return
  const { key, offset } = origin
  origin = undefined
  await nextTick()
  if (!list.value || !props.active) return
  list.value.scrollTop = offset
  pendingFocus = key
  restoreFocus(key)
})
</script>

<template>
  <p v-if="!supported" class="px-3 py-2 text-muted-foreground">{{ t('assetUnavailable') }}</p>
  <div v-else ref="list" data-tree-scroll class="organization-tree resource-browser">
    <TreeExplorerV2 v-model:expanded-keys="expanded" :root :aria-label="treeLabel ?? t('assetLibrary')" @node-click="activate" @preview="updatePreview">
      <template #label="{ node }">
        <span :data-asset-key="node.key" @vue:mounted="restoreFocus(node.key)"
          :class="{ 'text-muted-foreground': node.data?.frame?.file.excluded }">{{ node.label }}</span>
      </template>
      <template #actions="{ node }">
        <small v-if="node.data?.frame?.file.excluded" class="quantity">{{ t('excluded') }}</small>
        <small v-if="node.data?.count != null" class="quantity">{{ node.data.count }}</small>
        <template v-if="node.data?.group">
          <slot v-if="node.data.asset" name="assetActions" :group="node.data.group" :asset="node.data.asset" :open="() => activate(node)" />
          <slot v-else name="groupActions" :group="node.data.group" />
        </template>
      </template>
    </TreeExplorerV2>
    <ResourcePreview v-if="preview && (preview.group || owner.state.value.snapshot?.preview?.hover_enabled !== false)" :anchor="preview.anchor" :panel="preview.panel" @close="preview = undefined">
      <slot v-if="preview.group" name="groupPreview" :group="preview.group" />
      <AssetPreviewCard v-else-if="preview.asset" :owner :asset="preview.asset" :frame="preview.frame" />
    </ResourcePreview>
  </div>
</template>

<style scoped src="@/styles/resourceBrowser.css"></style>
<style scoped>
.organization-tree.resource-browser { margin-inline: 0; min-height: 0; flex: 1; overflow: auto; }
</style>
