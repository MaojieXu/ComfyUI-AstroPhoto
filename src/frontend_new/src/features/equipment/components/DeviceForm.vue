<script setup lang="ts">
import { computed, inject, nextTick, onMounted, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import { ApiError } from '@/api/errors'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { confirmKey } from '@/host/types'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Input, SingleSelect, Textarea } from '@/shared/ui'
import { specifications, type DeviceKind } from '../model/deviceSpecifications'
import type { DeviceDetail } from '../model/types'
import { useEquipmentEditor } from '../composables/useEquipmentEditor'
import DeviceSpecifications from './DeviceSpecifications.vue'

const props = defineProps<{ client: ApiClient, initialKind: DeviceKind, original?: DeviceDetail }>()
const emit = defineEmits<{ saved: [device: DeviceDetail], cancel: [], invalidate: [], reloaded: [device: DeviceDetail] }>()
const { t } = useI18n()
const confirm = inject(confirmKey)!
const form = useTemplateRef('form')
const { kind, draft, dirty, pending, conflict, unconfirmed, notice, failure, errors, update, switchKind, save, verify, reload }
  = useEquipmentEditor(props.client, props.initialKind, props.original)
const options = computed(() => Object.keys(specifications).map(value => ({ name: t(value), value })))
const asking = ref(false)
// NumberField commits on blur or Enter. Keep Save reachable during the first edit.
const typingNumber = ref(false)
const busy = computed(() => !!pending.value || asking.value)
const locked = computed(() => busy.value || !!unconfirmed.value)
const title = computed(() => t(props.original ? 'editDevice' : 'newDevice'))
const failureText = computed(() => {
  if (notice.value) return t(notice.value)
  if (unconfirmed.value) return t('unknownResult')
  if (conflict.value) return t(failure.value instanceof ApiError && failure.value.code === 'REVISION_CONFLICT'
    ? 'versionConflict' : 'reloadFailed')
  return t('saveFailed')
})

async function ask(message: string) {
  asking.value = true
  try {
    return await confirm(title.value, t(message))
  } finally {
    asking.value = false
  }
}

async function canLeave() {
  return !busy.value && (!dirty.value || !!await ask('discardChanges'))
}
defineExpose({ canLeave })

async function changeType(value: string | number | undefined) {
  if (typeof value !== 'string' || busy.value || value === kind.value || props.original) return
  if (specifications[kind.value].some(key => draft.value[key] != null) && !await ask('discardSpecs')) return
  switchKind(value as DeviceKind)
}

async function submit() {
  if (locked.value) return
  const device = await save()
  if (unconfirmed.value || conflict.value) emit('invalidate')
  if (device) return emit('saved', device)
  await nextTick()
  form.value?.querySelector<HTMLElement>('[aria-invalid="true"], [role="alert"][tabindex]')?.focus()
}

async function checkSave() {
  if (busy.value) return
  const current = await verify()
  if (current) emit('saved', current)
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
      <div v-if="original" class="ap-line"><span>{{ t('type') }}</span><output>{{ t(kind) }}</output></div>
      <FormItem v-else id="ap-device-type" v-slot="{ control }" :label="t('type')">
        <SingleSelect v-bind="control" size="lg" :disabled="locked" :accessible-label="t('type')" :model-value="kind" :options @update:model-value="changeType" />
      </FormItem>
      <FormItem
        v-for="key in (['product_name', 'name'] as const)"
        :id="'ap-' + key"
        :key="key"
        v-slot="{ control }"
        :label="t(key === 'name' ? 'name' : 'model')"
        required
        :error="errors[key] && t(errors[key])"
      >
        <Input
          v-bind="control"
          :model-value="draft[key]"
          :disabled="locked"
          :maxlength="120"
          autocomplete="off"
          @update:model-value="update(key, String($event ?? ''))"
        />
      </FormItem>
      <FormItem id="ap-notes" v-slot="{ control }" :label="t('notes')" :error="errors.notes && t(errors.notes)">
        <Textarea
          v-bind="control"
          :model-value="draft.notes ?? ''"
          :disabled="locked"
          :maxlength="4000"
          @update:model-value="update('notes', String($event ?? '') || null)"
        />
      </FormItem>
    </SettingGroup>
    <DeviceSpecifications
      v-if="kind !== 'other'"
      :kind :draft :errors :disabled="locked"
      @change="update"
      @typing="typingNumber = $event"
    />
    <div v-if="failure || notice" role="alert" tabindex="-1">
      <p>{{ failureText }}</p>
      <RequestReference :error="failure" />
      <Button v-if="unconfirmed" size="md" type="button" variant="secondary" :disabled="busy" @click="checkSave">{{ t('verifySave') }}</Button>
      <Button v-if="conflict" size="md" type="button" variant="secondary" :disabled="busy" @click="refresh">{{ t('reload') }}</Button>
    </div>
    <footer>
      <Button size="md" type="button" variant="secondary" :disabled="busy" @click="cancel">{{ t('cancelEdit') }}</Button>
      <Button size="md" type="submit" variant="primary" :disabled="locked || (!dirty && !typingNumber) || conflict">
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
