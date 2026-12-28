<script setup lang="ts">
import { computed, nextTick, onScopeDispose, ref, shallowRef, toRefs, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Checkbox, Menu, type MenuItem } from '@/shared/ui'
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
import StorageActionDialog from '@/runtime/components/StorageActionDialog.vue'

const props = defineProps<{
  owner: Owner; sync: Sync; library: ReturnType<typeof useAssetLibrary>; active: boolean; importOpen: boolean
}>()
const emit = defineEmits<{ openBatchEditor: []; startImport: []; combineImages: [] }>()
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
const isAssetStorageAvailable = computed(() => !!props.owner.availableStorageTarget('assets'))
const filtersOpen = ref(false)
const filterMenu = useTemplateRef<InstanceType<typeof AssetFilterMenu>>('filterMenu')
const tags = computed(() => filterMenu.value?.tags ?? [])
const hasActiveFilters = computed(() => tags.value.length > 0)
const canEdit = computed(() => !!props.owner.availableStorageTarget('asset_edit') && isAssetStorageAvailable.value)
const canImport = computed(() => !!props.owner.availableStorageTarget('asset_import') && !!props.owner.availableStorageTarget('tasks'))
const emptyImages = computed(() => !hasActiveFilters.value && !library.query.value.trim() && library.data('image')?.total === 0)
const storageAction = ref<'migration' | 'archive'>()
const selectedStorageIds = ref<number[]>([])
const isStorageReviewOpen = ref(false)
function closeStorageSelection() {
  storageAction.value = undefined
  selectedStorageIds.value = []
  isStorageReviewOpen.value = false
}
watch(library.instance, closeStorageSelection)
function toggleStorageSelection(assetId: number, checked?: boolean | 'indeterminate') {
  const isSelected = selectedStorageIds.value.includes(assetId)
  if (checked === 'indeterminate' || checked === isSelected) return
  selectedStorageIds.value = isSelected
    ? selectedStorageIds.value.filter(selectedAssetId => selectedAssetId !== assetId)
    : [...selectedStorageIds.value, assetId]
}
const createItems = computed<MenuItem[]>(() => [
  { label: t('importAssets'), disabled: !canImport.value, command: () => emit('startImport') },
  { label: t(emptyImages.value ? 'assetNoImages' : 'selectImagesToCombine'), disabled: !canCopy.value || emptyImages.value, command: beginSelection },
  { label: t('batchEdit'), disabled: !canEdit.value, command: () => emit('openBatchEditor') },
  ...(props.owner.availableStorageTarget('storage_management') ? [
    { label: t('storageMoveSelected'), command: () => { storageAction.value = 'migration' as const } },
    { label: t('storageArchiveSelected'), command: () => { storageAction.value = 'archive' as const } },
  ] : []),
])

const types: Record<MediaType, string> = {
  sequence: 'icon-[lucide--images]', image: 'icon-[lucide--image]', video: 'icon-[lucide--film]',
}
const labels: Record<MediaType, string> = { sequence: 'sequences', image: 'images', video: 'videos' }
const preview = shallowRef<{ anchor: HTMLElement; scrollPanel?: HTMLElement; asset: AssetSummary; frame?: LibraryRow['frame'] }>()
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
function getSequenceMembers(asset: AssetSummary): TreeEntry<LibraryRow>[] | undefined {
  if (asset.media_type !== 'sequence') return
  const branch = sequenceTree.branches.get(asset.id)
  const children: TreeEntry<LibraryRow>[] = (branch?.page?.items ?? []).map((file, frameIndex) => ({
    key: 'frame-' + asset.id + '-' + file.file_id, type: 'node', label: file.name, icon: types.image,
    data: { parent: asset, frame: { file, ordinal: frameIndex + 1 } },
  }))
  if (!branch?.page || branch.page.next_cursor || !children.length) {
    const pending = !branch || !!branch.request
    const loadActionLabel = branch?.failed ? 'retry' : pending ? 'loadingAssets' : children.length ? 'loadMore' : 'noAssets'
    children.push({ key: 'more-' + asset.id, type: 'node', label: t(loadActionLabel), icon: 'icon-[lucide--ellipsis]',
      data: { loadId: !pending && (branch.failed || children.length) ? asset.id : undefined } })
  }
  return children
}

const assetTree = computed<TreeEntry<LibraryRow>[]>(() => media.flatMap(mediaType => {
  if (!shownTypes.value.includes(mediaType)) return []
  const assetPage = library.data(mediaType)
  const sectionState = library.sections.get(mediaType)?.value
  if (!assetPage && sectionState?.phase === 'unavailable') return []
  const children = (assetPage?.items ?? []).map(asset => ({
    key: `asset-${asset.id}`, children: getSequenceMembers(asset), label: asset.name, type: 'node' as const, icon: types[asset.media_type], data: { asset, count: asset.file_count },
  }))
  return [{ key: mediaType, label: t(labels[mediaType]), type: 'folder', icon: 'icon-[lucide--folder]', data: { count: assetPage?.total ?? 0 }, children }]
}))

const root = computed((): TreeEntry<LibraryRow> => ({
  key: 'asset-library', label: t('assetLibrary'), type: 'folder', icon: 'icon-[lucide--folder]', children: assetTree.value,
}))

function openNode(node: TreeEntry<LibraryRow>) {
  if (storageAction.value && node.data?.asset) return toggleStorageSelection(node.data.asset.id)
  if (storageAction.value && node.data?.frame) return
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
  return !!((row?.asset && row.asset.media_type !== 'video') || (row?.parent && row.frame && !row.frame.file.excluded))
}

function dragAsset(node: TreeEntry<LibraryRow>, event: DragEvent) {
  const asset = node.data?.asset ?? node.data?.parent
  const file = node.data?.frame?.file
  const assetTarget = props.owner.availableStorageTarget('assets')
  if (!asset || asset.media_type === 'video' || file?.excluded || selectingImages.value || !assetTarget) return event.preventDefault()
  const id = file ? 'AstroPhotoFileSource' : asset.source_node_type ?? (asset.media_type === 'sequence' ? 'AstroPhotoFolderSource' : 'AstroPhotoFileSource')
  preview.value = undefined
  startDrag(event, { id, title: file?.name ?? asset.name, source: assetSource(assetTarget.instanceId, asset.id, file?.file_id) })
}

function updatePreview(node: TreeEntry<LibraryRow> | undefined, anchor: EventTarget | null) {
  if (!node && preview.value?.anchor !== anchor) return
  const asset = node?.data?.asset ?? node?.data?.parent
  if (dragPreview.value || !asset || !(anchor instanceof HTMLElement) || !active.value || !isAssetStorageAvailable.value || filtersOpen.value || importOpen.value) {
    preview.value = undefined
    return
  }
  preview.value = { anchor, scrollPanel: anchor.closest<HTMLElement>('.ap-panel') ?? undefined, asset, frame: node?.data?.frame }
}

watch([active, isAssetStorageAvailable, selected, filtersOpen, importOpen, library.expanded, assetTree], () => {
  preview.value = undefined
})
watch([active, isAssetStorageAvailable, selected, importOpen, selectingImages, library.instance], cancelDrag)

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
      const assetList = listElement.value
      if (!assetList) return
      assetList.scrollTop = listOffset
      if (!key) return
      requestAnimationFrame(() => {
        if (assetList !== listElement.value || !active.value || selected.value) return
        const label = assetList.querySelector<HTMLElement>('[data-asset-key="' + CSS.escape(key) + '"]')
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

function setSentinel(mediaType: MediaType, sentinelElement: Element | null) {
  if (!(sentinelElement instanceof HTMLElement)) {
    intersections.get(mediaType)?.disconnect()
    intersections.delete(mediaType)
    sentinels.delete(mediaType)
    return
  }
  sentinels.set(mediaType, sentinelElement)
  connectSentinel(mediaType, sentinelElement)
}

function connectSentinel(mediaType: MediaType, sentinelElement: HTMLElement) {
  intersections.get(mediaType)?.disconnect()
  if (!active.value || typeof IntersectionObserver === 'undefined') return
  const root = sentinelElement.closest<HTMLElement>('[data-tree-scroll]')
  const observer = new IntersectionObserver(intersectionEntries => {
    if (intersections.get(mediaType) === observer && intersectionEntries.some(intersection => intersection.isIntersecting)) void library.loadMore(mediaType)
  }, { root, rootMargin: '120px 0px' })
  intersections.set(mediaType, observer)
  observer.observe(sentinelElement)
}

function connectSentinels() {
  for (const [mediaType, sentinelElement] of sentinels) connectSentinel(mediaType, sentinelElement)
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
    <ResourceToolbar v-model:query="library.query.value" :placeholder="t('assetSearchShort')" :disabled="!isAssetStorageAvailable">
      <template #filter>
        <AssetFilterMenu ref="filterMenu" v-model:open="filtersOpen" v-model:media="visibleTypes" :selecting="selectingImages" :library :owner :sync :disabled="!isAssetStorageAvailable" />
      </template>
      <template #sort>
        <ResourceSortMenu :fields="['created', 'captured', 'updated', 'name'] as const" v-model:sort="library.sort.value" v-model:direction="library.direction.value" :disabled="!isAssetStorageAvailable" />
      </template>
      <template v-if="!selectingImages && !storageAction" #add>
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
    <div v-if="storageAction" class="selection">
      <span>{{ t('storageAction_' + storageAction) }} · {{ selectedStorageIds.length }}</span>
      <Button size="sm" variant="muted-textonly" @click="closeStorageSelection">{{ t('cancel') }}</Button>
      <Button size="sm" :disabled="!selectedStorageIds.length" @click="isStorageReviewOpen = true">{{ t('assetNext') }}</Button>
      <StorageActionDialog v-if="isStorageReviewOpen" :owner :storage-action="storageAction" :selected-asset-ids="selectedStorageIds"
        @close="isStorageReviewOpen = false" @operation-accepted="closeStorageSelection" />
    </div>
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
    <p v-if="!isAssetStorageAvailable" class="px-3 py-2 text-muted-foreground">{{ t('assetUnavailable') }}</p>
    <div v-else ref="listElement" class="asset-tree resource-browser" data-tree-scroll>
      <TreeExplorerV2 v-model:expanded-keys="library.expanded.value" :root :aria-label="t('assetLibrary')" @select-tree-node="openNode"
        :drag-node="selectingImages || storageAction ? undefined : dragAsset" :can-drag="canDragAsset"
        @preview="updatePreview">
        <template #label="{ node }">
          <span :data-asset-key="node.key" :class="{ 'text-muted-foreground': node.data?.frame?.file.excluded }">{{ node.label }}</span>
        </template>
        <template #actions="{ node }">
          <Checkbox v-if="storageAction && node.data?.asset" :model-value="selectedStorageIds.includes(node.data.asset.id)"
            :aria-label="node.data.asset.name" @click.stop @keydown.stop
            @update:model-value="node.data?.asset && toggleStorageSelection(node.data.asset.id, $event)" />
          <small v-if="node.data?.frame?.file.excluded" class="quantity">{{ t('excluded') }}</small>
          <small v-if="node.data?.count != null && (!node.data.asset || node.data.asset.media_type === 'sequence')" class="quantity">{{ node.data?.count }}</small>
          <Checkbox v-if="selectingImages && node.data?.asset?.media_type === 'image'" :model-value="selectedImages.some(item => item.id === node.data?.asset?.id)"
            :aria-label="t('selectImage', { name: node.data.asset.name })" @click.stop @keydown.stop
            @update:model-value="node.data?.asset && toggleImageSelection(node.data.asset, $event)" />
        </template>
      </TreeExplorerV2>
      <ResourcePreview v-if="preview && owner.state.value.snapshot?.preview?.hover_enabled !== false" :anchor="preview.anchor" :panel="preview.scrollPanel" @close="preview = undefined">
        <AssetPreviewCard :owner :asset="preview.asset" :frame="preview.frame" />
      </ResourcePreview>
      <div v-for="mediaTypeKey in shownTypes" :key="mediaTypeKey" class="asset-state">
        <div v-if="library.expanded.value.includes(mediaTypeKey) && library.data(mediaTypeKey)?.next_cursor"
          :ref="sentinelElement => setSentinel(mediaTypeKey, sentinelElement as Element | null)" aria-hidden="true" class="page-sentinel" />
        <span v-if="library.sections.get(mediaTypeKey)?.value.phase === 'loading' && !library.data(mediaTypeKey)">{{ t('loadingAssets') }}</span>
        <span v-else-if="library.sections.get(mediaTypeKey)?.value.phase === 'failed'">{{ t('assetGroupFailed', { type: t(labels[mediaTypeKey], { count: 2 }) }) }}</span>
        <Button v-if="library.sections.get(mediaTypeKey)?.value.phase === 'failed'" size="sm" variant="secondary" @click="library.retrySection(mediaTypeKey)">{{ t('retry') }}</Button>
        <Button v-else-if="library.expanded.value.includes(mediaTypeKey) && library.loadMoreError.value[mediaTypeKey]" size="sm" variant="secondary" @click="library.retryLoadMore(mediaTypeKey)">{{ t(labels[mediaTypeKey]) }} · {{ t('retry') }}</Button>
        <span v-else-if="library.expanded.value.includes(mediaTypeKey) && library.data(mediaTypeKey)?.next_cursor">
          <Button size="sm" variant="muted-textonly" :disabled="library.loadMoreBusy.value === mediaTypeKey" @click="library.loadMore(mediaTypeKey)">
            {{ t('loadMore') }}
          </Button>
        </span>
      </div>
    </div>
    <p v-if="isAssetStorageAvailable && shownTypes.every(mediaType => library.data(mediaType)?.total === 0)" class="px-3 py-2 text-muted-foreground">{{ t(library.query.value || hasActiveFilters ? 'noResults' : 'noAssets') }}</p>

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
