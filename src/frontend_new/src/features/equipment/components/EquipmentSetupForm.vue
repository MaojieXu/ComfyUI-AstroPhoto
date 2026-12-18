<script setup lang="ts">
import { computed, inject, nextTick, onMounted, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { confirmKey } from '@/host/types'
import { Button, Input, Textarea } from '@/shared/ui'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import RequestReference from '@/runtime/components/RequestReference.vue'
import DeviceForm from './DeviceForm.vue'
import EquipmentMemberPicker from './EquipmentMemberPicker.vue'
import { kinds, limits, type DeviceKind } from '../model/equipmentFields'
import { single } from '../model/equipmentSetupChanges'
import type { Device, DeviceDetail, SetupDetail } from '../model/types'
import { useEquipmentSetupEditor, type SetupEditorProps } from '../composables/useEquipmentSetupEditor'

const props = defineProps<SetupEditorProps>()
const emit = defineEmits<{
  saved: [detail: SetupDetail, changeCount: number]; cancel: []; refresh: []; invalidate: []; reload: [detail: SetupDetail]
}>()
const { t } = useI18n()
const confirm = inject(confirmKey)!
const { issues, retryMembers, draft, dirty, busy, copying, locked, blocked, memberErrors, fields, failure, message,
  connected, sameLibrary, currentTarget, authorized, requiresCopy, conflict, unknown,
  copy, choose, remove, move, save, verify, resume } = useEquipmentSetupEditor(props, () => emit('refresh'))
const pickerKind = ref<DeviceKind>()
const quick = ref(false)
const child = useTemplateRef('child')
const picker = useTemplateRef('picker')
const form = useTemplateRef('form')
const title = computed(() => t(copying.value ? 'saveAs' : props.original ? 'editSetup' : 'newSetup'))
const members = computed(() => kinds.map(kind => ({
  kind, rows: draft.value.members.filter(item => item.equipment_type === kind),
})))
let offset = 0
function panel() {
  return form.value?.closest<HTMLElement>('[data-tree-scroll]')
}
function focusName() {
  form.value?.querySelector<HTMLInputElement>('#setup-name')?.focus()
}
onMounted(focusName)
function toggle(kind: DeviceKind) {
  pickerKind.value = pickerKind.value === kind ? undefined : kind
}
async function closePicker() {
  const kind = pickerKind.value
  pickerKind.value = undefined
  await nextTick()
  form.value?.querySelector<HTMLElement>('#pick-' + kind)?.focus({ preventScroll: true })
}
function select(item: Device) {
  if (item.equipment_type !== pickerKind.value) return
  choose(item)
  void closePicker()
}
async function removeMember(item: Device) {
  remove(item)
  await nextTick()
  form.value?.querySelector<HTMLElement>('#pick-' + item.equipment_type)?.focus({ preventScroll: true })
}
function startQuick() {
  offset = panel()?.scrollTop ?? 0
  quick.value = true
  panel()?.scrollTo(0, 0)
}
async function endQuick(item?: DeviceDetail) {
  quick.value = false
  await nextTick()
  if (item) {
    emit('invalidate')
    select(item)
  } else picker.value?.[0]?.focus()
  const container = panel()
  if (container) container.scrollTop = offset
}
async function canLeave() {
  if (busy.value || (child.value && !await child.value.canLeave())) return false
  if (!dirty.value && !unknown.value) return true
  const before = currentTarget.value
  const revision = props.latest
  const hints = props.sync.changeCount('equipment')
  return !!await confirm(title.value, t('discardSetup')) && currentTarget.value === before && props.latest === revision
    && props.sync.changeCount('equipment') === hints && !!form.value
}
defineExpose({ canLeave })
async function cancel() {
  if (await canLeave()) emit('cancel')
}
async function submit() {
  const changes = props.sync.changeCount('equipment')
  const result = await save()
  if (result) emit('saved', result, changes)
  else if (unknown.value || conflict.value) emit('invalidate')
  else {
    await nextTick()
    form.value?.querySelector<HTMLElement>('[aria-invalid=true]')?.focus()
  }
}
async function reload() {
  const fresh = props.latest
  const bound = currentTarget.value
  if (fresh && await confirm(title.value, t('confirmSetupReload')) && props.latest === fresh
    && bound === currentTarget.value && sameLibrary.value && props.ready) emit('reload', fresh)
}
function duplicate() {
  copy()
  focusName()
}
</script>

<template>
  <DeviceForm v-if="quick && pickerKind" ref="child" :owner :sync :target="authorized" :initial-kind="pickerKind"
    fixed-kind @saved="endQuick" @cancel="endQuick()" @invalidate="emit('invalidate')" />
  <form v-show="!quick" ref="form" novalidate @submit.prevent="submit" @keydown.stop>
    <header class="ap-sticky-heading">
      <Button type="button" variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :disabled="busy" :aria-label="t('back')" @click="cancel" />
      <h3 class="ap-heading">{{ title }}</h3>
    </header>
    <SettingGroup :title="t('basicInfo')">
      <FormItem id="setup-name" v-slot="{ control }" :label="t('setupName')" required :error="fields.name && t(fields.name, { limit: limits.name })">
        <Input v-bind="control" v-model="draft.name" :disabled="locked" autocomplete="off" @update:model-value="delete fields.name" />
      </FormItem>
    </SettingGroup>
    <SettingGroup :title="t('setupMembers')">
      <div v-for="{ kind, rows } in members" :key="kind" class="role">
        <FormItem :id="'pick-' + kind" v-slot="{ control }" :label="t(kind)" :required="kind === 'camera'"
          :error="fields[kind] && t(fields[kind]!)">
          <Button v-bind="control" type="button" variant="secondary" size="lg" :disabled="locked || !devicesAvailable"
            :aria-expanded="pickerKind === kind" :aria-label="t('chooseMember', { kind: t(kind) })"
            :title="single(kind) && rows.length ? rows[0].name : undefined" @click="toggle(kind)">
            <span class="truncate-name">{{ single(kind) ? rows[0]?.name ?? t('choose') : t('addKind', { kind: t(kind) }) }}</span>
            <i aria-hidden="true" :class="single(kind) ? 'icon-[lucide--chevron-down]' : 'icon-[lucide--plus]'" />
          </Button>
        </FormItem>
        <EquipmentMemberPicker v-if="pickerKind === kind && !locked && devicesAvailable" ref="picker"
          :owner :sync :visible="!quick" :kind :target="authorized" :selected="rows" @select="select" @create="startQuick" @close="closePicker" />
        <div v-for="(item, i) in rows" :key="item.id" class="member">
          <span>
            <template v-if="!single(kind)">{{ item.name }} · </template>{{ item.product_name }}
            <small v-if="issues.has(item.id)" role="alert"> · {{ t(issues.get(item.id)!) }}</small>
            <small v-else-if="item.status === 'inactive'"> · {{ t('inactive') }}</small>
          </span>
          <template v-if="kind === 'optical_accessory'">
            <Button v-for="delta in [-1, 1]" :key="delta" type="button" size="icon-sm" variant="muted-textonly"
              :aria-label="t(delta < 0 ? 'moveUp' : 'moveDown', { name: item.name })"
              :icon="delta < 0 ? 'icon-[lucide--arrow-up]' : 'icon-[lucide--arrow-down]'"
              :disabled="locked || !devicesAvailable || !rows[i + delta]" @click="move(item, delta)" />
          </template>
          <Button type="button" size="icon-sm" variant="muted-textonly" icon="icon-[lucide--x]"
            :aria-label="t('removeMember', { name: item.name })" :disabled="locked || !devicesAvailable" @click="removeMember(item)" />
        </div>
        <Button v-if="rows.some(row => issues.get(row.id) === 'memberUnchecked')" type="button" size="sm" variant="secondary" @click="retryMembers">{{ t('retry') }}</Button>
        <small v-if="memberErrors[kind] === 'inactiveMember'" role="alert">{{ t('inactiveMember') }}</small>
      </div>
    </SettingGroup>
    <SettingGroup :title="t('setupNotes')">
      <Textarea id="setup-notes" v-model="draft.notes" :aria-label="t('setupNotes')" :disabled="locked"
        :aria-invalid="!!fields.notes" :aria-describedby="fields.notes ? 'setup-notes-error' : undefined"
        @update:model-value="delete fields.notes" />
      <small v-if="fields.notes" id="setup-notes-error" role="alert">{{ t(fields.notes, { limit: limits.notes }) }}</small>
    </SettingGroup>
    <div v-if="currentTarget && !sameLibrary" role="alert">{{ t('targetChanged') }}</div>
    <div v-else-if="unknown" role="alert">
      {{ t(message) }} <RequestReference :error="failure" />
      <Button type="button" size="md" :disabled="busy || !sameLibrary" @click="verify">{{ t('verifySave') }}</Button>
    </div>
    <div v-else-if="requiresCopy || (conflict && ready)" role="alert">
      <RequestReference :error="failure" />
      {{ t(requiresCopy ? 'coreLocked' : 'draftConflict') }}
      <Button v-if="devicesAvailable" type="button" size="md" :disabled="busy || !sameLibrary" @click="duplicate">{{ t('saveAs') }}</Button>
      <Button v-if="ready" type="button" size="md" variant="secondary" :disabled="busy" @click="reload">{{ t('reload') }}</Button>
    </div>
    <div v-else-if="original && !ready && !copying && sameLibrary && readError" role="alert">
      {{ t(readError instanceof ApiError && readError.status === 404 ? 'draftDeleted' : 'staleData') }}
      <RequestReference :error="readError" /> <Button type="button" size="md" @click="emit('refresh')">{{ t('retry') }}</Button>
    </div>
    <div v-else-if="!connected && sameLibrary" role="status">
      {{ t('resumeDraft') }} <Button type="button" size="md" @click="resume">{{ t('continueDraft') }}</Button>
    </div>
    <div v-else-if="message" role="alert">{{ t(message) }} <RequestReference :error="failure" /></div>
    <RequestReference v-else-if="failure" :error="failure" />
    <footer>
      <Button size="md" type="button" variant="secondary" :disabled="busy" @click="cancel">{{ t('cancelEdit') }}</Button>
      <Button size="md" type="submit" variant="primary" :disabled="blocked">{{ t(busy ? 'saving' : 'save') }}</Button>
    </footer>
  </form>
</template>

<style scoped>
header, footer, .member { display: flex; gap: .5rem; align-items: center; }
header { margin-bottom: .75rem; }
form :deep(.ap-setting-group + .ap-setting-group) { margin-top: 1.5rem; padding-top: 1.5rem; }
.role { min-width: 0; }
.role :deep(button[aria-expanded]) { display: flex; width: 100%; min-width: 0; height: 2.5rem; justify-content: space-between; }
.truncate-name { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.member {
  margin: .375rem -.5rem;
  padding-inline: .5rem;
  border-radius: .5rem;
  color: var(--muted-foreground);
  font-size: .8125rem;
}
.member:hover, .member:has(:focus-visible) { background: var(--accent); color: var(--foreground); }
.member span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
[role="alert"] { color: var(--destructive); }
footer {
  position: sticky; bottom: 0; z-index: 1; justify-content: flex-end; margin-top: 1.5rem;
  border-top: 1px solid var(--border); padding-block: .75rem; background: var(--background);
}
</style>
