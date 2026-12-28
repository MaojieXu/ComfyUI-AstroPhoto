<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { computed, onDeactivated, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import EquipmentFilterMenu from './EquipmentFilterMenu.vue'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import ResourcePreview from '@/shared/components/comfyui/ResourcePreview.vue'
import EquipmentPreviewCard from './EquipmentPreviewCard.vue'
import type { Device, EquipmentSetup } from '../model/types'
import ResourceSortMenu from '@/shared/components/ResourceSortMenu.vue'
import ResourceFilterTags from '@/shared/components/ResourceFilterTags.vue'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import { kinds, type DeviceKind } from '../model/equipmentFields'
import { equipmentTree, type EquipmentEntry } from '../model/equipmentTree'
import type { useEquipmentList, useSetupDetails } from '../composables/useEquipmentList'

const props = defineProps<{
  list: ReturnType<typeof useEquipmentList>
  details: ReturnType<typeof useSetupDetails>
  setupsAvailable: boolean
  devicesAvailable: boolean
}>()
const emit = defineEmits<{
  createEquipmentSetup: [triggerButton: HTMLElement]
  setup: [id: number, button: HTMLElement, key: string]
  open: [id: number, button: HTMLElement, key: string]
  create: [kind: DeviceKind, button: HTMLElement]
}>()
const { t } = useI18n()
const { query, filters, sort, direction, status, expanded, sections, find, load } = props.list
const disabled = computed(() => !props.devicesAvailable && !props.setupsAvailable)
const search = ref('')
watch(query, value => { if (!value && search.value.trim()) search.value = '' })
const filterOpen = ref(false)
const filterMenu = useTemplateRef<InstanceType<typeof EquipmentFilterMenu>>('filterMenu')
const toolbar = useTemplateRef('toolbar')
let pendingFocus: string | undefined
const add = useTemplateRef<InstanceType<typeof Button>>('add')
const waiting = computed(() => sections.value.some(s => s.loading && !s.page))
const filtered = computed(() => !!query.value || status.value !== 'active' || sections.value.length < 6)
const root = computed(() => equipmentTree(
  sections.value.filter(section => !query.value || section.page?.total !== 0), t,
  id => props.details.error(id) ? 'failed' : props.details.get(id),
))
const messages = computed(() => sections.value.filter(s => s.error))
const empty = computed(() => {
  const available = sections.value.filter(s => s.group === 'combinations' ? props.setupsAvailable : props.devicesAvailable)
  return available.length && available.every(s => s.page?.total === 0 && !s.error)
})
const createItems = computed<MenuItem[]>(() => [
  ...(props.setupsAvailable ? [
    { label: t('newSetup'), command: () => { if (add.value) emit('createEquipmentSetup', add.value.$el) } },
    { separator: true as const },
  ] : []),
  ...kinds.map((deviceKind): MenuItem => {
    function openDeviceEditor() {
      if (add.value) emit('create', deviceKind, add.value.$el)
    }
    return { label: t('addKind', { kind: t(deviceKind) }), command: openDeviceEditor }
  }),
])

const preview = shallowRef<{ anchor: HTMLElement; panel?: HTMLElement; item: Device | EquipmentSetup }>()
function clearPreview() { preview.value = undefined }

function showPreview(node: EquipmentEntry | undefined, anchor: EventTarget | null) {
  if (!node && anchor !== preview.value?.anchor) return
  const item = node?.data?.profile
  if (filterOpen.value || !node || !item || !(anchor instanceof HTMLElement)) return clearPreview()
  const parentId = node.data?.parentSetupId
  const source = sections.value.find(section => section.group === (parentId ? 'combinations' : node.data?.group))
  if (!source || source.loading || source.error || (source.group === 'combinations' ? !props.setupsAvailable : !props.devicesAvailable))
    return clearPreview()
  if (parentId && !props.details.ready(parentId)) return clearPreview()
  preview.value = { anchor, panel: anchor.closest<HTMLElement>('.ap-panel') ?? undefined, item }
}

watch([root, expanded, search, filterOpen, () => props.devicesAvailable, () => props.setupsAvailable], clearPreview)

function open(node: EquipmentEntry, event: MouseEvent) {
  clearPreview()
  if (node.data?.more) return load(node.data.group, true)
  if (node.data?.retrySetup) return props.details.retry(node.data.retrySetup)
  if (props.devicesAvailable && node.data?.deviceId && event.currentTarget instanceof HTMLElement) {
    emit('open', node.data.deviceId, event.currentTarget, node.key)
  }
}

onDeactivated(() => { clearPreview(); pendingFocus = undefined })
function restoreFocus(key?: string) {
  function contains(rows: EquipmentEntry[]): boolean {
    return rows.some(row => row.key === key || (expanded.value.includes(row.key) && contains(row.children ?? [])))
  }
  if (key && !contains(root.value.children ?? [])) key = key.split('/')[0]
  if (!key || !contains(root.value.children ?? [])) {
    toolbar.value?.focus()
    return
  }
  // A device can appear both in its category and in multiple groups.
  pendingFocus = key
  const mounted = Array.from(directory.value?.querySelectorAll('[data-entry]') ?? [])
    .find(el => el.getAttribute('data-entry') === key)
  focusMounted(mounted, key)
}
function focusMounted(el: unknown, key: string) {
  if (pendingFocus !== key || !(el instanceof HTMLElement)) return
  pendingFocus = undefined
  requestAnimationFrame(() => {
    const target = el instanceof HTMLButtonElement ? el : el.closest<HTMLElement>('[role="treeitem"]')
    target?.focus()
  })
}
const directory = useTemplateRef('directory')
function restoreScroll(offset: number) {
  const panel = directory.value?.closest<HTMLElement>('[data-tree-scroll]')
  if (panel) panel.scrollTop = offset
}
function scrollOffset() {
  return directory.value?.closest<HTMLElement>('[data-tree-scroll]')?.scrollTop ?? 0
}
defineExpose({ restoreFocus, restoreScroll, scrollOffset })
</script>

<template>
  <section ref="directory" class="resource-browser">
    <ResourceToolbar ref="toolbar" v-model:query="search" :disabled :placeholder="t('deviceSearch')" @search="find">
      <template #filter>
        <EquipmentFilterMenu ref="filterMenu" v-model:open="filterOpen" v-model:filters="filters" v-model:status="status" :disabled />
      </template>
      <template #sort>
        <ResourceSortMenu v-model:sort="sort" v-model:direction="direction" :fields="['created','name'] as const" :disabled />
      </template>
      <template #add>
        <Menu :items="createItems">
          <template #trigger>
            <Button ref="add" :disabled="!devicesAvailable" type="button" variant="secondary" size="icon" icon="icon-[lucide--plus]" :title="t('addDevice')" :aria-label="t('addDevice')" />
          </template>
        </Menu>
      </template>
    </ResourceToolbar>
    <ResourceFilterTags class="mx-4" :tags="filterMenu?.tags ?? []" />
    <InlineFeedback v-for="sectionFailure in messages" :key="sectionFailure.group" class="notice" severity="error"
      :message="[t(sectionFailure.group), t('failedList'), sectionFailure.page ? t('staleData') : ''].filter(Boolean).join(' · ')">
      <RequestReference :error="sectionFailure.error" />
      <Button size="md" variant="secondary" @click="load(sectionFailure.group)">{{ t('retry') }}</Button>
    </InlineFeedback>
    <p v-if="waiting" class="notice" role="status">{{ t('deviceLoading') }}</p>
    <div v-else-if="empty" class="notice" role="status">
      {{ t(filtered ? 'noResults' : 'noDevices') }}
    </div>
    <TreeExplorerV2 v-model:expanded-keys="expanded" :root :aria-label="t('devices')" @select-tree-node="open" @preview="showPreview">
      <template #icon="{ node }">
        <span v-if="node.type === 'folder' && !node.children?.length" aria-hidden="true" class="arrow-space size-4 shrink-0" />
        <i :class="node.icon" class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      </template>
      <template #label="{ node }">
        <button
          v-if="node.data?.setupId" :data-entry="node.key" :ref="el => focusMounted(el, node.key)"
          type="button" class="setup-name"
          @keydown.stop
          @click.stop="clearPreview(); emit('setup', node.data.setupId, $event.currentTarget as HTMLElement, node.key)"
        >{{ node.label }}</button>
        <span v-else :role="node.data?.retrySetup ? 'alert' : undefined" :data-entry="node.key" :ref="el => focusMounted(el, node.key)">{{ node.label }}</span>
      </template>
      <template #actions="{ node }">
        <template v-if="node.type === 'folder' && node.data">
          <small class="quantity">{{ node.data.count ?? '—' }}</small>
          <Button
            v-if="!node.data.setupId && devicesAvailable && node.data.group !== 'combinations'"
            size="icon-sm"
            variant="muted-textonly"
            class="quick-add"
            icon="icon-[lucide--plus]"
            :aria-label="t('addKind', { kind: node.label })"
            :title="t('addKind', { kind: node.label })"
            @keydown.stop
            @click.stop="emit('create', node.data.group, $event.currentTarget as HTMLElement)"
          />
        </template>
      </template>
    </TreeExplorerV2>
    <ResourcePreview v-if="preview" :anchor="preview.anchor" :panel="preview.panel" @close="clearPreview">
      <EquipmentPreviewCard :item="preview.item" />
    </ResourcePreview>
    <div v-if="!devicesAvailable" class="notice"><slot /></div>
    <p v-else-if="!setupsAvailable && filters.combinations" class="notice" role="status">{{ t('setupsUnavailable') }}</p>
  </section>
</template>

<style scoped src="@/styles/resourceBrowser.css"></style>
<style scoped>
.arrow-space { display: inline-block; width: 1rem; }
.setup-name {
  display: block;
  width: 100%;
  color: inherit;
  font: inherit;
  text-align: start;
  background: transparent;
  border: 0;
  padding: 0;
  cursor: pointer;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.setup-name:focus-visible { outline: 1px solid currentColor; outline-offset: -1px; }
.quick-add { opacity: 0; }
.resource-browser :deep([role="treeitem"]:is(:hover, :focus-within) .quick-add) { opacity: 1; }
@media (hover: none) { .quick-add { opacity: 1; } }
</style>
