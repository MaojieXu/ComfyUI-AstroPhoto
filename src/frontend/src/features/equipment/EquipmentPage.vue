<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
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
const emit = defineEmits<{ scrollToTop: [] }>()
const { t } = useI18n()
const receipts = useEquipmentReceipts(owner, (isSetup, id, deleted) => {
  const current = equipmentView.value
  if (deleted && (current.name === 'setup' || current.name === 'detail')
    && (current.name === 'setup') === isSetup && current.id === id) changed(true)
  sync.invalidateScope('equipment')
})
provide(receiptsKey, receipts)
const { visible: unresolved } = receipts
type EquipmentView = { name: 'list' } | { name: 'detail'; id: number; initial?: DeviceDetail }
  | { name: 'setup'; id: number; focusId?: number }
  | { name: 'setupForm'; original?: SetupDetail; isCopy: boolean; target: StorageTarget }
  | { name: 'form'; deviceKind: DeviceKind; original?: DeviceDetail; target: StorageTarget }
const equipmentView = shallowRef<EquipmentView>({ name: 'list' })
const equipmentEditorMountRevision = ref(0)
const equipmentTree = useTemplateRef('equipmentTree')
const editor = useTemplateRef('editor')
const setupEditor = useTemplateRef('setupEditor')
const { state: runtime, offline } = owner
const devicesAvailable = computed(() => !!owner.availableStorageTarget('equipment'))
const setupsAvailable = computed(() => !!owner.availableStorageTarget('equipment_setups'))
const active = ref(true)
onActivated(() => { active.value = true })
onDeactivated(() => { active.value = false })
const isTreeCovered = computed(() => equipmentView.value.name !== 'list')
const catalog = useEquipmentList(owner, sync, active, isTreeCovered)
const expandedIds = computed(() => {
  const keys = catalog.expanded.value
  const ids: number[] = []
  if (keys.includes('combinations')) {
    const setupPage = catalog.sections.value.find(section => section.group === 'combinations')?.page
    for (const setupEntry of setupPage?.items ?? []) if (keys.includes('combinations/' + setupEntry.id)) ids.push(setupEntry.id)
  }
  if (equipmentView.value.name === 'setup') ids.push(equipmentView.value.id)
  if (equipmentView.value.name === 'setupForm' && equipmentView.value.original && equipmentView.value.target.instanceId === runtime.value.snapshot?.storage.instance_id) ids.push(equipmentView.value.original.id)
  return ids
})
// null exposes the full tree; otherwise only the open setup needs live reads.
const foreground = computed(() => {
  const current = equipmentView.value
  if (current.name === 'list') return null
  if (current.name === 'setup') return current.id
  return current.name === 'setupForm' ? current.original?.id : undefined
})
const details = useSetupDetails(owner, sync, expandedIds, active, foreground)
const setupError = computed(() => equipmentView.value.name === 'setup' ? details.error(equipmentView.value.id) : undefined)
const setup = computed(() => equipmentView.value.name === 'setup' ? details.get(equipmentView.value.id) : undefined)
let originKey: string | undefined
let listOffset = 0
type Location = { name: 'detail' | 'setup'; id: number; offset: number }
const history: Location[] = []
const editingSetup = computed(() => equipmentView.value.name === 'setupForm' ? equipmentView.value.original : undefined)
const latest = computed(() => {
  const currentSetup = editingSetup.value && details.get(editingSetup.value.id)
  return currentSetup === 'failed' ? undefined : currentSetup
})
let shouldRefreshOnExit = false
let instance: string | undefined

watch(runtime, runtimeState => {
  if (runtimeState.phase !== 'ready' || runtimeState.snapshot.storage.status !== 'ready') return
  const id = runtimeState.snapshot.storage.instance_id
  if (instance && instance !== id) {
    history.length = 0
    originKey = undefined
    listOffset = 0
    catalog.expanded.value = []
    if (equipmentView.value.name !== 'form' && equipmentView.value.name !== 'setupForm') equipmentView.value = { name: 'list' }
  }
  instance = id
}, { immediate: true, flush: 'sync' })

function remember(button: HTMLElement, key?: string) {
  originKey = key
  listOffset = button.closest<HTMLElement>('[data-tree-scroll]')?.scrollTop ?? 0
}

function rememberDetail() {
  const current = equipmentView.value
  if (current.name === 'setup' || current.name === 'detail') {
    history.push({ name: current.name, id: current.id, offset: equipmentTree.value?.scrollOffset() ?? 0 })
  }
}

function open(id: number, button?: HTMLElement, key?: string) {
  if (!devicesAvailable.value) return
  if (button) remember(button, key)
  if (history.at(-1)?.name === 'detail' && history.at(-1)?.id === id) return void back()
  rememberDetail()
  equipmentView.value = { name: 'detail', id }
  emit('scrollToTop')
}

function showSetup(id: number, button?: HTMLElement, key?: string) {
  if (!setupsAvailable.value) return
  if (button) remember(button, key)
  if (history.at(-1)?.name === 'setup' && history.at(-1)?.id === id) return void back()
  rememberDetail()
  equipmentView.value = { name: 'setup', id }
  emit('scrollToTop')
}

function editSetup(original?: SetupDetail, isCopy = false, button?: HTMLElement) {
  if (!setupsAvailable.value || ((!original || isCopy) && !devicesAvailable.value)) return
  if (button) remember(button)
  equipmentEditorMountRevision.value++
  equipmentView.value = { name: 'setupForm', original, isCopy, target: owner.storageTarget() }
  emit('scrollToTop')
}

function refreshSetup() {
  if (editingSetup.value) details.retry(editingSetup.value.id)
}

function savedSetup(savedSetupRecord: SetupDetail, changeCount: number) {
  catalog.refresh()
  shouldRefreshOnExit = false
  if (equipmentView.value.name === 'setupForm' && equipmentView.value.original && equipmentView.value.original.id !== savedSetupRecord.id)
    history.push({ name: 'setup', id: equipmentView.value.original.id, offset: 0 })
  equipmentView.value = { name: 'setup', id: savedSetupRecord.id }
  if (changeCount === sync.changeCount('equipment')) details.accept(savedSetupRecord)
  else details.retry(savedSetupRecord.id)
  emit('scrollToTop')
}

function changed(deleted: boolean) {
  catalog.refresh()
  if (deleted) {
    history.length = 0
    void back()
  } else if (equipmentView.value.name === 'setup') details.retry(equipmentView.value.id)
  else if (equipmentView.value.name === 'detail') details.refreshMember(equipmentView.value.id)
}

function create(deviceKind: DeviceKind, button: HTMLElement) {
  if (!devicesAvailable.value) return
  remember(button)
  equipmentView.value = { name: 'form', deviceKind, target: owner.storageTarget() }
  emit('scrollToTop')
}

function edit(device: DeviceDetail) {
  if (!devicesAvailable.value) return
  equipmentEditorMountRevision.value++
  equipmentView.value = { name: 'form', deviceKind: device.equipment_type, original: device, target: owner.storageTarget() }
  emit('scrollToTop')
}

function saved(device: DeviceDetail, changeCount: number) {
  details.refreshMember(device.id)
  shouldRefreshOnExit = false
  catalog.refresh()
  equipmentView.value = { name: 'detail', id: device.id,
    initial: changeCount === sync.changeCount('equipment') ? device : undefined }
  emit('scrollToTop')
}

async function back() {
  const current = equipmentView.value
  if (shouldRefreshOnExit) {
    shouldRefreshOnExit = false
    catalog.refresh()
    if (current.name === 'setupForm' && current.original && current.target.instanceId === instance)
      details.retry(current.original.id)
  }
  if (current.name === 'form' || current.name === 'setupForm') {
    if (current.original && current.target.instanceId === instance) {
      if (current.name === 'form' && devicesAvailable.value) {
        equipmentView.value = { name: 'detail', id: current.original.id }
        return
      }
      if (current.name === 'setupForm' && setupsAvailable.value) {
        equipmentView.value = { name: 'setup', id: current.original.id }
        return
      }
    }
  } else {
    const previous = history.pop()
    if (previous && (previous.name === 'setup' ? setupsAvailable.value : devicesAvailable.value)) {
      equipmentView.value = previous.name === 'setup'
        ? { name: 'setup', id: previous.id, focusId: current.name === 'detail' ? current.id : undefined }
        : { name: 'detail', id: previous.id }
      await nextTick()
      equipmentTree.value?.restoreScroll(previous.offset)
      return
    }
  }
  history.length = 0
  equipmentView.value = { name: 'list' }
  await nextTick()
  if (equipmentView.value.name !== 'list') return
  equipmentTree.value?.restoreScroll(listOffset)
  equipmentTree.value?.restoreFocus(originKey)
}

async function canLeave() {
  const activeEditor = editor.value ?? setupEditor.value
  if (!activeEditor) return true
  if (!await activeEditor.canLeave()) return false
  await back()
  return true
}
defineExpose({ canLeave })
</script>

<template>
  <div v-for="[key, pendingReceipt] in unresolved" :key="key" class="receipt" role="alert">
    {{ pendingReceipt.name }} · {{ t(pendingReceipt.message!) }} <RequestReference :error="pendingReceipt.error" />
    <Button size="sm" variant="secondary" :disabled="pendingReceipt.checking || !(pendingReceipt.setup ? setupsAvailable : devicesAvailable)"
      @click="receipts.verify(key)">{{ t('verifySave') }}</Button>
    <Button v-if="!pendingReceipt.checking && ['absentUnconfirmed', 'draftMatch', 'differentRecord'].includes(pendingReceipt.message!)"
      size="sm" variant="muted-textonly" @click="receipts.finish(key)">{{ t('dismissReceipt') }}</Button>
  </div>
  <EquipmentTree
    v-show="equipmentView.name === 'list'"
    ref="equipmentTree" :list="catalog" :details :setups-available :devices-available
    @open="open" @setup="showSetup" @create="create" @create-equipment-setup="editSetup(undefined, false, $event)"
  >
    <RuntimeFeedback :runtime :offline capability="equipment" :actions="{ checkStatus: sync.checkIdentity }" />
  </EquipmentTree>
  <template v-if="equipmentView.name === 'form'">
    <RuntimeFeedback v-if="!devicesAvailable" :runtime :offline capability="equipment" :actions="{ checkStatus: sync.checkIdentity }" />
    <DeviceForm
      :key="equipmentEditorMountRevision" ref="editor" :owner :sync :target="equipmentView.target" :initial-kind="equipmentView.deviceKind"
      :original="equipmentView.original" @cancel="back" @invalidate="shouldRefreshOnExit = true" @saved="saved" @reloaded="edit"
    />
  </template>
  <template v-else-if="equipmentView.name === 'setupForm'">
    <RuntimeFeedback v-if="!setupsAvailable || !devicesAvailable" :runtime :offline
      :capability="!setupsAvailable ? 'equipment_setups' : 'equipment'" :actions="{ checkStatus: sync.checkIdentity }" />
    <EquipmentSetupForm :key="equipmentEditorMountRevision" ref="setupEditor" :owner :sync :target="equipmentView.target"
      :original="equipmentView.original" :copy="equipmentView.isCopy" :latest :read-error="equipmentView.original && details.error(equipmentView.original.id)" :devices-available
      :ready="!!equipmentView.original && details.ready(equipmentView.original.id)"
      @saved="savedSetup" @refresh="refreshSetup" @reload="editSetup($event)" @cancel="back"
      @invalidate="shouldRefreshOnExit = true" />
  </template>
  <DeviceDetails v-else-if="equipmentView.name === 'detail'" :key="equipmentView.id" :owner :sync :id="equipmentView.id" :initial="equipmentView.initial"
    :setups-available @back="back" @edit="edit" @changed="changed" @setup="showSetup" />
  <template v-else-if="equipmentView.name === 'setup'">
    <InlineFeedback v-if="setupError && setup && setup !== 'failed'" severity="error" :message="t('refreshStale')">
      <RequestReference :error="setupError" />
      <Button size="md" variant="secondary" @click="details.retry(equipmentView.id)">{{ t('retry') }}</Button>
    </InlineFeedback>
    <EquipmentSetupDetails v-if="setup && setup !== 'failed'" :setup :focus-id="equipmentView.focusId"
      :owner :ready="details.ready(equipmentView.id)" :devices-available @open="open" @back="back"
      @edit="editSetup($event)" @copy="editSetup($event, true)" @changed="changed" />
    <div v-else class="ap-line">
      <Button variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="back" />
      <RuntimeFeedback v-if="!setupsAvailable" :runtime :offline capability="equipment_setups" :actions="{ checkStatus: sync.checkIdentity }" />
      <InlineFeedback v-else-if="setup === 'failed'" severity="error"
        :message="t(setupError instanceof ApiError && setupError.status === 404 ? 'recordGone' : 'failedDetail')">
        <RequestReference :error="setupError" />
        <Button size="md" @click="details.retry(equipmentView.id)">{{ t('retry') }}</Button>
      </InlineFeedback>
      <span v-else role="status">{{ t('loading') }}</span>
    </div>
  </template>
</template>

<style scoped>
.receipt { padding: .5rem 1rem; color: var(--muted-foreground); overflow-wrap: anywhere; }
</style>
