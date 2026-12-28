<script setup lang="ts">
import DisclosureRow from '@/shared/components/DisclosureRow.vue'
import { computed, inject, nextTick, onMounted, onUnmounted, ref, shallowRef, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, knownRejection } from '@/api/errors'
import { confirmKey } from '@/host/types'
import { useHostNotifications } from '@/host/notifications'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { formatSize } from '@/shared/formatSize'
import { Button, Input, SingleSelect, Switch } from '@/shared/ui'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import StorageDirectoryPath from './components/StorageDirectoryPath.vue'
import FormItem from '@/shared/components/FormItem.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import FormActions from '@/shared/components/FormActions.vue'
import ResourceSettingsSection from './components/ResourceSettingsSection.vue'
import MemoryLimitField from './components/MemoryLimitField.vue'
import { optionName, parseDetails, parseSettings, path, performanceKeys, preferenceKeysBySection, type EnvironmentPreferenceInput, type PreferenceSection, type Key } from './environment'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; sectionName: PreferenceSection }>()
const sectionTitles = { performance: 'performanceSettings', preview: 'envPreview', library: 'envStorage', ai: 'envAI' }
defineEmits<{ cancel: []; back: []; openCache: [] }>()
const { t } = useI18n()
const confirm = inject(confirmKey)
const notify = useHostNotifications()
const controller = new AbortController()
const { signal } = controller
const info = shallowRef<ReturnType<typeof parseDetails>>()
const preferenceValues = ref<EnvironmentPreferenceInput>()
const busy = ref(false)
const failure = shallowRef<unknown>()
const alert = useTemplateRef('alert')
const sectionTitle = computed(() => t(sectionTitles[props.sectionName]))
const sectionKeys = computed<readonly Key[]>(() => preferenceKeysBySection[props.sectionName])
const editableKeys = computed(() => sectionKeys.value.filter(key => info.value?.sources[key] !== 'external'))
const changed = computed(() => editableKeys.value.filter(key => preferenceValues.value?.[key] !== info.value?.values[key]))
const hasPendingRestart = computed(() => sectionKeys.value.some(key => info.value?.restart_required.includes(key)))
const advancedChoices = computed(() => props.sectionName === 'performance' ? performanceKeys : ['cache_bytes'] as const)
const invalidPort = computed(() => {
  if (props.sectionName !== 'ai' || !preferenceValues.value || !info.value || info.value.sources.mcp_port === 'external') return false
  const { min, max } = info.value.portLimits
  const port = preferenceValues.value.mcp_port
  return !Number.isInteger(port) || port < min || port > max
})

async function canLeave() {
  return !busy.value && (!changed.value.length || !!await confirm?.(sectionTitle.value, t('envDiscard')))
}
defineExpose({ canLeave })
let target: ReturnType<typeof props.owner.runtimeTarget>

function applySettings(result: ReturnType<typeof parseDetails>) {
  info.value = result
  preferenceValues.value = { ...result.values }
  const { hover_enabled, node_auto_preview, hover_delay_ms, max_edge } = result.values
  props.owner.applyPreview({
    revision: result.revision, hover_enabled, node_auto_preview, hover_delay_ms, max_edge,
  })
}

async function loadPreferences() {
  if (!await canLeave()) return
  busy.value = true
  failure.value = undefined
  try {
    const current = props.owner.runtimeTarget()
    const preferencesSnapshot = await props.owner.client.json(path, { target: current, signal, cache: 'no-store', parse: parseDetails })
    target = current
    applySettings(preferencesSnapshot)
  } catch (error) {
    failure.value = error
  } finally {
    busy.value = false
  }
}

function resetSectionDefaults() {
  const snapshot = info.value
  if (!snapshot || !preferenceValues.value) return
  Object.assign(preferenceValues.value, Object.fromEntries(editableKeys.value.map(key => [key, snapshot.defaults[key]])))
}

async function saveSectionPreferences() {
  const savedPreferences = info.value
  const draftPreferences = preferenceValues.value
  if (!savedPreferences || !draftPreferences || busy.value || !changed.value.length || invalidPort.value || (props.sectionName === 'library' && !draftPreferences.data_home.trim())) return
  busy.value = true
  failure.value = undefined
  try {
    if (changed.value.includes('data_home') && !await confirm?.(t('envSwitch'), t('envConfirm', {
      from: savedPreferences.effective.data_home, to: draftPreferences.data_home,
    }))) return
    const changes = Object.fromEntries(changed.value.map(key => [key, draftPreferences[key] === savedPreferences.defaults[key] ? null : draftPreferences[key]]))
    const updatedPreferences = await props.owner.client.json(path, {
      target, signal, method: 'PATCH', body: { expected_revision: savedPreferences.revision, changes }, parse: parseSettings,
    }).catch(async error => {
      if (knownRejection(error) || signal.aborted) throw error
      const actual = await props.owner.client.json(path, { target, signal, cache: 'no-store', parse: parseDetails })
      if (actual.revision <= savedPreferences.revision || !changed.value.every(key => draftPreferences[key] === actual.values[key])) throw error
      return actual
    })
    applySettings({ ...savedPreferences, ...updatedPreferences })
    notify?.('success', t(hasPendingRestart.value ? 'envRestart' : 'envSaved'))
  } catch (error) {
    failure.value = error
    await nextTick()
    alert.value?.focus()
  } finally {
    busy.value = false
  }
}

async function openLibraryDirectory() {
  try {
    if (target !== props.owner.runtimeTarget()) throw new Error('Runtime changed')
    await props.owner.client.json(path + '/open-folder', { method: 'POST', body: {}, target: props.owner.storageTarget(), signal })
  } catch {
    notify?.('error', t('folderUnavailable'))
  }
}

onMounted(loadPreferences)
onUnmounted(() => controller.abort())
</script>

<template>
  <section class="ap-panel environment">
    <ResourceDetailHeader :title="sectionTitle" :back-disabled="busy" @back="$emit('back')">
      <template #actions>
        <Button v-if="info && editableKeys.length" variant="muted-textonly" :disabled="busy" @click="resetSectionDefaults">{{ t('envReset') }}</Button>
      </template>
    </ResourceDetailHeader>
    <div class="ap-scroll-body">
      <slot v-if="sectionName === 'ai'" />
      <p v-if="busy && !info">{{ t('loading') }}</p>
      <p v-if="hasPendingRestart" role="status">{{ t('envRestart') }}</p>
      <form v-if="info && preferenceValues" id="ap-environment" @submit.prevent="saveSectionPreferences" @keydown.stop>
        <FormLayout>
          <SettingGroup v-if="sectionName === 'library'" :title="t('envPath')">
            <template #actions>
              <div class="ap-tools">
                <Button size="icon" variant="secondary" icon="icon-[lucide--folder-open]" :aria-label="t('envOpen')" type="button"
                  :disabled="info.storage.can_open !== true" @click="openLibraryDirectory" />
              </div>
            </template>
            <StorageDirectoryPath :directory-path="info.effective.data_home" />
            <small>{{ t(info.sources.data_home === 'external' ? 'envExternal' : 'envPathHelp') }}</small>
            <FormItem class="env-row" v-if="info.sources.data_home !== 'external'" id="env-path" v-slot="{ control: startupPathControl }" size="notes" :label="t('envNextPath')">
              <Input v-bind="startupPathControl" v-model="preferenceValues.data_home" required :disabled="busy" />
            </FormItem>
            <small>{{ t('storageExpandHint') }}</small>
          </SettingGroup>
          <ResourceSettingsSection v-else-if="sectionName === 'performance'" :owner :disabled="busy" :preferences="preferenceValues" :revision="info.revision" @open-cache="$emit('openCache')"
            @change-resource="preferenceValues = { ...preferenceValues, ...$event }" />
          <template v-else-if="sectionName === 'preview'">
            <SettingGroup responsive :title="t('settingsAssets')">
              <FormItem class="env-row" id="env-hover" v-slot="{ control: hoverControl }" size="compact" :label="t('envHover')">
                <Switch v-bind="hoverControl" v-model="preferenceValues.hover_enabled" :disabled="busy" :aria-label="t('envHover')" />
              </FormItem>
              <FormItem v-if="preferenceValues.hover_enabled" id="env-hover_delay_ms" v-slot="{ control: delayControl }" class="env-row"
                :label="t('env_hover_delay_ms')" :tooltip="t('envHelp_hover_delay_ms')">
                <SingleSelect v-bind="delayControl" size="lg" :accessible-label="t('env_hover_delay_ms')" :disabled="busy"
                  :model-value="String(preferenceValues.hover_delay_ms)" :options="info.choices.hover_delay_ms.map(delay => ({ name: optionName('hover_delay_ms', delay), value: String(delay) }))"
                  @update:model-value="preferenceValues.hover_delay_ms = Number($event)" />
              </FormItem>
            </SettingGroup>
            <SettingGroup responsive :title="t('settingsWorkflow')">
              <FormItem :tooltip="t('envNodePreviewHelp')" class="env-row" id="env-node-auto-preview"
                v-slot="{ control: previewControl }" size="compact" :label="t('envNodeAutoPreview')">
                <Switch v-bind="previewControl" v-model="preferenceValues.node_auto_preview" :disabled="busy" :aria-label="t('envNodeAutoPreview')" />
              </FormItem>
            </SettingGroup>
          </template>
          <details v-if="sectionName !== 'library'" class="advanced">
            <DisclosureRow>{{ t('settingsAdvanced') }}</DisclosureRow>
            <SettingGroup v-if="sectionName === 'ai'" responsive>
              <FormItem class="env-row" id="env-port" v-slot="{ control: portControl }" :label="t('envPort')"
                :error="invalidPort ? t('envInvalidPort', info.portLimits) : undefined">
                <Input v-bind="portControl" type="number" :min="info.portLimits.min" :max="info.portLimits.max" :model-value="preferenceValues.mcp_port ? String(preferenceValues.mcp_port) : ''"
                  :disabled="busy || info.sources.mcp_port === 'external'" @update:model-value="preferenceValues.mcp_port = Number($event)" />
              </FormItem>
              <small>{{ info.sources.mcp_port === 'external' ? t('envExternal') : t('envCurrent', { port: info.effective.mcp_port }) }}</small>
            </SettingGroup>
            <SettingGroup v-else responsive>
              <MemoryLimitField v-if="sectionName === 'performance'" v-model="preferenceValues.minimum_system_free_bytes" preference-key="minimum_system_free_bytes" :disabled="busy" />
              <h3 v-if="sectionName === 'performance'" class="ap-heading">{{ t('envPerformance') }}</h3>
              <FormItem class="env-row" v-for="key in advancedChoices" :id="'env-' + key" :key="key" v-slot="{ control: budgetControl }" :label="t('env_' + key)"
                :tooltip="t('envHelp_' + key, { size: formatSize(info.pixel_limit) })">
                <SingleSelect v-bind="budgetControl" size="lg" :accessible-label="t('env_' + key)"
                  :disabled="busy" :model-value="String(preferenceValues[key])"
                  :options="info.choices[key].map(n => ({ name: optionName(key, n), value: String(n) }))"
                  @update:model-value="preferenceValues[key] = Number($event)" />
              </FormItem>
            </SettingGroup>
          </details>
        </FormLayout>
      </form>
      <div v-if="failure" ref="alert" tabindex="-1">
        <InlineFeedback severity="error" :message="t(failure instanceof ApiError && failure.code === 'REVISION_CONFLICT' ? 'envConflict' : 'envFailure')">
          <RequestReference :error="failure" />
          <Button variant="secondary" :disabled="busy" @click="loadPreferences">{{ t('envReload') }}</Button>
        </InlineFeedback>
      </div>
    </div>
    <FormActions v-if="changed.length" :cancel-label="t('cancel')" :cancel-disabled="busy" @cancel="$emit('cancel')">
      <Button type="submit" form="ap-environment" variant="primary" :disabled="busy || invalidPort || (sectionName === 'library' && !preferenceValues?.data_home.trim())">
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
[tabindex="-1"] { scroll-margin-block: 1rem; }
.advanced { border-top: 1px solid var(--border); padding-top: 1rem; }
small { overflow-wrap: anywhere; }
small { color: var(--muted-foreground); }
</style>
