<script setup lang="ts">
import { computed, inject, nextTick, onMounted, onUnmounted, ref, shallowRef, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, knownRejection } from '@/api/errors'
import { confirmKey } from '@/host/types'
import { useHostNotifications } from '@/host/notifications'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { formatSize } from '@/shared/formatSize'
import { Button, Input, SingleSelect, Switch } from '@/shared/ui'
import FormItem from '@/shared/components/FormItem.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import FormActions from '@/shared/components/FormActions.vue'
import { keys, optionName, parseDetails, parseSettings, path, performanceKeys, previewKeys, type Values } from './environment'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus> }>()
defineEmits<{ cancel: []; back: [] }>()
const { t } = useI18n()
const confirm = inject(confirmKey)
const notify = useHostNotifications()
const controller = new AbortController()
const { signal } = controller
const info = shallowRef<ReturnType<typeof parseDetails>>()
const draft = ref<Values>()
const busy = ref(false)
const failure = shallowRef<unknown>()
const alert = useTemplateRef('alert')
const changed = computed(() => keys.filter(k => draft.value?.[k] !== info.value?.values[k]))
const groups = [{ title: 'envPerformance', fields: performanceKeys }, { title: 'envPreview', fields: previewKeys }]
const size = (n: unknown) => typeof n === 'number' ? formatSize(n) : '—'
const storageItems = computed(() => {
  const current = info.value
  if (!current) return []
  const { storage, diagnostics } = current
  const items = [
    { label: t('envDisk'), value: size(storage.free) + ' / ' + size(storage.total) },
    { label: t('envAssets'), value: size(storage.registered) },
  ]
  if (diagnostics) items.push(
    { label: t('envMediaPath'), value: diagnostics.media_path ?? '—' },
    { label: t('envDatabase'), value: diagnostics.available
      ? diagnostics.database + ' ' + diagnostics.version + ' · ' + t('envOnline') : t('envUnavailable') },
    { label: t('envDatabaseSize'), value: size(diagnostics.database_bytes) },
    { label: t('envZarrUsage'), value: t('envDisconnected') },
  )
  return items
})
const invalidPort = computed(() => {
  if (!draft.value || !info.value || info.value.sources.mcp_port === 'external') return false
  const { min, max } = info.value.portLimits
  const port = draft.value.mcp_port
  return !Number.isInteger(port) || port < min || port > max
})

async function canLeave() {
  return !busy.value && (!changed.value.length || !!await confirm?.(t('environment'), t('envDiscard')))
}
defineExpose({ canLeave })
let target: ReturnType<typeof props.owner.runtimeTarget>

function applySettings(result: ReturnType<typeof parseDetails>) {
  info.value = result
  draft.value = { ...result.values }
  const { hover_enabled, node_auto_preview, hover_delay_ms, max_edge } = result.values
  props.owner.applyPreview({
    revision: result.revision, hover_enabled, node_auto_preview, hover_delay_ms, max_edge,
  })
}

async function load() {
  if (!await canLeave()) return
  busy.value = true
  failure.value = undefined
  try {
    const current = props.owner.runtimeTarget()
    const result = await props.owner.client.json(path, { target: current, signal, cache: 'no-store', parse: parseDetails })
    target = current
    applySettings(result)
  } catch (error) {
    failure.value = error
  } finally {
    busy.value = false
  }
}

function reset() {
  const data = info.value
  if (!data) return
  draft.value = {
    ...data.defaults,
    data_home: data.sources.data_home === 'external' ? data.values.data_home : data.defaults.data_home,
    mcp_port: data.sources.mcp_port === 'external' ? data.values.mcp_port : data.defaults.mcp_port,
  }
}

async function save() {
  const data = info.value
  const values = draft.value
  if (!data || !values || busy.value || !changed.value.length || invalidPort.value || !values.data_home.trim()) return
  busy.value = true
  failure.value = undefined
  try {
    if (changed.value.includes('data_home') && !await confirm?.(t('envSwitch'), t('envConfirm', {
      from: data.effective.data_home, to: values.data_home,
    }))) return
    const changes = Object.fromEntries(changed.value.map(k => [k, values[k] === data.defaults[k] ? null : values[k]]))
    const result = await props.owner.client.json(path, {
      target, signal, method: 'PATCH', body: { expected_revision: data.revision, changes }, parse: parseSettings,
    }).catch(async error => {
      if (knownRejection(error) || signal.aborted) throw error
      const actual = await props.owner.client.json(path, { target, signal, cache: 'no-store', parse: parseDetails })
      if (actual.revision <= data.revision || !changed.value.every(k => values[k] === actual.values[k])) throw error
      return actual
    })
    applySettings({ ...data, ...result })
    notify?.('success', t(result.restart_required.length ? 'envRestart' : 'envSaved'))
  } catch (error) {
    failure.value = error
    await nextTick()
    alert.value?.focus()
  } finally {
    busy.value = false
  }
}

async function openFolder() {
  try {
    if (target !== props.owner.runtimeTarget()) throw new Error('Runtime changed')
    await props.owner.client.json(path + '/open-folder', { method: 'POST', body: {}, target: props.owner.storageTarget(), signal })
  } catch {
    notify?.('error', t('folderUnavailable'))
  }
}

async function copy(value: string) {
  try {
    await navigator.clipboard.writeText(value)
    notify?.('success', t('envCopied'))
  } catch {
    notify?.('error', t('envCopyFailed'))
  }
}

onMounted(load)
onUnmounted(() => controller.abort())
</script>

<template>
  <section class="ap-panel environment">
    <ResourceDetailHeader :title="t('environment')" :back-disabled="busy" @back="$emit('back')">
      <template #actions>
        <Button variant="muted-textonly" :disabled="busy || !info" @click="reset">{{ t('envReset') }}</Button>
      </template>
    </ResourceDetailHeader>
    <div class="ap-scroll-body">
      <p v-if="busy && !info">{{ t('loading') }}</p>
      <form v-if="info && draft" id="ap-environment" @submit.prevent="save" @keydown.stop>
        <FormLayout>
          <SettingGroup :title="t('envStorage')">
            <template #actions>
              <div class="ap-tools">
                <Button size="icon" variant="muted-textonly" icon="icon-[lucide--copy]" :aria-label="t('envCopyPath')" type="button"
                  @click="copy(info.effective.data_home)" />
                <Button size="icon" variant="secondary" icon="icon-[lucide--folder-open]" :aria-label="t('envOpen')" type="button"
                  :disabled="info.storage.can_open !== true" @click="openFolder" />
              </div>
            </template>
            <FormItem id="env-current-path" v-slot="{ control }" size="notes" :label="t('envPath')"
              :tooltip="info.sources.data_home === 'external' ? t('envExternal') : t('envPathHelp')">
              <output v-bind="control" class="path">{{ info.effective.data_home }}</output>
            </FormItem>
            <FormItem class="env-row" v-if="info.sources.data_home !== 'external'" id="env-path" v-slot="{ control }" size="notes" :label="t('envNextPath')">
              <Input v-bind="control" v-model="draft.data_home" required :disabled="busy" />
            </FormItem>
            <ResourceDetailFields :items="storageItems" />
          </SettingGroup>
          <SettingGroup :title="t('envDependencies')">
            <p v-if="!info.diagnostics">{{ t('envChecksUnavailable') }}</p>
            <ResourceDetailFields v-else :items="info.diagnostics.dependencies.map(item => ({
              label: item.name, value: [item.version, t('envDependency_' + item.status)].filter(Boolean).join(' · '),
            }))" />
          </SettingGroup>
          <SettingGroup v-for="group in groups" :key="group.title" responsive :title="t(group.title)">
            <FormItem class="env-row" v-if="group.fields === previewKeys" id="env-hover" v-slot="{ control }" size="compact" :label="t('envHover')">
              <Switch v-bind="control" v-model="draft.hover_enabled" :disabled="busy" :aria-label="t('envHover')" />
            </FormItem>
            <FormItem v-if="group.fields === previewKeys" class="env-row" id="env-node-auto-preview"
              v-slot="{ control }" size="compact" :label="t('envNodeAutoPreview')">
              <Switch v-bind="control" v-model="draft.node_auto_preview" :disabled="busy" :aria-label="t('envNodeAutoPreview')" />
            </FormItem>
            <FormItem class="env-row" v-for="key in group.fields" :id="'env-' + key" :key="key" v-slot="{ control }" :label="t('env_' + key)"
              :tooltip="t('envHelp_' + key, { size: size(info.pixel_limit) })">
              <SingleSelect v-bind="control" size="lg" :accessible-label="t('env_' + key)"
                :disabled="busy || (key === 'hover_delay_ms' && !draft.hover_enabled)" :model-value="String(draft[key])"
                :options="info.choices[key].map(n => ({ name: optionName(key, n), value: String(n) }))"
                @update:model-value="draft[key] = Number($event)" />
            </FormItem>
          </SettingGroup>
          <SettingGroup :title="t('envAI')">
            <FormItem class="env-row" id="env-port" v-slot="{ control }" :label="t('envPort')"
              :tooltip="info.sources.mcp_port === 'external' ? t('envExternal') : t('envCurrent', { port: info.effective.mcp_port })" :error="invalidPort ? t('envInvalidPort', info.portLimits) : undefined">
              <Input v-bind="control" type="number" :min="info.portLimits.min" :max="info.portLimits.max" :model-value="draft.mcp_port ? String(draft.mcp_port) : ''"
                :disabled="busy || info.sources.mcp_port === 'external'" @update:model-value="draft.mcp_port = Number($event)" />
            </FormItem>
          </SettingGroup>
        </FormLayout>
      </form>
      <div v-if="failure" ref="alert" tabindex="-1" role="alert">
        {{ t(failure instanceof ApiError && failure.code === 'REVISION_CONFLICT' ? 'envConflict' : 'envFailure') }}
        <RequestReference :error="failure" />
        <Button variant="secondary" :disabled="busy" @click="load">{{ t('envReload') }}</Button>
      </div>
    </div>
    <FormActions v-if="info" :cancel-label="t('cancel')" :cancel-disabled="busy" @cancel="$emit('cancel')">
      <small v-if="info.restart_required.length">{{ t('envRestart') }}</small>
      <Button type="submit" form="ap-environment" variant="primary" :disabled="busy || !changed.length || invalidPort || !draft?.data_home.trim()">
        {{ t('save') }}
      </Button>
    </FormActions>
  </section>
</template>

<style scoped>
.environment { display: flex; flex-direction: column; }
.environment > header, .environment > footer { flex: none; }
.environment > .ap-scroll-body { flex: 1; padding-block-end: 1rem; }
.environment .env-row { max-width: none; }
.environment .ap-setting-group + .ap-setting-group { margin-top: .5rem; padding-top: 1rem; }
.environment .ap-tools { gap: .25rem; }
[role="alert"] { scroll-margin-block: 1rem; }
.path, small { overflow-wrap: anywhere; }
small { color: var(--muted-foreground); }
</style>
