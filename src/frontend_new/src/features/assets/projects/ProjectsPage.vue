<script setup lang="ts">
import { useHostNotifications } from '@/host/notifications'
import { computed, nextTick, shallowRef, useTemplateRef, watch } from 'vue'
import type { AssetImportContext } from '../model/types'
import ResourceFilterTags from '@/shared/components/ResourceFilterTags.vue'
import ResourceSortMenu from '@/shared/components/ResourceSortMenu.vue'
import ProjectTreeActions from './components/ProjectTreeActions.vue'
import ProjectFilterMenu from './components/ProjectFilterMenu.vue'
import ProjectPreviewCard from './components/ProjectPreviewCard.vue'
import RequestReference from '@/runtime/components/RequestReference.vue'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import AssetLibrary from '../components/AssetLibrary.vue'
import OrganizationTree, { type OrganizationGroup } from '../components/OrganizationTree.vue'
import AssetPicker from '../components/AssetPicker.vue'
import ProjectActionForm, { type ProjectAction } from './components/ProjectAction.vue'
import { useProjects, type Owner, type Sync } from './composables/useProjects'
import { projectTree } from './model/projects'
import { useProjectText } from './model/messages'

const props = defineProps<{ owner: Owner; sync: Sync }>()
const emit = defineEmits<{ operationAccepted: [operationId: number] }>()
const { t, common, locale } = useProjectText()
const { selected, target, instance, search, term, filters, sort, direction, page, record, expanded, details, state, ready, more, morePending, moreError, retry } =
  useProjects(props.owner, props.sync)
const filtersOpen = shallowRef(false)
const menuOpen = shallowRef(false)
const filterMenu = useTemplateRef<InstanceType<typeof ProjectFilterMenu>>('filterMenu')
const tags = computed(() => filterMenu.value?.tags ?? [])
const summaries = computed(() => new Map(page.value?.items.map(item => [item.id, item])))
const action = shallowRef<ProjectAction>()
const notify = useHostNotifications()
const list = useTemplateRef('list')
const toolbar = useTemplateRef('toolbar')
const project = computed(() => selected.value ? record(selected.value) : undefined)
const writable = computed(() => !!selected.value && ready(selected.value))
const trees = computed(() => {
  const entries = new Map<number, ReturnType<typeof projectTree>>()
  for (const id of details.keys()) {
    const row = record(id)
    if (row) entries.set(id, projectTree(row, row.name))
  }
  return entries
})
const groups = computed<OrganizationGroup[]>(() => (page.value?.items ?? []).map(item => {
  const reader = details.get(item.id)
  const failed = reader?.state.value.phase === 'failed'
  const root = failed ? undefined : trees.value.get(item.id)?.roots[0]
  return {
    ...root, key: 'project/' + item.id, label: item.name, count: item.asset_count, directCount: root?.count,
    pending: !root, retry: failed ? reader.refresh : undefined,
  }
}))
function projectId(group: OrganizationGroup) {
  return group.filters?.project_id ?? Number(group.key.split('/')[1])
}
const dates = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: 'medium', timeStyle: 'short' }))
watch(instance, () => {
  action.value = undefined
  menuOpen.value = filtersOpen.value = false
})
function open(id: number) {
  selected.value = id
}
async function back() {
  const id = selected.value
  selected.value = undefined
  await nextTick()
  const row = list.value?.querySelector('[data-asset-key="project/' + id + '"]')?.closest<HTMLElement>('[role="treeitem"]')
  if (row) row.focus({ preventScroll: true })
  else toolbar.value?.focus()
}
function saved(id?: number, message?: string) {
  const created = action.value?.kind === 'createProject'
  action.value = undefined
  if (created && id) {
    search.value = term.value = ''
    filters.value = {}
    expanded.value = [...expanded.value, 'project/' + id]
  }
  if (!id) selected.value = undefined
  if (message) notify?.('info', message)
}
function toggleMenu(group: OrganizationGroup, value: boolean) {
  menuOpen.value = value
  if (value && group.pending && !expanded.value.includes(group.key)) expanded.value = [...expanded.value, group.key]
}
function folderActions(group: OrganizationGroup, startImport?: (context?: AssetImportContext) => void): MenuItem[] {
  const id = projectId(group)
  const projectRecord = record(id)
  const folderId = group.filters?.project_folder_id
  const folder = folderId && trees.value.get(id)?.groups.get(folderId)
  if (!projectRecord || !folder || !ready(id))
    return [{ label: group.retry ? common('retry') : common('loading'), disabled: !group.retry, command: group.retry }]
  function start(kind: 'createFolder' | 'renameFolder' | 'deleteFolder' | 'addAssets') {
    if (folder && projectRecord && record(id) === projectRecord && ready(id))
      action.value = { kind, folder, project: projectRecord }
  }
  if (startImport) return [
    { label: t('addAssets'), disabled: !props.owner.availableStorageTarget('assets'), command: () => start('addAssets') },
    { label: t('importNew'), disabled: !props.owner.availableStorageTarget('asset_import') || !props.owner.availableStorageTarget('tasks'),
      command: () => {
        if (record(id) !== projectRecord || !ready(id)) return
        const byId = new Map(projectRecord.folders.map(item => [item.id, item]))
        const path = []
        for (let item = byId.get(folder.filters.project_folder_id); item && item.parent_id !== null; item = byId.get(item.parent_id))
          path.unshift(item.name)
        startImport({ project: { project_id: id, folder_id: folder.filters.project_folder_id, path: [projectRecord.name, ...path].join(' / ') } })
      } },
    { separator: true },
    { label: t('createFolder'), command: () => start('createFolder') },
  ]
  if (folderId === projectRecord.root_folder_id) return [
    { label: t('projectInfo', { name: group.label }), command: () => open(id) },
    { label: t('editProject'), command: () => { action.value = { kind: 'editProject', project: projectRecord } } },
    { separator: true },
    { label: t('deleteProject'), command: () => { action.value = { kind: 'deleteProject', project: projectRecord } } },
  ]
  return [
    { label: t('renameFolder'), command: () => start('renameFolder') },
    { separator: true },
    { label: t('deleteFolder'), command: () => start('deleteFolder') },
  ]
}
function remove(group: OrganizationGroup, asset: { id: number; name: string }) {
  const folderId = group.filters?.project_folder_id
  const folder = folderId && trees.value.get(projectId(group))?.groups.get(folderId)
  const current = record(projectId(group))
  if (folder && current && ready(current.id)) action.value = { kind: 'removeReference', project: current, folder, asset }
}
const editingId = computed(() => action.value && 'project' in action.value ? action.value.project.id : undefined)
const feedback = computed(() => editingId.value ? details.get(editingId.value)?.state.value : state.value)
function retryCurrent() {
  if (editingId.value) details.get(editingId.value)?.refresh()
  else retry()
}
</script>

<template>
  <AssetLibrary :owner :sync @operation-accepted="emit('operationAccepted', $event)">
    <template #browser="{ library, active, startImport, importOpen }">
      <p v-if="feedback?.phase === 'failed'" role="alert" class="notice">
        {{ t('readFailed') }} <RequestReference :error="feedback.error" />
        <Button size="sm" variant="secondary" @click="retryCurrent">{{ common('retry') }}</Button>
      </p>
      <p v-else-if="feedback?.phase === 'loading' && (action || !project)" role="status" class="notice">{{ common('loading') }}</p>
      <div v-show="!action" class="projects">
        <section v-show="!selected" ref="list" data-tree-scroll class="project-list">
          <ResourceToolbar ref="toolbar" v-model:query="search" :placeholder="common('findProjects')" :disabled="!target" @search="term = $event.trim()">
            <template #filter>
              <ProjectFilterMenu ref="filterMenu" v-model="filters" v-model:open="filtersOpen" :disabled="!target" />
            </template>
            <template #sort>
              <ResourceSortMenu v-model:sort="sort" v-model:direction="direction" :fields="['updated', 'created', 'name', 'asset_count'] as const" :disabled="!target" />
            </template>
            <template #add>
              <Button type="button" size="icon" variant="secondary" icon="icon-[lucide--plus]" :aria-label="t('createProject')"
                :title="t('createProject')" :disabled="!target" @click="action = { kind: 'createProject' }" />
            </template>
          </ResourceToolbar>
          <ResourceFilterTags :tags />
          <template v-if="page">
            <p v-if="!page.items.length" class="notice" role="status">{{ t(tags.length ? 'filtered' : term ? 'noMatches' : 'noProjects') }}</p>
            <OrganizationTree v-model:expanded="expanded" :owner :sync :library :groups :tree-label="common('projects')" :active="active && !selected && !action && !importOpen"
              :preview-disabled="filtersOpen || menuOpen">
              <template #groupPreview="{ group }">
                <ProjectPreviewCard v-if="summaries.has(projectId(group))" :group :project="summaries.get(projectId(group))!" />
              </template>
              <template #groupActions="{ group }">
                <ProjectTreeActions :name="group.label" :additions="folderActions(group, startImport)"
                  :actions="folderActions(group)" @open="toggleMenu(group, $event)" />
              </template>
              <template #assetActions="{ group, asset, open: view }">
                <ProjectTreeActions :name="asset.name" @open="menuOpen = $event" :actions="[
                  { label: common('assetDetails'), command: view }, { separator: true },
                  { label: t('removeReference'), disabled: !ready(projectId(group)), command: () => remove(group, asset) },
                ]" />
              </template>
            </OrganizationTree>
            <p v-if="moreError" role="alert" class="notice">{{ t('readFailed') }} <RequestReference :error="moreError" /></p>
            <Button v-if="page.next_cursor" variant="secondary" size="sm" :disabled="morePending" @click="more">
              {{ common(moreError ? 'retry' : 'loadMore') }}
            </Button>
          </template>
        </section>
        <section v-if="selected" class="summary ap-scroll-body">
          <ResourceDetailHeader :title="project?.name ?? common('projects')" @back="back">
            <template v-if="project" #actions>
              <Button variant="secondary" size="sm" :disabled="!writable" @click="action = { kind: 'editProject', project }">{{ common('edit') }}</Button>
              <Menu :items="[{ label: t('deleteProject'), command: () => { if (project) action = { kind: 'deleteProject', project } } }]">
                <template #trigger>
                  <Button variant="muted-textonly" size="icon-sm" icon="icon-[lucide--ellipsis]" :title="common('moreActions')" :aria-label="common('moreActions')" :disabled="!writable" />
                </template>
              </Menu>
            </template>
          </ResourceDetailHeader>
          <template v-if="project">
            <h3 class="mt-4">{{ t('overview') }}</h3>
            <ResourceDetailFields :items="[
              { label: t('projectName'), value: project.name },
              { label: common('resourceSort_asset_count'), value: project.asset_count },
              { label: t('createdLabel'), value: dates.format(new Date(project.created_at_utc)) },
              { label: t('updatedLabel'), value: dates.format(new Date(project.updated_at_utc)) },
            ]" />
            <template v-if="project.notes">
              <h3 class="mt-6 border-t border-border pt-4">{{ t('projectNotes') }}</h3>
              <p class="whitespace-pre-wrap">{{ project.notes }}</p>
            </template>
          </template>
        </section>
        <p v-if="state?.phase === 'unavailable'" role="status" class="notice">{{ t('unavailable') }}</p>

      </div>
      <ProjectActionForm v-if="action" :action :owner :sync :current="editingId ? record(editingId) : undefined" :disabled="!!editingId && !ready(editingId)" @close="action = undefined" @saved="saved">
        <template #assets="{ select, cancel }">
          <AssetPicker :owner :sync @select="select" @cancel="cancel" />
        </template>
      </ProjectActionForm>
    </template>
  </AssetLibrary>
</template>

<style scoped>
.projects { display: flex; flex: 1; flex-direction: column; min-height: 0; margin-inline: -1rem; }
.project-list { display: flex; flex-direction: column; flex: 1; min-height: 0; }
.summary { overflow-y: auto; flex: 1; padding: .5rem 1rem; overflow-wrap: anywhere; }
.summary p { color: var(--muted-foreground); font-size: .8125rem; }
.notice { padding: .5rem 1rem; color: var(--muted-foreground); overflow-wrap: anywhere; }
</style>
