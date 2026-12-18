<script setup lang="ts">
import { computed, onActivated, onDeactivated, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button, Menu } from '@/shared/ui'
import FilterDropdown from '@/shared/components/comfyui/FilterDropdown.vue'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import type { Train } from '../model/types'
import type { DeviceKind } from '../model/deviceSpecifications'
import { equipmentTree, groups, kinds, type EquipmentEntry } from '../model/equipmentTree'
import { useEquipmentList } from '../composables/useEquipmentList'

const props = defineProps<{ client: ApiClient, trainsAvailable: boolean, devicesAvailable: boolean }>()
const emit = defineEmits<{ train: [train: Train, button: HTMLElement, key: string]; open: [id: string, button: HTMLElement, key: string], create: [kind: DeviceKind, button: HTMLElement] }>()
const { t } = useI18n()
const { query, devices, trains, refresh, pause, resume } = useEquipmentList(
  props.client, props.trainsAvailable, props.devicesAvailable,
)
const disabled = computed(() => !props.devicesAvailable && !props.trainsAvailable)
const search = ref('')
const order = ref('original')
const filters = ref<Record<string, boolean>>(Object.fromEntries(groups.map(key => [key, true])))
const labels = computed(() => Object.fromEntries(groups.map(key => [key, t(key)])))
const manual = ref<string[]>([])
const matches = ref<string[]>([])
const expanded = computed({
  get: () => query.value ? matches.value : manual.value,
  set: keys => { (query.value ? matches : manual).value = keys },
})
const toolbar = useTemplateRef('toolbar')
let pendingFocus: string | undefined
const add = useTemplateRef<InstanceType<typeof Button>>('add')
const waiting = computed(() => devices.loading.value || trains.loading.value)
const root = computed(() => equipmentTree(
  devices.items.value, trains.items.value, filters.value, t, order.value === 'alphabetical',
  !!query.value.trim(), props.devicesAvailable && !devices.loading.value && !devices.failure.value,
  props.trainsAvailable && !trains.loading.value && !trains.failure.value,
))
const messages = computed(() => [
  { key: 'failedList', error: devices.failure.value },
  { key: 'failedTrains', error: trains.failure.value },
].filter(item => item.error))
const createItems = computed(() => kinds.map(kind => ({
  label: t(kind), command: () => {
    if (add.value) emit('create', kind, add.value.$el)
  },
})))

function open(node: EquipmentEntry, event: MouseEvent) {
  if (props.devicesAvailable && node.data?.deviceId && event.currentTarget instanceof HTMLElement) {
    emit('open', node.data.deviceId, event.currentTarget, node.key)
  }
}

function find(value: string) {
  query.value = value.trim()
  if (query.value) matches.value = [...groups]
}

onDeactivated(() => {
  pendingFocus = undefined
  pause()
})
onActivated(resume)
function restoreFocus(key?: string) {
  function contains(rows: EquipmentEntry[]): boolean {
    return rows.some(row => row.key === key || (expanded.value.includes(row.key) && contains(row.children ?? [])))
  }
  if (!key || !contains(root.value.children ?? [])) {
    toolbar.value?.focus()
    return
  }
  // A device can appear both in its category and in multiple groups.
  pendingFocus = key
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
defineExpose({ refresh, restoreFocus, restoreScroll })
</script>

<template>
  <section ref="directory" class="resource-browser">
    <ResourceToolbar ref="toolbar" v-model:query="search" v-model:order="order" :disabled :placeholder="t('deviceSearch')" @search="find">
      <template #filter>
        <FilterDropdown v-model="filters" :disabled :filter-labels="labels" :label="t('type')" />
      </template>
      <template #add>
        <Menu :items="createItems">
          <template #trigger>
            <Button ref="add" :disabled="!devicesAvailable" type="button" variant="secondary" size="icon" icon="icon-[lucide--plus]" :title="t('addDevice')" :aria-label="t('addDevice')" />
          </template>
        </Menu>
      </template>
    </ResourceToolbar>
    <div v-for="item in messages" :key="item.key" class="notice ap-line" role="alert">
      <span>{{ t(item.key) }} <RequestReference :error="item.error" /></span>
      <Button size="md" variant="secondary" @click="refresh">{{ t('retry') }}</Button>
    </div>
    <p v-if="waiting" class="notice" role="status">{{ t('deviceLoading') }}</p>
    <p v-else-if="!root.children?.length && !messages.length" class="notice" role="status">{{ t('noResults') }}</p>
    <p v-else-if="devicesAvailable && !query && !devices.items.value.length && !devices.failure.value" class="notice" role="status">{{ t('noDevices') }}</p>
    <TreeExplorerV2 v-model:expanded-keys="expanded" :root :aria-label="t('devices')" @node-click="open">
      <template #icon="{ node }">
        <span v-if="node.type === 'folder' && !node.children?.length" aria-hidden="true" class="arrow-space size-4 shrink-0" />
        <i :class="node.icon" class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      </template>
      <template #label="{ node }">
        <button
          v-if="node.data?.train" :ref="el => focusMounted(el, node.key)"
          type="button" class="train-name"
          @keydown.stop
          @click.stop="emit('train', node.data.train, $event.currentTarget as HTMLElement, node.key)"
        >{{ node.label }}</button>
        <span v-else :ref="el => focusMounted(el, node.key)">{{ node.label }}</span>
      </template>
      <template #actions="{ node }">
        <template v-if="node.type === 'folder' && node.data">
          <small class="quantity">{{ node.data.count ?? '—' }}</small>
          <Button
            v-if="!node.data.train && devicesAvailable && node.data.group !== 'combinations'"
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
    <div v-if="!devicesAvailable" class="notice"><slot /></div>
    <p v-else-if="!trainsAvailable && filters.combinations" class="notice" role="status">{{ t('trainsUnavailable') }}</p>
  </section>
</template>

<style scoped src="@/styles/resourceBrowser.css"></style>
<style scoped>
.arrow-space { display: inline-block; width: 1rem; }
.train-name {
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
.train-name:focus-visible { outline: 1px solid currentColor; outline-offset: -1px; }
.quick-add { opacity: 0; }
.resource-browser :deep([role="treeitem"]:is(:hover, :focus-within) .quick-add) { opacity: 1; }
@media (hover: none) { .quick-add { opacity: 1; } }
</style>
