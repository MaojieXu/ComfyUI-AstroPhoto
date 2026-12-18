<script setup lang="ts">
import { computed, nextTick, shallowRef, useTemplateRef } from 'vue'
import type { ApiClient } from '@/api/client'
import type { QueryState } from '@/runtime/composables/useRuntimeStatus'
import RuntimeFeedback from '@/runtime/components/RuntimeFeedback.vue'
import { runtimeFeedback } from '@/runtime/feedback'
import EquipmentTree from './components/EquipmentTree.vue'
import TrainDetails from './components/TrainDetails.vue'
import DeviceDetails from './components/DeviceDetails.vue'
import DeviceForm from './components/DeviceForm.vue'
import type { DeviceDetail, Train } from './model/types'
import type { DeviceKind } from './model/deviceSpecifications'

const props = defineProps<{ client: ApiClient; runtime: QueryState; offline?: boolean }>()
const emit = defineEmits<{ top: []; refresh: [] }>()
type View = { name: 'list' } | { name: 'detail', id: string, initial?: DeviceDetail }
  | { name: 'train', train: Train, focusId?: string }
  | { name: 'create', kind: DeviceKind } | { name: 'edit', device: DeviceDetail }
const view = shallowRef<View>({ name: 'list' })
const list = useTemplateRef('list')
const unavailable = computed(() => runtimeFeedback(props.runtime, 'storage', 'equipment', props.offline))
const trainsAvailable = computed(() =>
  !runtimeFeedback(props.runtime, 'storage', 'equipment_setups', props.offline))
const editor = useTemplateRef('editor')
async function canLeave() {
  if (!editor.value) return true
  if (!await editor.value.canLeave()) return false
  await back()
  return true
}
defineExpose({ canLeave })
let needsRefresh = false
let origin: HTMLElement | undefined
let originKey: string | undefined
let listOffset = 0
let parentTrain: Train | undefined

function rememberOrigin(button: HTMLElement, key?: string) {
  originKey = key
  origin = button
  listOffset = button.closest<HTMLElement>('[data-tree-scroll]')?.scrollTop ?? 0
}

function open(id: string, button: HTMLElement, key: string) {
  rememberOrigin(button, key)
  view.value = { name: 'detail', id }
  emit('top')
}

function showTrain(train: Train, button: HTMLElement, key: string) {
  rememberOrigin(button, key)
  view.value = { name: 'train', train }
  emit('top')
}

function openMember(id: string) {
  if (view.value.name !== 'train' || unavailable.value) return
  parentTrain = view.value.train
  view.value = { name: 'detail', id }
  emit('top')
}

function create(kind: DeviceKind, button: HTMLElement) {
  rememberOrigin(button)
  view.value = { name: 'create', kind }
  emit('top')
}

function edit(device: DeviceDetail) {
  view.value = { name: 'edit', device }
  emit('top')
}

function saved(device: DeviceDetail) {
  needsRefresh = true
  view.value = { name: 'detail', id: device.id, initial: device }
  emit('top')
}

async function back() {
  if (view.value.name === 'edit') {
    const { device } = view.value
    view.value = { name: 'detail', id: device.id, initial: needsRefresh ? undefined : device }
    emit('top')
    return
  }
  if (view.value.name === 'detail' && parentTrain && !needsRefresh) {
    view.value = { name: 'train', train: parentTrain, focusId: view.value.id }
    parentTrain = undefined
    return
  }
  parentTrain = undefined
  view.value = { name: 'list' }
  if (needsRefresh) {
    needsRefresh = false
    await list.value?.refresh()
  }
  await nextTick()
  if (view.value.name !== 'list') return
  list.value?.restoreScroll(listOffset)
  if (origin?.isConnected) origin.focus()
  else list.value?.restoreFocus(originKey)
  originKey = undefined
  origin = undefined
}
</script>

<template>
  <EquipmentTree
    v-show="view.name === 'list' || (view.name === 'train' ? !trainsAvailable : !!unavailable)"
    :key="String(!!unavailable) + ':' + trainsAvailable"
    ref="list" :client :trains-available :devices-available="!unavailable"
    @open="open" @train="showTrain" @create="create"
  >
    <RuntimeFeedback
      v-if="unavailable" :runtime :offline capability="equipment"
      :actions="{ checkStatus: () => emit('refresh') }"
    />
  </EquipmentTree>
  <TrainDetails
    v-if="view.name === 'train' && trainsAvailable" :train="view.train"
    :focus-id="view.focusId" :devices-available="!unavailable" @open="openMember" @back="back"
  />
  <template v-else-if="!unavailable">
    <DeviceDetails v-if="view.name === 'detail'" :client :id="view.id" :initial="view.initial" @back="back" @edit="edit" />
    <DeviceForm
      v-else-if="view.name === 'create' || view.name === 'edit'"
      ref="editor"
      :client
      :initial-kind="view.name === 'create' ? view.kind : view.device.equipment_type"
      :original="view.name === 'edit' ? view.device : undefined"
      @cancel="back"
      @invalidate="needsRefresh = true"
      @saved="saved"
      @reloaded="needsRefresh = true; edit($event)"
    />
  </template>
</template>
