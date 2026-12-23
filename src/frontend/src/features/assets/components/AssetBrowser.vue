<script setup lang="ts">
import { computed, nextTick, onScopeDispose, ref, shallowRef, toRefs, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import { useNodeDrag } from '@/host/nodeDrag'
import NodeDragPreview from '@/host/components/NodeDragPreview.vue'
import { useHostNotifications } from '@/host/notifications'
import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'

import ResourcePreview from '@/shared/components/comfyui/ResourcePreview.vue'
import { useSequenceTree } from '../composables/useSequenceTree'
import AssetPreviewCard from './AssetPreviewCard.vue'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import ResourceSortMenu from '@/shared/components/ResourceSortMenu.vue'
import ResourceFilterTags from '@/shared/components/ResourceFilterTags.vue'
import AssetFilterMenu from './AssetFilterMenu.vue'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import RuntimeFeedback from '@/runtime/components/RuntimeFeedback.vue'
import type { AssetFile, AssetSummary, MediaType, Owner, Sync } from '../model/types'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import { assetSource } from '../model/nodeSource'

const props = defineProps<{
  owner: Owner; sync: Sync; library: ReturnType<typeof useAssetLibrary>; active: boolean; importOpen: boolean
}>()
const emit = defineEmits<{ batchEdit: []; startImport: []; combineImages: [] }>()
const { t } = useI18n()
const notify = useHostNotifications()
const { start: startDrag, cancel: cancelDrag, preview: dragPreview } = useNodeDrag(() => notify?.('error', t('nodeSourceUnavailable')))
const { active, importOpen } = toRefs(props)
const { library } = props
const { selectedId: selected, visibleTypes, categories: media } = library
const {
  selectingImages, selectedImages, canCopy, hiddenCount, sequenceOperation, resultHint, resultBusy,
  beginSelection, finishSelection, toggleImageSelection, showResult,
} = library.selection
const supported = computed(() => !!props.owner.availableStorageTarget('assets'))
const filtersOpen = ref(false)
const filterMenu = useTemplateRef<InstanceType<typeof AssetFilterMenu>>('filterMenu')
const tags = computed(() => filterMenu.value?.tags ?? [])
const filtered = computed(() => tags.value.length > 0)
const canEdit = computed(() => !!props.owner.availableStorageTarget('asset_edit') && supported.value)
const canImport = computed(() => !!props.owner.availableStorageTarget('asset_import') && !!props.owner.availableStorageTarget('tasks'))
const emptyImages = computed(() => !filtered.value && !library.query.value.trim() && library.data('image')?.total === 0)
const createItems = computed<MenuItem[]>(() => [
  { label: t('importAssets'), disabled: !canImport.value, command: () => emit('startImport') },
  { label: t(emptyImages.value ? 'assetNoImages' : 'selectImagesToCombine'), disabled: !canCopy.value || emptyImages.value, command: beginSelection },
  { label: t('batchEdit'), disabled: !canEdit.value, command: () => emit('batchEdit') },
])

const types: Record<MediaType, string> = {
  sequence: 'icon-[lucide--images]', image: 'icon-[lucide--image]', video: 'icon-[lucide--film]',
}
const labels: Record<MediaType, string> = { sequence: 'sequences', image: 'images', video: 'videos' }
const preview = shallowRef<{ anchor: HTMLElement; panel?: HTMLElement; asset: AssetSummary; frame?: LibraryRow['frame'] }>()
const shownTypes = computed<readonly MediaType[]>(() => selectingImages.value ? ['image'] : visibleTypes.value.length ? visibleTypes.value : media)

interface LibraryRow {
  asset?: AssetSummary
  count?: number
  parent?: AssetSummary
  frame?: { file: AssetFile; ordinal: number }
  loadId?: number
}
const sequenceTree = useSequenceTree(props.owner, library, computed(() =>
  active.value && !selected.value && shownTypes.value.includes('sequence')))
function members(asset: AssetSummary): TreeEntry<LibraryRow>[] | undefined {
  if (asset.media_type !== 'sequence') return
  const branch = sequenceTree.branches.get(asset.id)
  const children: TreeEntry<LibraryRow>[] = (branch?.page?.items ?? []).map((file, index) => ({
    key: 'frame-' + asset.id + '-' + file.file_id, type: 'node', label: file.name, icon: types.image,
    data: { parent: asset, frame: { file, ordinal: index + 1 } },
  }))
  if (!branch?.page || branch.page.next_cursor || !children.length) {
    const pending = !branch || !!branch.request
    const action = branch?.failed ? 'retry' : pending ? 'loadingAssets' : children.length ? 'loadMore' : 'noAssets'
    children.push({ key: 'more-' + asset.id, type: 'node', label: t(action), icon: 'icon-[lucide--ellipsis]',
      data: { loadId: !pending && (branch.failed || children.length) ? asset.id : undefined } })
  }
  return children
}

const tree = computed<TreeEntry<LibraryRow>[]>(() => media.flatMap(kind => {
  if (!shownTypes.value.includes(kind)) return []
  const page = library.data(kind)
  const state = library.sections.get(kind)?.value
  if (!page && state?.phase === 'unavailable') return []
  const children = (page?.items ?? []).map(asset => ({
    key: `asset-${asset.id}`, children: members(asset), label: asset.name, type: 'node' as const, icon: types[asset.media_type], data: { asset, count: asset.file_count },
  }))
  return [{ key: kind, label: t(labels[kind]), type: 'folder', icon: 'icon-[lucide--folder]', data: { count: page?.total ?? 0 }, children }]
}))

const root = computed((): TreeEntry<LibraryRow> => ({
  key: 'asset-library', label: t('assetLibrary'), type: 'folder', icon: 'icon-[lucide--folder]', children: tree.value,
}))

function openNode(node: TreeEntry<LibraryRow>) {
  if (!selectingImages.value && (node.data?.frame || node.data?.asset)) returnKey = node.key
  if (node.data?.loadId) return void sequenceTree.load(node.data.loadId)
  if (node.data?.parent && node.data.frame) return sequenceTree.open(node.data.parent, node.data.frame.file.file_id)
  if (!node.data?.asset) return
  if (selectingImages.value && node.data.asset.media_type === 'image') {
    toggleImageSelection(node.data.asset)
    return
  }
  preview.value = undefined
  library.open(node.data.asset)
}

function canDragAsset(node: TreeEntry<LibraryRow>) {
  const row = node.data
  return !!(row?.asset || (row?.parent && row.frame && !row.frame.file.excluded))
}

function dragAsset(node: TreeEntry<LibraryRow>, event: DragEvent) {
  const asset = node.data?.asset ?? node.data?.parent
  const file = node.data?.frame?.file
  const target = props.owner.availableStorageTarget('assets')
  if (!asset || file?.excluded || selectingImages.value || !target) return event.preventDefault()
  const id = asset.source_node_type ?? (!file && asset.media_type === 'sequence' ? 'AstroPhotoFolderSource' : 'AstroPhotoFileSource')
  preview.value = undefined
  startDrag(event, { id, title: file?.name ?? asset.name, source: assetSource(target.instanceId, asset.id, file?.file_id) })
}

function updatePreview(node: TreeEntry<LibraryRow> | undefined, anchor: EventTarget | null) {
  if (!node && preview.value?.anchor !== anchor) return
  const asset = node?.data?.asset ?? node?.data?.parent
  if (dragPreview.value || !asset || !(anchor instanceof HTMLElement) || !active.value || !supported.value || filtersOpen.value || importOpen.value) {
    preview.value = undefined
    return
  }
  preview.value = { anchor, panel: anchor.closest<HTMLElement>('.ap-panel') ?? undefined, asset, frame: node?.data?.frame }
}

watch([active, supported, selected, filtersOpen, importOpen, library.expanded, tree], () => {
  preview.value = undefined
})
watch([active, supported, selected, importOpen, selectingImages, library.instance], cancelDrag)

const listElement = useTemplateRef('listElement')
let listOffset = 0
let returnKey: string | undefined
watch(library.instance, () => {
  returnKey = undefined
  listOffset = 0
  preview.value = undefined
  filtersOpen.value = false
})
watch(selected, (id, previous) => {
  if (previous === undefined) listOffset = listElement.value?.scrollTop ?? 0
  if (!id) {
    const key = returnKey
    returnKey = undefined
    void nextTick(() => {
      const list = listElement.value
      if (!list) return
      list.scrollTop = listOffset
      if (!key) return
      requestAnimationFrame(() => {
        if (list !== listElement.value || !active.value || selected.value) return
        const label = list.querySelector<HTMLElement>('[data-asset-key="' + CSS.escape(key) + '"]')
        label?.closest<HTMLElement>('[role="treeitem"]')?.focus({ preventScroll: true })
      })
    })
  }
})

const sentinels = new Map<MediaType, HTMLElement>()
const intersections = new Map<MediaType, IntersectionObserver>()
watch(active, visible => {
  if (visible) void nextTick(connectSentinels)
  else disconnectSentinels()
})

function setSentinel(kind: MediaType, element: Element | null) {
  if (!(element instanceof HTMLElement)) {
    intersections.get(kind)?.disconnect()
    intersections.delete(kind)
    sentinels.delete(kind)
    return
  }
  sentinels.set(kind, element)
  connectSentinel(kind, element)
}

function connectSentinel(kind: MediaType, element: HTMLElement) {
  intersections.get(kind)?.disconnect()
  if (!active.value || typeof IntersectionObserver === 'undefined') return
  const root = element.closest<HTMLElement>('[data-tree-scroll]')
  const observer = new IntersectionObserver(entries => {
    if (intersections.get(kind) === observer && entries.some(entry => entry.isIntersecting)) void library.loadMore(kind)
  }, { root, rootMargin: '120px 0px' })
  intersections.set(kind, observer)
  observer.observe(element)
}

function connectSentinels() {
  for (const [kind, element] of sentinels) connectSentinel(kind, element)
}

function disconnectSentinels() {
  for (const observer of intersections.values()) observer.disconnect()
  intersections.clear()
}

onScopeDispose(disconnectSentinels)
</script>

<template>
  <NodeDragPreview v-if="dragPreview" v-bind="dragPreview" />
  <div v-show="!selected" class="asset-tools">
    <ResourceToolbar v-model:query="library.query.value" :placeholder="t('assetSearchShort')" :disabled="!supported">
      <template #filter>
        <AssetFilterMenu ref="filterMenu" v-model:open="filtersOpen" v-model:media="visibleTypes" :selecting="selectingImages" :library :owner :sync :disabled="!supported" />
      </template>
      <template #sort>
        <ResourceSortMenu :fields="['created', 'captured', 'updated', 'name'] as const" v-model:sort="library.sort.value" v-model:direction="library.direction.value" :disabled="!supported" />
      </template>
      <template v-if="!selectingImages" #add>
        <Button v-if="canImport && !canCopy && !canEdit" size="icon" variant="secondary" icon="icon-[lucide--plus]" :title="t('importAssets')" :aria-label="t('importAssets')" @click="emit('startImport')" />
        <Menu v-else :items="createItems">
          <template #trigger>
            <Button size="icon" variant="secondary" icon="icon-[lucide--plus]" :title="t('assetAdd')" :aria-label="t('assetAdd')" :disabled="!canImport && !canCopy && !canEdit" />
          </template>
        </Menu>
      </template>
    </ResourceToolbar>
    <ResourceFilterTags :tags />
  </div>
  <template v-if="!selected">
    <div v-if="sequenceOperation && !selectingImages" class="selection">
      <span v-if="resultHint" role="status">{{ t('assetSeeTask', { id: sequenceOperation }) }}</span>
      <Button size="sm" variant="secondary" :disabled="resultBusy" @click="showResult">{{ t('assetViewSequence') }}</Button>
      <Button size="sm" variant="muted-textonly" @click="sequenceOperation = undefined">{{ t('close') }}</Button>
    </div>
    <div v-if="selectingImages" class="selection">
      <strong>{{ t('assetPick') }}</strong>
      <Button size="sm" variant="muted-textonly" @click="finishSelection()">{{ t('cancel') }}</Button>
    </div>
    <RuntimeFeedback :runtime="props.owner.state.value" :offline="props.owner.offline.value" :query="library.sections.get('sequence')?.value" capability="assets" :actions="{ retry: library.refresh, checkStatus: props.sync.checkIdentity }" />
    <p v-if="!supported" class="px-3 py-2 text-muted-foreground">{{ t('assetUnavailable') }}</p>
    <div v-else ref="listElement" class="asset-tree resource-browser" data-tree-scroll>
      <TreeExplorerV2 v-model:expanded-keys="library.expanded.value" :root :aria-label="t('assetLibrary')" @node-click="openNode"
        :drag-node="selectingImages ? undefined : dragAsset" :can-drag="canDragAsset"
        @preview="updatePreview">
        <template #label="{ node }">
          <span :data-asset-key="node.key" :class="{ 'text-muted-foreground': node.data?.frame?.file.excluded }">{{ node.label }}</span>
        </template>
        <template #actions="{ node }">
          <small v-if="node.data?.frame?.file.excluded" class="quantity">{{ t('excluded') }}</small>
          <small v-if="node.data?.count != null && (!node.data.asset || node.data.asset.media_type === 'sequence')" class="quantity">{{ node.data?.count }}</small>
          <input v-if="selectingImages && node.data?.asset?.media_type === 'image'" type="checkbox" :checked="selectedImages.some(item => item.id === node.data?.asset?.id)"
            :aria-label="t('selectImage', { name: node.data.asset.name })" @click.stop @change="toggleImageSelection(node.data.asset)" />
        </template>
      </TreeExplorerV2>
      <ResourcePreview v-if="preview && owner.state.value.snapshot?.preview?.hover_enabled !== false" :anchor="preview.anchor" :panel="preview.panel" @close="preview = undefined">
        <AssetPreviewCard :owner :asset="preview.asset" :frame="preview.frame" />
      </ResourcePreview>
      <div v-for="kind in shownTypes" :key="kind" class="asset-state">
        <div v-if="library.expanded.value.includes(kind) && library.data(kind)?.next_cursor"
          :ref="element => setSentinel(kind, element as Element | null)" aria-hidden="true" class="page-sentinel" />
        <span v-if="library.sections.get(kind)?.value.phase === 'loading' && !library.data(kind)">{{ t('loadingAssets') }}</span>
        <span v-else-if="library.sections.get(kind)?.value.phase === 'failed'">{{ t('assetGroupFailed', { type: t(labels[kind], { count: 2 }) }) }}</span>
        <Button v-if="library.sections.get(kind)?.value.phase === 'failed'" size="sm" variant="secondary" @click="library.retrySection(kind)">{{ t('retry') }}</Button>
        <Button v-else-if="library.expanded.value.includes(kind) && library.loadMoreError.value[kind]" size="sm" variant="secondary" @click="library.retryLoadMore(kind)">{{ t(labels[kind]) }} · {{ t('retry') }}</Button>
        <span v-else-if="library.expanded.value.includes(kind) && library.data(kind)?.next_cursor">
          <Button size="sm" variant="muted-textonly" :disabled="library.loadMoreBusy.value === kind" @click="library.loadMore(kind)">
            {{ t('loadMore') }}
          </Button>
        </span>
      </div>
    </div>
    <p v-if="supported && shownTypes.every(kind => library.data(kind)?.total === 0)" class="px-3 py-2 text-muted-foreground">{{ t(library.query.value || filtered ? 'noResults' : 'noAssets') }}</p>

    <div v-if="selectingImages" class="selection">
      <span role="status">{{ t('assetSelected', { count: selectedImages.length }) }}
        <small v-if="hiddenCount">{{ t('assetHidden', { count: hiddenCount }) }}</small>
      </span>
      <Button size="sm" :disabled="!canCopy || !selectedImages.length" @click="emit('combineImages')">{{ t('assetCreateSequence') }}</Button>
    </div>
  </template>
</template>

<style scoped src="@/styles/resourceBrowser.css"></style>
<style scoped>
.selection { display: flex; align-items: center; justify-content: space-between; gap: .375rem; flex-wrap: wrap; padding-block: .5rem; flex: none; }
.selection small { display: block; color: var(--muted-foreground); }
.asset-tools :deep(.ap-toolbar) { padding-inline: 0; }
.asset-tools { flex: none; min-width: 0; }
.asset-tree.resource-browser { margin-inline: 0; min-height: 0; flex: 1; overflow: auto; }
.asset-tree :deep([draggable="true"]) { cursor: grab; }
.asset-tree :deep([draggable="true"]:active) { cursor: grabbing; }
.asset-state { padding-inline: 1rem; color: var(--muted-foreground); }
.page-sentinel { height: 1px; }
</style>
