<script setup lang="ts">
import FieldHelp from '@/shared/components/FieldHelp.vue'
import { computed, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import { mediaReason } from '@/runtime/feedback'
import type { AssetImportFlow } from '../composables/useAssetImport'
import type { ImportPlanItemResponse } from '@/api/media/mediaTypes'

const { flow, isReviewingPlan = false } = defineProps<{ flow: AssetImportFlow; isReviewingPlan?: boolean }>()
const { t, te } = useI18n()
const query = ref('')
const isFilteringIssues = ref(false)
const expandedKeys = ref<string[]>([])
const dragIndex = ref<number>()
const over = ref<number>()
const selectedImportItem = ref<ImportPlanItemResponse>()
const fileDetailsPanel = useTemplateRef('fileDetailsPanel')
watch(selectedImportItem, () => fileDetailsPanel.value?.scrollIntoView({ block: 'nearest' }), { flush: 'post' })
const importItems = computed(() => flow.activeItems)
const sequence = computed(() => isReviewingPlan && flow.mediaType === 'sequence')
const sortable = computed(() => !isReviewingPlan || sequence.value)
const canMove = computed(() => sortable.value && (!isReviewingPlan || flow.canReview) && !query.value && !isFilteringIssues.value)
const issues = computed(() => isReviewingPlan && flow.activeItems.some(importItem => importItem.blockers.length))
const names = ['importAscending', 'importDescending', 'importReverse'] as const
const sorts = computed(() => (['ascending', 'descending', 'reverse'] as const).map((direction, sortIndex) => {
  const sortSequence = () => flow.sortImportFiles(direction)
  return { label: t(names[sortIndex]!), command: sortSequence }
}))
const root = computed<TreeEntry<number>>(() => {
  const search = query.value.trim().toLocaleLowerCase()
  const children: TreeEntry<number>[] = []
  importItems.value.forEach((importItem, fileIndex) => {
    const reviewItem = isReviewingPlan ? flow.activeItems[fileIndex] : undefined
    if (isFilteringIssues.value && issues.value && !reviewItem?.blockers.length) return
    if (search && !importItem.name.toLocaleLowerCase().includes(search)) return
    children.push({ key: String(reviewItem?.source_index ?? fileIndex), type: 'node', label: importItem.name, data: fileIndex,
      icon: flow.mediaType === 'video' ? 'icon-[lucide--video]' : 'icon-[lucide--image]' })
  })
  return { key: 'files', label: t('files'), type: 'folder', icon: '', children }
})
function moveImportItem(fileIndex: number, destinationIndex: number) {
  if (canMove.value) flow.moveImportFile(isReviewingPlan ? flow.activeItems[fileIndex]!.source_index : fileIndex, destinationIndex - fileIndex)
}
function importItemActions(fileIndex: number): MenuItem[] {
  const importItem = importItems.value[fileIndex]!
  const lastFileIndex = importItems.value.length - 1
  const menuItems: MenuItem[] = []
  if (canMove.value) menuItems.push(
    { label: t('moveUp', { name: importItem.name }), disabled: fileIndex === 0, command: () => moveImportItem(fileIndex, fileIndex - 1) },
    { label: t('moveDown', { name: importItem.name }), disabled: fileIndex === lastFileIndex, command: () => moveImportItem(fileIndex, fileIndex + 1) },
    { label: t('importTop'), disabled: fileIndex === 0, command: () => moveImportItem(fileIndex, 0) },
    { label: t('importBottom'), disabled: fileIndex === lastFileIndex, command: () => moveImportItem(fileIndex, lastFileIndex) },
  )
  if (isReviewingPlan) menuItems.push({ label: t('assetFileInfo'), command: () => { selectedImportItem.value = flow.activeItems[fileIndex] } })
  return menuItems
}
function moveDroppedImportItem(fileIndex: number) {
  if (dragIndex.value !== undefined) moveImportItem(dragIndex.value, fileIndex)
  over.value = dragIndex.value = undefined
}
function formatItemIssues(fileIndex: number) {
  const importItem = isReviewingPlan && flow.activeItems[fileIndex]
  return importItem ? [...importItem.blockers, ...importItem.warnings].map(code => t(mediaReason(code, te))).join(' · ') : ''
}
</script>

<template>
  <div class="file-tools">
    <ResourceToolbar v-if="importItems.length > 12 || query" v-model:query="query" :placeholder="t('search')" />
    <div class="ap-line">
      <span>
        {{ t('files') }} <small v-if="!isReviewingPlan">{{ importItems.length }}</small>
        <FieldHelp v-if="flow.mediaType === 'sequence' && importItems.length > 1" :label="t('files')" :text="t('helpFrameOrder')" />
      </span>
      <div class="ap-tools">
        <Button v-if="issues" variant="muted-textonly" size="sm" :aria-pressed="isFilteringIssues" @click="isFilteringIssues = !isFilteringIssues">
          {{ t(isFilteringIssues ? 'importShowAll' : 'importOnlyIssues') }}
        </Button>
        <Menu v-if="sortable && importItems.length > 1" :items="sorts">
          <template #trigger>
            <Button size="icon" variant="muted-textonly" icon="icon-[lucide--arrow-up-down]" :disabled="!canMove" :aria-label="t('sort')" :title="t('sort')" />
          </template>
        </Menu>
      </div>
    </div>
    <div v-if="selectedImportItem && flow.activeItems.includes(selectedImportItem)" ref="fileDetailsPanel" class="file-info">
      <Button size="icon" variant="muted-textonly" icon="icon-[lucide--x]" :aria-label="t('close')" @click="selectedImportItem = undefined" />
      <strong>{{ selectedImportItem.name }}</strong>
      <p v-if="selectedImportItem.stored_filename">{{ t('importFinalName', { name: selectedImportItem.stored_filename }) }}</p>
      <p v-if="selectedImportItem.blockers.length || selectedImportItem.warnings.length">{{ formatItemIssues(flow.activeItems.indexOf(selectedImportItem)) }}</p>
      <p v-if="selectedImportItem.source_format">{{ selectedImportItem.source_format.toUpperCase() }}</p>
    </div>
    <p v-if="!root.children?.length">{{ t('empty') }}</p>
  </div>
  <TreeExplorerV2 v-if="root.children?.length" v-model:expanded-keys="expandedKeys" class="import-tree" :root :aria-label="t('files')">
    <template #icon="{ node }">
      <span class="ordinal" :draggable="canMove" :title="canMove ? t('importDrag') : undefined"
        @dragstart="dragIndex = node.data; $event.dataTransfer?.setData('text/plain', node.key)"
        @dragend="dragIndex = over = undefined">
        <span>{{ node.data! + 1 }}</span><i v-if="canMove" class="icon-[lucide--grip-vertical] size-4" />
      </span>
      <i class="size-4 shrink-0 text-muted-foreground" :class="node.icon" />
    </template>
    <template #label="{ node }">
      <span class="file-name" :class="{ over: over === node.data }"
        @dragover.prevent.stop="dragIndex !== undefined && (over = node.data)" @dragleave="over = undefined" @drop.prevent.stop="moveDroppedImportItem(node.data!)">{{ node.label }}<small v-if="isReviewingPlan && flow.changedPlan && !sequence"> → {{ flow.activeItems[node.data!]?.asset_name }}</small></span>
    </template>
    <template #actions="{ node }">
      <div class="row-actions" @click.stop>
        <Button v-if="formatItemIssues(node.data!)" class="issue" :class="flow.activeItems[node.data!]?.blockers.length ? 'text-destructive' : 'text-muted-foreground'" size="icon" variant="muted-textonly" icon="icon-[lucide--triangle-alert]"
          :title="formatItemIssues(node.data!)" :aria-label="formatItemIssues(node.data!)" @click="selectedImportItem = flow.activeItems[node.data!]" />
        <Menu v-if="isReviewingPlan || (canMove && importItems.length > 1)" :items="importItemActions(node.data!)">
          <template #trigger>
            <Button size="icon" variant="muted-textonly" icon="icon-[lucide--ellipsis]" :disabled="isReviewingPlan && !flow.canReview"
              :title="t('moreActions')" :aria-label="t('importMore', { name: node.label })" />
          </template>
        </Menu>
        <Button size="icon" variant="muted-textonly" icon="icon-[lucide--x]" :disabled="isReviewingPlan && (!flow.canReview || importItems.length === 1)"
          :title="t('removeFromPlan')" :aria-label="t('importRemove', { name: node.label })"
          @click="flow.removeImportFile(isReviewingPlan ? flow.activeItems[node.data!]!.source_index : node.data!)" />
      </div>
    </template>
  </TreeExplorerV2>
</template>

<style scoped>
.file-tools { padding: .25rem 0; }
.import-tree :deep([role=treeitem]) { display: flex; align-items: center; gap: .5rem; padding-block: 0; }
.import-tree :deep([role=treeitem] > span[title]) { flex: 1; min-width: 0; }
.file-name { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-name.over { box-shadow: inset 0 -2px var(--foreground); }
.ordinal { display: inline-grid; place-items: center; width: 2rem; font-size: .75rem; font-variant-numeric: tabular-nums; color: var(--muted-foreground); }
.ordinal i { display: none; }
.ordinal[draggable=true] { cursor: grab; }
.row-actions { display: flex; align-items: center; flex: none; }
.row-actions :deep(button) { width: 1.625rem; height: 1.625rem; }
.file-info { padding: .625rem; background: var(--secondary); border-radius: .5rem; overflow-wrap: anywhere; }
.file-info button { float: inline-end; }
@media (hover: hover) {
  .import-tree :deep([role=treeitem]:hover .ordinal[draggable=true] span) { display: none; }
  .import-tree :deep([role=treeitem]:hover .ordinal i) { display: block; }
  .import-tree :deep([role=treeitem]:not(:hover):not(:focus-within) .row-actions button:not([aria-expanded=true]):not(.issue)) { opacity: 0; }
}
</style>
