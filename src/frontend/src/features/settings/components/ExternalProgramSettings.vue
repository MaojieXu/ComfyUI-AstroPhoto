<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import {
  detectSoftware, isSoftwareSettingValue, loadSoftware, pickSoftwareProgram, saveSoftwareProgram, software, validateSoftware,
  type SoftwareExternal, type SoftwareExternalSource, type SoftwareExternalStatus, type SoftwareItem, type SoftwarePickerOwner,
  type SoftwareSetting, type SoftwareSettingValue,
} from '@/api/software'
import FormItem from '@/shared/components/FormItem.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Input, SingleSelect, Switch } from '@/shared/ui'
import SoftwareProducts from './SoftwareProducts.vue'

type ExternalSoftwareItem = SoftwareItem & { external: SoftwareExternal }
type DetailAction = 'browse' | 'detect' | 'validate' | 'save'
type DetailError = '' | 'browse' | 'detect' | 'validate' | 'save' | 'unconfirmed'

const props = defineProps<{
  owner: SoftwarePickerOwner
  item: ExternalSoftwareItem
  revision: number
  language: 'zh' | 'en'
  disabled?: boolean
}>()
const emit = defineEmits<{ programStateChanged: [programState: { busy: boolean; saving: boolean; canSave: boolean }] }>()
const { t } = useI18n()
const externalStatusKeys: Record<SoftwareExternalStatus, string> = {
  ready: 'softwareExternalReady',
  not_found: 'softwareExternalNotFound',
  invalid: 'softwareExternalInvalid',
  unsupported: 'softwareExternalUnsupported',
}
const externalSourceKeys: Record<SoftwareExternalSource, string> = {
  automatic: 'softwareSourceAutomatic',
  manual: 'softwareSourceManual',
}
const errorKeys: Record<Exclude<DetailError, ''>, string> = {
  browse: 'softwareBrowseFailed',
  detect: 'softwareDetectFailed',
  validate: 'softwareValidateFailed',
  save: 'softwareSaveFailed',
  unconfirmed: 'softwareSaveUnconfirmed',
}

const baseRevision = ref(props.revision)
const basePath = ref(props.item.external.path)
const baseSource = ref(props.item.external.pathSource)
const baseSettings = shallowRef(props.item.runtimeSettings)
const settingDraft = ref(readProgramSettings(props.item.runtimeSettings))
const settingGroups = computed(() => [
  { title: 'softwareRuntime', settings: baseSettings.value.filter(setting => !setting.isAdvanced && !(props.item.external.productManagement === 'licenses' && setting.id === 'device_index')) },
  { title: 'softwareAdvanced', settings: baseSettings.value.filter(setting => setting.isAdvanced) },
].filter(group => group.settings.length))
const changedSettings = computed(() => baseSettings.value.filter(setting => settingDraft.value[setting.id] !== setting.value))
const canRestoreSettings = computed(() => baseSettings.value.some(setting => settingDraft.value[setting.id] !== setting.default))
const pathInput = ref(props.item.external.path ?? '')
const mode = ref<SoftwareExternalSource>(props.item.external.pathSource)
const checked = shallowRef<SoftwareExternal>()
const action = ref<DetailAction>()
const error = ref<DetailError>('')
const saved = ref(false)
const conflict = ref(false)
const forceSave = ref(false)
let requestController: AbortController | undefined
let token = 0

const normalizedPath = computed(() => pathInput.value.trim() || null)
const payload = computed(() => mode.value === 'automatic' || !normalizedPath.value ? null : normalizedPath.value)
const configurationChanged = computed(() => mode.value === 'automatic'
  ? baseSource.value !== 'automatic'
  : baseSource.value !== 'manual' || normalizedPath.value !== basePath.value)
const recovered = computed(() => checked.value?.programStatus === 'ready' && props.item.external.programStatus !== 'ready')
const hasProgramEdits = computed(() => configurationChanged.value || forceSave.value || changedSettings.value.length > 0)
const programDisabled = computed(() => !!props.disabled || !!action.value)
const canSave = computed(() => (hasProgramEdits.value || recovered.value) && !programDisabled.value
  && changedSettings.value.every(setting => isSoftwareSettingValue(setting, settingDraft.value[setting.id])))
const saving = computed(() => action.value === 'save')
const busy = computed(() => !!action.value)
const downloadUrl = computed(() => checked.value?.downloadUrl || props.item.external.downloadUrl)
const detailFields = computed(() => [
  { label: t('softwareStatus'), value: t(props.item.enabled ? 'softwareOn' : 'softwareOff') },
  { label: t('softwareReadiness'), value: t(externalStatusKeys[props.item.external.programStatus]) },
  { label: t('softwareVersion'), value: props.item.external.version ?? '—' },
  { label: t('softwareSource'), value: t(externalSourceKeys[props.item.external.pathSource]) },
  { label: t('softwareBase'), value: props.item.count },
  { label: t('softwareBatch'), value: props.item.nodeIds.length - props.item.count },
])

watch([busy, saving, canSave], () => {
  emit('programStateChanged', { busy: busy.value, saving: saving.value, canSave: canSave.value })
}, { immediate: true, flush: 'sync' })

watch(
  () => [props.revision, props.item.external.path, props.item.external.pathSource] as const,
  ([revision, path, source]) => {
    if (revision === baseRevision.value && path === basePath.value && source === baseSource.value) return
    if (hasProgramEdits.value) {
      conflict.value = true
      return
    }
    if (!saving.value) abortRequest()
    reset()
  },
)

function clearMessages() {
  error.value = ''
  saved.value = false
}

function readProgramSettings(runtimeSettings: SoftwareSetting[]) {
  return Object.fromEntries(runtimeSettings.map(setting => [setting.id, setting.value] as const))
}

function updateSetting(setting: SoftwareSetting, draftEntry: SoftwareSettingValue | string | undefined) {
  settingDraft.value[setting.id] = draftEntry === '' || draftEntry === undefined ? Number.NaN
    : typeof draftEntry === 'string' ? Number(draftEntry) : draftEntry
  clearMessages()
}

function restoreProgramDefaults() {
  for (const setting of baseSettings.value) settingDraft.value[setting.id] = setting.default
  clearMessages()
}

function getSettingError(setting: SoftwareSetting) {
  if (isSoftwareSettingValue(setting, settingDraft.value[setting.id])) return
  if (setting.min !== null && setting.max !== null) return t('softwareRange', { min: setting.min, max: setting.max })
  if (setting.min !== null) return t('softwareMinimum', { min: setting.min })
  if (setting.max !== null) return t('softwareMaximum', { max: setting.max })
  return t('softwareInteger')
}

function reset() {
  baseRevision.value = props.revision
  basePath.value = props.item.external.path
  baseSource.value = props.item.external.pathSource
  baseSettings.value = props.item.runtimeSettings
  settingDraft.value = readProgramSettings(props.item.runtimeSettings)
  pathInput.value = props.item.external.path ?? ''
  mode.value = props.item.external.pathSource
  checked.value = undefined
  forceSave.value = false
  conflict.value = false
  clearMessages()
}

function updatePath(value: string | number | undefined) {
  pathInput.value = value === undefined ? '' : String(value)
  mode.value = 'manual'
  checked.value = undefined
  forceSave.value = false
  clearMessages()
}

function abortRequest() {
  token++
  requestController?.abort()
  requestController = undefined
  action.value = undefined
}

async function run(kind: DetailAction, work: (signal: AbortSignal) => Promise<void>) {
  if (programDisabled.value) return
  abortRequest()
  const controller = new AbortController()
  requestController = controller
  const current = ++token
  action.value = kind
  clearMessages()
  try {
    await work(controller.signal)
  } catch (failure) {
    if (controller.signal.aborted || current !== token) return
    if (kind === 'save' && failure instanceof ApiError && failure.code === 'REVISION_CONFLICT') {
      conflict.value = true
      await loadSoftwareAfterConflict(controller.signal, current)
    } else if (kind === 'save' && failure instanceof ApiError && failure.code === 'WRITE_UNCONFIRMED')
      error.value = 'unconfirmed'
    else error.value = kind
  } finally {
    if (current === token) {
      action.value = undefined
      requestController = undefined
    }
  }
}

async function loadSoftwareAfterConflict(signal: AbortSignal, current: number) {
  const response = await loadSoftware(props.owner, undefined, signal).catch(() => undefined)
  if (!response || signal.aborted || current !== token) return
  const updated = response.packages.find(entry => entry.id === props.item.id)
  if (!updated?.external) return
  const external = updated.external
  // Rebase only the user's edits. Leave unrelated settings from the other page intact.
  const pendingSettings = new Set(changedSettings.value.map(setting => setting.id))
  for (const setting of updated.runtimeSettings) {
    if (!pendingSettings.has(setting.id)) settingDraft.value[setting.id] = setting.value
  }
  baseSettings.value = updated.runtimeSettings
  if (!configurationChanged.value && !forceSave.value && !recovered.value) {
    pathInput.value = external.path ?? ''
    mode.value = external.pathSource
    checked.value = undefined
  }
  baseRevision.value = response.revision
  basePath.value = external.path
  baseSource.value = external.pathSource
}

function browse() {
  void run('browse', async signal => {
    const path = await pickSoftwareProgram(props.owner, props.language, signal)
    if (signal.aborted || !path) return
    pathInput.value = path
    mode.value = 'manual'
    checked.value = undefined
    forceSave.value = false
  })
}

function detect() {
  void run('detect', async signal => {
    const result = await detectSoftware(props.owner, props.item.id, signal)
    if (signal.aborted) return
    checked.value = result
    mode.value = 'automatic'
    pathInput.value = result.path ?? ''
    forceSave.value = true
  })
}

function validate() {
  const path = normalizedPath.value
  if (!path) return
  void run('validate', async signal => {
    const result = await validateSoftware(props.owner, props.item.id, path, signal)
    if (signal.aborted) return
    checked.value = result
    if (result.programStatus === 'ready' && result.path) pathInput.value = result.path
  })
}

function useAutomatic() {
  if (programDisabled.value) return
  mode.value = 'automatic'
  pathInput.value = ''
  checked.value = undefined
  forceSave.value = true
  clearMessages()
}

function cancelEdit() {
  if (!busy.value) reset()
}

function saveProgram() {
  if (!canSave.value) return
  const revision = baseRevision.value
  const selectedPath = configurationChanged.value || recovered.value || forceSave.value ? payload.value : undefined
  const changes = changedSettings.value.length
    ? Object.fromEntries(changedSettings.value.map(setting => [setting.id, settingDraft.value[setting.id]] as const))
    : undefined
  void run('save', async signal => {
    const response = await saveSoftwareProgram(props.owner, props.item.id, selectedPath, revision, signal, changes)
    if (signal.aborted) return
    if (software.value !== response) {
      conflict.value = true
      return
    }
    const updated = response.packages.find(entry => entry.id === props.item.id)
    if (updated?.external) {
      basePath.value = updated.external.path
      baseSource.value = updated.external.pathSource
      pathInput.value = updated.external.path ?? ''
      mode.value = updated.external.pathSource
      baseSettings.value = updated.runtimeSettings
      settingDraft.value = readProgramSettings(updated.runtimeSettings)
      checked.value = selectedPath === undefined ? undefined : updated.external
    }
    baseRevision.value = response.revision
    forceSave.value = false
    conflict.value = false
    saved.value = true
  })
}

defineExpose({ saveProgram, cancelEdit })

onBeforeUnmount(abortRequest)
</script>

<template>
  <div class="external-program">
    <SettingGroup :title="item.name[language]">
      <ResourceDetailFields :items="detailFields" />
    </SettingGroup>
    <SettingGroup :title="t('softwareProgram')">
      <FormItem id="software-program-path" v-slot="{ control: pathAttributes }" size="notes"
        :label="t('softwareProgramPath')" :hint="t('softwareProgramHint')">
        <div class="program-path">
          <Input v-bind="pathAttributes" :model-value="pathInput" :disabled="programDisabled"
            :placeholder="t('softwareProgramPlaceholder')" spellcheck="false" @update:model-value="updatePath" />
          <Button type="button" size="md" variant="secondary" icon="icon-[lucide--folder-open]"
            :disabled="programDisabled" @click="browse">{{ t('softwareBrowse') }}</Button>
        </div>
      </FormItem>
      <div class="program-actions">
        <Button type="button" size="md" variant="secondary" icon="icon-[lucide--search]"
          :disabled="programDisabled" :loading="action === 'detect'" @click="detect">
          {{ t('softwareDetect') }}
        </Button>
        <Button type="button" size="md" variant="secondary" icon="icon-[lucide--check]"
          :disabled="programDisabled || !normalizedPath" :loading="action === 'validate'" @click="validate">
          {{ t('softwareValidate') }}
        </Button>
        <Button type="button" size="md" variant="muted-textonly" icon="icon-[lucide--rotate-ccw]"
          :disabled="programDisabled" @click="useAutomatic">{{ t('softwareUseAutomatic') }}</Button>
        <Button v-if="downloadUrl" as="a" :href="downloadUrl" target="_blank" rel="noopener noreferrer"
          size="md" variant="secondary" icon="icon-[lucide--external-link]">{{ t('softwareDownload') }}</Button>
      </div>
      <div v-if="checked" class="program-result" role="status">
        <strong>{{ t('softwareCheckResult') }}</strong>
        {{ t(externalStatusKeys[checked.programStatus]) }} {{ checked.version }}
      </div>
    </SettingGroup>
    <SoftwareProducts v-if="item.external.productManagement && item.external.programStatus === 'ready'"
      :management-kind="item.external.productManagement"
      :key="item.id + item.external.path" :owner="owner" :bundle-id="item.id" :disabled="programDisabled || configurationChanged"
      :device-index="Number(settingDraft.device_index ?? 0)" @select-device="settingDraft.device_index = $event; clearMessages()" />
    <SettingGroup v-for="(group, index) in settingGroups" :key="group.title" :title="t(group.title)">
      <template v-if="index === 0" #actions>
        <Button type="button" size="md" variant="muted-textonly" icon="icon-[lucide--rotate-ccw]"
          :disabled="programDisabled || !canRestoreSettings" @click="restoreProgramDefaults">{{ t('envReset') }}</Button>
      </template>
      <p v-if="index === 0" class="runtime-hint">{{ t('softwareRuntimeHint') }}</p>
      <FormItem v-for="setting in group.settings" :key="setting.id" :id="'software-setting-' + setting.id"
        v-slot="{ control: settingAttributes }" :size="setting.controlKind === 'toggle' ? 'compact' : 'number'"
        :label="setting.title[language]" :tooltip="setting.description[language]" :error="getSettingError(setting)"
        @reset="!programDisabled && updateSetting(setting, setting.default)">
        <Switch v-if="setting.controlKind === 'toggle'" v-bind="settingAttributes" :aria-label="setting.title[language]"
          :disabled="programDisabled" :model-value="settingDraft[setting.id] === true"
          @update:model-value="updateSetting(setting, $event)" />
        <SingleSelect v-else-if="setting.controlKind === 'select'" v-bind="settingAttributes" size="lg"
          :accessible-label="setting.title[language]" :disabled="programDisabled" :model-value="String(settingDraft[setting.id])"
          :options="setting.choices.map(choice => ({
            name: setting.unit === 'seconds' ? t('softwareSeconds', { count: choice }) : String(choice), value: String(choice),
          }))" @update:model-value="updateSetting(setting, $event)" />
        <div v-else class="runtime-number">
          <Input v-bind="settingAttributes" type="number" step="1" :min="setting.min ?? undefined" :max="setting.max ?? undefined"
            :model-value="Number.isNaN(settingDraft[setting.id]) ? '' : String(settingDraft[setting.id])"
            :disabled="programDisabled" @update:model-value="updateSetting(setting, $event)" />
          <span v-if="setting.unit === 'seconds'">{{ t('softwareSecondsUnit') }}</span>
        </div>
      </FormItem>
    </SettingGroup>
    <InlineFeedback v-if="error || conflict" class="program-alert" severity="error" :message="t(error ? errorKeys[error] : 'softwareConflict')" />
    <p v-if="saved" class="program-saved" role="status">{{ t('softwareSaved') }}</p>
  </div>
</template>

<style scoped>
.external-program { min-width: 0; max-width: 47.5rem; }
.runtime-hint { margin: 0; color: var(--muted-foreground); font-size: .8125rem; }
.runtime-number { display: flex; gap: .5rem; align-items: center; }
.runtime-number :deep(input) { flex: 1; min-width: 0; }
.program-path { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; width: 100%; min-width: 0; }
.program-path :deep(input) { flex: 1 1 9rem; min-width: 0; }
.program-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; }
.program-result { padding-top: .75rem; border-top: 1px solid var(--border); min-width: 0; }
.program-result strong { display: block; }
.program-alert, .program-saved { margin: .5rem 0 0; overflow-wrap: anywhere; }
.program-saved { color: var(--success, #39ba80); }
</style>
