<script setup lang="ts">
import { computed, nextTick, onActivated, onDeactivated, provide, ref, shallowRef, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { receiptsKey, useEquipmentReceipts } from './composables/useEquipmentReceipts'
import RequestReference from '@/runtime/components/RequestReference.vue'
import RuntimeFeedback from '@/runtime/components/RuntimeFeedback.vue'
import { Button } from '@/shared/ui'
import EquipmentSetupForm from './components/EquipmentSetupForm.vue'
import EquipmentTree from './components/EquipmentTree.vue'
import EquipmentSetupDetails from './components/EquipmentSetupDetails.vue'
import DeviceDetails from './components/DeviceDetails.vue'
import DeviceForm from './components/DeviceForm.vue'
import { useEquipmentList, useSetupDetails } from './composables/useEquipmentList'
import type { DeviceDetail, SetupDetail, Owner, StorageTarget, Sync } from './model/types'
import type { DeviceKind } from './model/equipmentFields'

const { owner, sync } = defineProps<{ owner: Owner; sync: Sync }>()
const emit = defineEmits<{ top: [] }>()
const { t } = useI18n()
const receipts = useEquipmentReceipts(owner, (isSetup, id, deleted) => {
  const current = view.value
  if (deleted && (current.name === 'setup' || current.name === 'detail')
    && (current.name === 'setup') === isSetup && current.id === id) changed(true)
  sync.invalidateScope('equipment')
})
provide(receiptsKey, receipts)
const { visible: unresolved } = receipts
type View = { name: 'list' } | { name: 'detail'; id: number; initial?: DeviceDetail }
  | { name: 'setup'; id: number; focusId?: number }
  | { name: 'setupForm'; original?: SetupDetail; copy: boolean; target: StorageTarget }
  | { name: 'form'; kind: DeviceKind; original?: DeviceDetail; target: StorageTarget }
const view = shallowRef<View>({ name: 'list' })
const editingSession = ref(0)
const list = useTemplateRef('list')
const editor = useTemplateRef('editor')
const setupEditor = useTemplateRef('setupEditor')
const { state: runtime, offline } = owner
const devicesAvailable = computed(() => !!owner.availableStorageTarget('equipment'))
const setupsAvailable = computed(() => !!owner.availableStorageTarget('equipment_setups'))
const active = ref(true)
onActivated(() => { active.value = true })
onDeactivated(() => { active.value = false })
const covered = computed(() => view.value.name !== 'list')
const catalog = useEquipmentList(owner, sync, active, covered)
const expandedIds = computed(() => {
  const keys = catalog.expanded.value
  const ids: number[] = []
  if (keys.includes('combinations')) {
    const page = catalog.sections.value.find(section => section.group === 'combinations')?.page
    for (const item of page?.items ?? []) if (keys.includes('combinations/' + item.id)) ids.push(item.id)
  }
  if (view.value.name === 'setup') ids.push(view.value.id)
  if (view.value.name === 'setupForm' && view.value.original && view.value.target.instanceId === runtime.value.snapshot?.storage.instance_id) ids.push(view.value.original.id)
  return ids
})
// null exposes the full tree; otherwise only the open setup needs live reads.
const foreground = computed(() => {
  const current = view.value
  if (current.name === 'list') return null
  if (current.name === 'setup') return current.id
  return current.name === 'setupForm' ? current.original?.id : undefined
})
const details = useSetupDetails(owner, sync, expandedIds, active, foreground)
const setupError = computed(() => view.value.name === 'setup' ? details.error(view.value.id) : undefined)
const setup = computed(() => view.value.name === 'setup' ? details.get(view.value.id) : undefined)
let originKey: string | undefined
let listOffset = 0
type Location = { name: 'detail' | 'setup'; id: number; offset: number }
const history: Location[] = []
const editingSetup = computed(() => view.value.name === 'setupForm' ? view.value.original : undefined)
const latest = computed(() => {
  const value = editingSetup.value && details.get(editingSetup.value.id)
  return value === 'failed' ? undefined : value
})
let refreshOnExit = false
let instance: string | undefined

watch(runtime, state => {
  if (state.phase !== 'ready' || state.snapshot.storage.status !== 'ready') return
  const id = state.snapshot.storage.instance_id
  if (instance && instance !== id) {
    history.length = 0
    originKey = undefined
    listOffset = 0
    catalog.expanded.value = []
    if (view.value.name !== 'form' && view.value.name !== 'setupForm') view.value = { name: 'list' }
  }
  instance = id
}, { immediate: true, flush: 'sync' })

function remember(button: HTMLElement, key?: string) {
  originKey = key
  listOffset = button.closest<HTMLElement>('[data-tree-scroll]')?.scrollTop ?? 0
}

function rememberDetail() {
  const current = view.value
  if (current.name === 'setup' || current.name === 'detail') {
    history.push({ name: current.name, id: current.id, offset: list.value?.scrollOffset() ?? 0 })
  }
}

function open(id: number, button?: HTMLElement, key?: string) {
  if (!devicesAvailable.value) return
  if (button) remember(button, key)
  if (history.at(-1)?.name === 'detail' && history.at(-1)?.id === id) return void back()
  rememberDetail()
  view.value = { name: 'detail', id }
  emit('top')
}

function showSetup(id: number, button?: HTMLElement, key?: string) {
  if (!setupsAvailable.value) return
  if (button) remember(button, key)
  if (history.at(-1)?.name === 'setup' && history.at(-1)?.id === id) return void back()
  rememberDetail()
  view.value = { name: 'setup', id }
  emit('top')
}

function editSetup(original?: SetupDetail, copy = false, button?: HTMLElement) {
  if (!setupsAvailable.value || ((!original || copy) && !devicesAvailable.value)) return
  if (button) remember(button)
  editingSession.value++
  view.value = { name: 'setupForm', original, copy, target: owner.storageTarget() }
  emit('top')
}

function refreshSetup() {
  if (editingSetup.value) details.retry(editingSetup.value.id)
}

function savedSetup(record: SetupDetail, changeCount: number) {
  catalog.refresh()
  refreshOnExit = false
  if (view.value.name === 'setupForm' && view.value.original && view.value.original.id !== record.id)
    history.push({ name: 'setup', id: view.value.original.id, offset: 0 })
  view.value = { name: 'setup', id: record.id }
  if (changeCount === sync.changeCount('equipment')) details.accept(record)
  else details.retry(record.id)
  emit('top')
}

function changed(deleted: boolean) {
  catalog.refresh()
  if (deleted) {
    history.length = 0
    void back()
  } else if (view.value.name === 'setup') details.retry(view.value.id)
  else if (view.value.name === 'detail') details.refreshMember(view.value.id)
}

function create(kind: DeviceKind, button: HTMLElement) {
  if (!devicesAvailable.value) return
  remember(button)
  view.value = { name: 'form', kind, target: owner.storageTarget() }
  emit('top')
}

function edit(device: DeviceDetail) {
  if (!devicesAvailable.value) return
  editingSession.value++
  view.value = { name: 'form', kind: device.equipment_type, original: device, target: owner.storageTarget() }
  emit('top')
}

function saved(device: DeviceDetail, changeCount: number) {
  details.refreshMember(device.id)
  refreshOnExit = false
  catalog.refresh()
  view.value = { name: 'detail', id: device.id,
    initial: changeCount === sync.changeCount('equipment') ? device : undefined }
  emit('top')
}

async function back() {
  const current = view.value
  if (refreshOnExit) {
    refreshOnExit = false
    catalog.refresh()
    if (current.name === 'setupForm' && current.original && current.target.instanceId === instance)
      details.retry(current.original.id)
  }
  if (current.name === 'form' || current.name === 'setupForm') {
    if (current.original && current.target.instanceId === instance) {
      if (current.name === 'form' && devicesAvailable.value) {
        view.value = { name: 'detail', id: current.original.id }
        return
      }
      if (current.name === 'setupForm' && setupsAvailable.value) {
        view.value = { name: 'setup', id: current.original.id }
        return
      }
    }
  } else {
    const previous = history.pop()
    if (previous && (previous.name === 'setup' ? setupsAvailable.value : devicesAvailable.value)) {
      view.value = previous.name === 'setup'
        ? { name: 'setup', id: previous.id, focusId: current.name === 'detail' ? current.id : undefined }
        : { name: 'detail', id: previous.id }
      await nextTick()
      list.value?.restoreScroll(previous.offset)
      return
    }
  }
  history.length = 0
  view.value = { name: 'list' }
  await nextTick()
  if (view.value.name !== 'list') return
  list.value?.restoreScroll(listOffset)
  list.value?.restoreFocus(originKey)
}

async function canLeave() {
  const form = editor.value ?? setupEditor.value
  if (!form) return true
  if (!await form.canLeave()) return false
  await back()
  return true
}
defineExpose({ canLeave })
</script>

<template>
  <div v-for="[key, entry] in unresolved" :key="key" class="receipt" role="alert">
    {{ entry.name }} · {{ t(entry.message!) }} <RequestReference :error="entry.error" />
    <Button size="sm" variant="secondary" :disabled="entry.checking || !(entry.setup ? setupsAvailable : devicesAvailable)"
      @click="receipts.verify(key)">{{ t('verifySave') }}</Button>
    <Button v-if="!entry.checking && ['absentUnconfirmed', 'draftMatch', 'differentRecord'].includes(entry.message!)"
      size="sm" variant="muted-textonly" @click="receipts.finish(key)">{{ t('dismissReceipt') }}</Button>
  </div>
  <EquipmentTree
    v-show="view.name === 'list'"
    ref="list" :list="catalog" :details :setups-available :devices-available
    @open="open" @setup="showSetup" @create="create" @new-setup="editSetup(undefined, false, $event)"
  >
    <RuntimeFeedback :runtime :offline capability="equipment" :actions="{ checkStatus: sync.checkIdentity }" />
  </EquipmentTree>
  <template v-if="view.name === 'form'">
    <RuntimeFeedback v-if="!devicesAvailable" :runtime :offline capability="equipment" :actions="{ checkStatus: sync.checkIdentity }" />
    <DeviceForm
      :key="editingSession" ref="editor" :owner :sync :target="view.target" :initial-kind="view.kind"
      :original="view.original" @cancel="back" @invalidate="refreshOnExit = true" @saved="saved" @reloaded="edit"
    />
  </template>
  <template v-else-if="view.name === 'setupForm'">
    <RuntimeFeedback v-if="!setupsAvailable || !devicesAvailable" :runtime :offline
      :capability="!setupsAvailable ? 'equipment_setups' : 'equipment'" :actions="{ checkStatus: sync.checkIdentity }" />
    <EquipmentSetupForm :key="editingSession" ref="setupEditor" :owner :sync :target="view.target"
      :original="view.original" :copy="view.copy" :latest :read-error="view.original && details.error(view.original.id)" :devices-available
      :ready="!!view.original && details.ready(view.original.id)"
      @saved="savedSetup" @refresh="refreshSetup" @reload="editSetup($event)" @cancel="back"
      @invalidate="refreshOnExit = true" />
  </template>
  <DeviceDetails v-else-if="view.name === 'detail'" :key="view.id" :owner :sync :id="view.id" :initial="view.initial"
    :setups-available @back="back" @edit="edit" @changed="changed" @setup="showSetup" />
  <template v-else-if="view.name === 'setup'">
    <div v-if="setupError && setup && setup !== 'failed'" role="alert">
      {{ t('refreshStale') }} <RequestReference :error="setupError" />
      <Button size="md" variant="secondary" @click="details.retry(view.id)">{{ t('retry') }}</Button>
    </div>
    <EquipmentSetupDetails v-if="setup && setup !== 'failed'" :setup :focus-id="view.focusId"
      :owner :ready="details.ready(view.id)" :devices-available @open="open" @back="back"
      @edit="editSetup($event)" @copy="editSetup($event, true)" @changed="changed" />
    <div v-else class="ap-line">
      <Button variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="back" />
      <RuntimeFeedback v-if="!setupsAvailable" :runtime :offline capability="equipment_setups" :actions="{ checkStatus: sync.checkIdentity }" />
      <template v-else-if="setup === 'failed'">
        <span role="alert">{{ t(setupError instanceof ApiError && setupError.status === 404 ? 'recordGone' : 'failedDetail') }}
          <RequestReference :error="setupError" />
        </span>
        <Button size="md" @click="details.retry(view.id)">{{ t('retry') }}</Button>
      </template>
      <span v-else role="status">{{ t('loading') }}</span>
    </div>
  </template>
</template>

<style scoped>
.receipt { padding: .5rem 1rem; color: var(--muted-foreground); overflow-wrap: anywhere; }
</style>
