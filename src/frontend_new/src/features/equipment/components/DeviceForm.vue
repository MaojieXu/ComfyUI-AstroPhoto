<script setup lang="ts">
import { computed, inject, nextTick, onMounted, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { confirmKey } from '@/host/types'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Input, SingleSelect, Textarea } from '@/shared/ui'
import { kinds, limits, patterns, type DeviceKind } from '../model/equipmentFields'
import type { DeviceDetail, Owner, StorageTarget, Sync } from '../model/types'
import { useEquipmentEditor } from '../composables/useEquipmentEditor'

const props = defineProps<{ owner: Owner; sync: Sync; target: StorageTarget; initialKind: DeviceKind; original?: DeviceDetail; fixedKind?: boolean }>()
const emit = defineEmits<{ saved: [device: DeviceDetail, changeCount: number]; cancel: []; invalidate: []; reloaded: [device: DeviceDetail] }>()
const { t } = useI18n()
const confirm = inject(confirmKey)!
const form = useTemplateRef('form')
const { readFailure, retry, correctionBlocked, draft, dirty, pending, conflict, unconfirmed, notice, failure, errors, update, switchKind, save, verify,
  reload, active, sameLibrary, canSave, canChange, latest, current, authorized, resume }
  = useEquipmentEditor(props.owner, props.sync, props.target, props.initialKind, props.original)
const options = computed(() => kinds.map(value => ({ name: t(value), value })))
const arrays = computed(() => [{ name: t('unspecified'), value: 'unspecified' },
  ...patterns.map(value => ({ name: value === 'other' ? t('otherPattern') : value, value }))])
const asking = ref(false)
const busy = computed(() => !!pending.value || asking.value)
const locked = computed(() => busy.value || !!unconfirmed.value)
const title = computed(() => t(props.original ? 'editDevice' : 'newDevice'))
const message = computed(() => {
  if (active.value && !sameLibrary.value) return 'targetChanged'
  if (unconfirmed.value) return notice.value ?? 'draftUnknown'
  if (readFailure.value) return readFailure.value instanceof ApiError && readFailure.value.status === 404
    ? 'draftDeleted' : 'reloadFailed'
  if (notice.value) return notice.value
  if (active.value && active.value !== authorized.value) return 'resumeDraft'
  if (conflict.value && (current() || failure.value)) return 'versionConflict'
  if (failure.value && !Object.keys(errors.value).length) return 'saveFailed'
  return undefined
})

async function ask(key: string) {
  const bound = active.value
  const revision = current()
  const hints = props.sync.changeCount('equipment')
  asking.value = true
  try {
    return !!await confirm(title.value, t(key)) && bound === active.value && revision === current()
      && props.sync.changeCount('equipment') === hints && !!form.value
  } finally {
    asking.value = false
  }
}
async function canLeave() {
  return !busy.value && ((!dirty.value && !unconfirmed.value) || await ask('discardChanges'))
}
defineExpose({ canLeave })

async function changeType(value: string | number | undefined) {
  const next = kinds.find(item => item === value)
  if (props.fixedKind || !next || locked.value || next === draft.value.equipment_type || !canChange.value) return
  if (draft.value.equipment_type === 'camera' && (props.original || draft.value.cfa_pattern)
    && !await ask('discardSpecs')) return
  switchKind(next)
}

async function submit() {
  if (locked.value) return
  const changeCount = props.sync.changeCount('equipment')
  const device = await save()
  if (unconfirmed.value || conflict.value) emit('invalidate')
  if (device) return emit('saved', device, changeCount)
  await nextTick()
  form.value?.querySelector<HTMLElement>('[aria-invalid="true"], [role="alert"][tabindex]')?.focus()
}

async function refresh() {
  if (busy.value || !await ask('confirmReload')) return
  const fresh = await reload()
  if (fresh) emit('reloaded', fresh)
}

async function cancel() {
  if (await canLeave()) emit('cancel')
}

onMounted(() => form.value?.querySelector<HTMLInputElement>('#ap-product_name')?.focus({ preventScroll: true }))
</script>

<template>
  <form ref="form" novalidate :aria-busy="!!pending" @submit.prevent="submit" @keydown.stop>
    <header class="ap-sticky-heading">
      <Button type="button" variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :disabled="busy" :aria-label="t('back')" @click="cancel" />
      <h3 class="ap-heading">{{ title }}</h3>
    </header>
    <SettingGroup :title="t('basicInfo')">
      <FormItem id="ap-device-type" v-slot="{ control }" :label="t('type')" :error="errors.equipment_type && t(errors.equipment_type)">
        <SingleSelect v-bind="control" size="lg" :disabled="locked || fixedKind || !canChange" :accessible-label="t('type')" :model-value="draft.equipment_type" :options @update:model-value="changeType" />
      </FormItem>
      <small v-if="latest && current() && !canChange">
        {{ t(latest.has_capture_references ? 'captureLock' : latest.usage_summary.length ? 'setupLock' : 'typeLocked') }}
        {{ latest.usage_summary.map(item => item.name).join(', ') }}
        <Button v-if="correctionBlocked" size="sm" type="button" variant="secondary"
          @click="switchKind(latest.equipment_type)">{{ t('undoType') }}</Button>
      </small>
      <FormItem
        v-for="key in (['product_name', 'name'] as const)"
        :id="'ap-' + key"
        :key="key"
        v-slot="{ control }"
        :label="t(key === 'name' ? 'name' : 'model')"
        required
        :error="errors[key] && t(errors[key], { limit: limits[key] })"
      >
        <Input
          v-bind="control"
          :model-value="draft[key]"
          :disabled="locked"
          autocomplete="off"
          @update:model-value="update(key, String($event ?? ''))"
        />
      </FormItem>
      <FormItem v-if="draft.equipment_type === 'camera'" id="ap-cfa" v-slot="{ control }" :label="t('cfa')" :error="errors.cfa_pattern && t(errors.cfa_pattern)">
        <SingleSelect v-bind="control" size="lg" :disabled="locked" :accessible-label="t('cfa')" :options="arrays"
          :model-value="draft.cfa_pattern ?? 'unspecified'" @update:model-value="update('cfa_pattern', patterns.find(p => p === $event) ?? null)" />
      </FormItem>
      <FormItem id="ap-notes" v-slot="{ control }" :label="t('notes')" :error="errors.notes && t(errors.notes, { limit: limits.notes })">
        <Textarea
          v-bind="control"
          :model-value="draft.notes ?? ''"
          :disabled="locked"
          @update:model-value="update('notes', String($event ?? '') || null)"
        />
      </FormItem>
    </SettingGroup>
    <div v-if="message" role="alert" tabindex="-1">
      <p>{{ t(message) }}</p>
      <RequestReference :error="readFailure ?? failure" />
      <Button v-if="unconfirmed && sameLibrary" size="md" type="button" variant="secondary" :disabled="busy" @click="verify">{{ t('verifySave') }}</Button>
      <Button v-else-if="readFailure && sameLibrary" type="button" size="md" variant="secondary" @click="retry?.()">{{ t('retry') }}</Button>
      <Button v-else-if="conflict && sameLibrary" size="md" type="button" variant="secondary" :disabled="busy" @click="refresh">{{ t('reload') }}</Button>
      <Button v-else-if="sameLibrary && active !== authorized" size="md" type="button" variant="secondary" :disabled="busy" @click="resume">{{ t('continueDraft') }}</Button>
    </div>
    <RequestReference v-else-if="failure" :error="failure" />
    <footer>
      <Button size="md" type="button" variant="secondary" :disabled="busy" @click="cancel">{{ t('cancelEdit') }}</Button>
      <Button size="md" type="submit" variant="primary" :disabled="locked || !dirty || !canSave">
        {{ t(pending === 'save' ? 'saving' : 'save') }}
      </Button>
    </footer>
  </form>
</template>

<style scoped>
header, footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}
header { margin-bottom: 0.75rem; }
form :deep(.ap-setting-group + .ap-setting-group) {
  margin-top: 1.5rem;
  padding-top: 1.5rem;
}
footer {
  position: sticky;
  bottom: 0;
  z-index: 1;
  justify-content: flex-end;
  margin-top: 1.5rem;
  border-top: 1px solid var(--border);
  padding-block: 0.75rem;
  background: var(--background);
}
form :deep(input), form :deep(textarea) {
  scroll-margin-block: 2rem 6rem;
}
[role="alert"] {
  color: var(--destructive);
  margin-top: 1rem;
}
small { display: block; margin-bottom: 0.5rem; }
</style>
