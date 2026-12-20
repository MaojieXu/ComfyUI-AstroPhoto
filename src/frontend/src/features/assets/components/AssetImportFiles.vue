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
import type { PlanItem } from '@/api/media/mediaTypes'

const { flow, review = false } = defineProps<{ flow: AssetImportFlow; review?: boolean }>()
const { t, te } = useI18n()
const query = ref('')
const issuesOnly = ref(false)
const expanded = ref<string[]>([])
const dragIndex = ref<number>()
const over = ref<number>()
const info = ref<PlanItem>()
const infoPanel = useTemplateRef('infoPanel')
watch(info, () => infoPanel.value?.scrollIntoView({ block: 'nearest' }), { flush: 'post' })
const items = computed(() => review ? flow.activeItems : flow.files)
const sequence = computed(() => review && flow.mediaType === 'sequence')
const sortable = computed(() => !review || sequence.value)
const canMove = computed(() => sortable.value && (!review || flow.canReview) && !query.value && !issuesOnly.value)
const issues = computed(() => review && flow.activeItems.some(item => item.blockers.length))
const names = ['importAscending', 'importDescending', 'importReverse'] as const
const sorts = computed(() => (['ascending', 'descending', 'reverse'] as const).map((direction, index) => ({
  label: t(names[index]!), command: () => flow.sortItems(direction),
})))
const root = computed<TreeEntry<number>>(() => {
  const search = query.value.trim().toLocaleLowerCase()
  const children: TreeEntry<number>[] = []
  items.value.forEach((item, index) => {
    const row = review ? flow.activeItems[index] : undefined
    if (issuesOnly.value && issues.value && !row?.blockers.length) return
    if (search && !item.name.toLocaleLowerCase().includes(search)) return
    children.push({ key: String(row?.source_index ?? index), type: 'node', label: item.name, data: index,
      icon: flow.mediaType === 'video' ? 'icon-[lucide--video]' : 'icon-[lucide--image]' })
  })
  return { key: 'files', label: t('files'), type: 'folder', icon: '', children }
})
function move(index: number, to: number) {
  if (canMove.value) flow.moveItem(review ? flow.activeItems[index]!.source_index : index, to - index)
}
function actions(index: number): MenuItem[] {
  const item = items.value[index]!
  const last = items.value.length - 1
  const menu: MenuItem[] = []
  if (canMove.value) menu.push(
    { label: t('moveUp', { name: item.name }), disabled: index === 0, command: () => move(index, index - 1) },
    { label: t('moveDown', { name: item.name }), disabled: index === last, command: () => move(index, index + 1) },
    { label: t('importTop'), disabled: index === 0, command: () => move(index, 0) },
    { label: t('importBottom'), disabled: index === last, command: () => move(index, last) },
  )
  if (review) menu.push({ label: t('assetFileInfo'), command: () => { info.value = flow.activeItems[index] } })
  return menu
}
function drop(index: number) {
  if (dragIndex.value !== undefined) move(dragIndex.value, index)
  over.value = dragIndex.value = undefined
}
function message(index: number) {
  const item = review && flow.activeItems[index]
  return item ? [...item.blockers, ...item.warnings].map(code => t(mediaReason(code, te))).join(' · ') : ''
}
</script>

<template>
  <div class="file-tools">
    <ResourceToolbar v-if="items.length > 12 || query" v-model:query="query" :placeholder="t('search')" />
    <div class="ap-line">
      <span>
        {{ t('files') }} <small v-if="!review">{{ items.length }}</small>
        <FieldHelp v-if="flow.mediaType === 'sequence' && items.length > 1" :label="t('files')" :text="t('helpFrameOrder')" />
      </span>
      <div class="ap-tools">
        <Button v-if="issues" variant="muted-textonly" size="sm" :aria-pressed="issuesOnly" @click="issuesOnly = !issuesOnly">
          {{ t(issuesOnly ? 'importShowAll' : 'importOnlyIssues') }}
        </Button>
        <Menu v-if="sortable && items.length > 1" :items="sorts">
          <template #trigger>
            <Button size="icon" variant="muted-textonly" icon="icon-[lucide--arrow-up-down]" :disabled="!canMove" :aria-label="t('sort')" :title="t('sort')" />
          </template>
        </Menu>
      </div>
    </div>
    <div v-if="info && flow.activeItems.includes(info)" ref="infoPanel" class="file-info">
      <Button size="icon" variant="muted-textonly" icon="icon-[lucide--x]" :aria-label="t('close')" @click="info = undefined" />
      <strong>{{ info.name }}</strong>
      <p v-if="info.stored_filename">{{ t('importFinalName', { name: info.stored_filename }) }}</p>
      <p v-if="info.blockers.length || info.warnings.length">{{ message(flow.activeItems.indexOf(info)) }}</p>
      <p v-if="info.source_format">{{ info.source_format.toUpperCase() }}</p>
    </div>
    <p v-if="!root.children?.length">{{ t('empty') }}</p>
  </div>
  <TreeExplorerV2 v-if="root.children?.length" v-model:expanded-keys="expanded" class="import-tree" :root :aria-label="t('files')">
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
        @dragover.prevent.stop="dragIndex !== undefined && (over = node.data)" @dragleave="over = undefined" @drop.prevent.stop="drop(node.data!)">{{ node.label }}<small v-if="review && flow.changedPlan && !sequence"> → {{ flow.activeItems[node.data!]?.asset_name }}</small></span>
    </template>
    <template #actions="{ node }">
      <div class="row-actions" @click.stop>
        <Button v-if="message(node.data!)" class="issue" :class="flow.activeItems[node.data!]?.blockers.length ? 'text-destructive' : 'text-muted-foreground'" size="icon" variant="muted-textonly" icon="icon-[lucide--triangle-alert]"
          :title="message(node.data!)" :aria-label="message(node.data!)" @click="info = flow.activeItems[node.data!]" />
        <Menu v-if="review || (canMove && items.length > 1)" :items="actions(node.data!)">
          <template #trigger>
            <Button size="icon" variant="muted-textonly" icon="icon-[lucide--ellipsis]" :disabled="review && !flow.canReview"
              :title="t('moreActions')" :aria-label="t('importMore', { name: node.label })" />
          </template>
        </Menu>
        <Button size="icon" variant="muted-textonly" icon="icon-[lucide--x]" :disabled="review && (!flow.canReview || items.length === 1)"
          :title="t('removeFromPlan')" :aria-label="t('importRemove', { name: node.label })"
          @click="flow.removeItem(review ? flow.activeItems[node.data!]!.source_index : node.data!)" />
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
