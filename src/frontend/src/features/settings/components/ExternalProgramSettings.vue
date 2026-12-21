<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import {
  detectSoftware, loadSoftware, pickSoftwareProgram, saveSoftwareProgram, software, validateSoftware,
  type SoftwareExternal, type SoftwareExternalSource, type SoftwareExternalStatus, type SoftwareItem, type SoftwarePickerOwner,
} from '@/api/software'
import FormItem from '@/shared/components/FormItem.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Input } from '@/shared/ui'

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
const emit = defineEmits<{ state: [value: { busy: boolean; saving: boolean; canSave: boolean }] }>()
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
const baseSource = ref(props.item.external.source)
const pathInput = ref(props.item.external.path ?? '')
const mode = ref<SoftwareExternalSource>(props.item.external.source)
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
const recovered = computed(() => checked.value?.status === 'ready' && props.item.external.status !== 'ready')
const changed = computed(() => configurationChanged.value || recovered.value || forceSave.value)
const edited = computed(() => configurationChanged.value || forceSave.value)
const programDisabled = computed(() => !!props.disabled || !!action.value)
const canSave = computed(() => changed.value && !programDisabled.value)
const saving = computed(() => action.value === 'save')
const busy = computed(() => !!action.value)
const downloadUrl = computed(() => checked.value?.downloadUrl || props.item.external.downloadUrl)
const detailFields = computed(() => [
  { label: t('softwareStatus'), value: t(props.item.enabled ? 'softwareOn' : 'softwareOff') },
  { label: t('softwareReadiness'), value: t(externalStatusKeys[props.item.external.status]) },
  { label: t('softwareVersion'), value: props.item.external.version ?? '—' },
  { label: t('softwareSource'), value: t(externalSourceKeys[props.item.external.source]) },
  { label: t('softwareBase'), value: props.item.count },
  { label: t('softwareBatch'), value: props.item.nodeIds.length - props.item.count },
])

watch([busy, saving, canSave], () => {
  emit('state', { busy: busy.value, saving: saving.value, canSave: canSave.value })
}, { immediate: true, flush: 'sync' })

watch(
  () => [props.revision, props.item.external.path, props.item.external.source] as const,
  ([revision, path, source]) => {
    if (revision === baseRevision.value && path === basePath.value && source === baseSource.value) return
    if (edited.value) {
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

function reset() {
  baseRevision.value = props.revision
  basePath.value = props.item.external.path
  baseSource.value = props.item.external.source
  pathInput.value = props.item.external.path ?? ''
  mode.value = props.item.external.source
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
  const external = response.items.find(entry => entry.id === props.item.id)?.external
  if (!external) return
  baseRevision.value = response.revision
  basePath.value = external.path
  baseSource.value = external.source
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
    if (result.status === 'ready' && result.path) pathInput.value = result.path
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
  void run('save', async signal => {
    const response = await saveSoftwareProgram(props.owner, props.item.id, payload.value, revision, signal)
    if (signal.aborted) return
    if (software.value !== response) {
      conflict.value = true
      return
    }
    const updated = response.items.find(entry => entry.id === props.item.id)
    if (updated?.external) {
      basePath.value = updated.external.path
      baseSource.value = updated.external.source
      pathInput.value = updated.external.path ?? ''
      mode.value = updated.external.source
      checked.value = updated.external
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
      <FormItem id="software-program-path" v-slot="{ control }" size="notes"
        :label="t('softwareProgramPath')" :hint="t('softwareProgramHint')">
        <div class="program-path">
          <Input v-bind="control" :model-value="pathInput" :disabled="programDisabled"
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
        {{ t(externalStatusKeys[checked.status]) }} {{ checked.version }}
      </div>
      <p v-if="error" class="program-alert" role="alert">{{ t(errorKeys[error]) }}</p>
      <p v-else-if="conflict" class="program-alert" role="alert">{{ t('softwareConflict') }}</p>
      <p v-if="saved" class="program-saved" role="status">{{ t('softwareSaved') }}</p>
    </SettingGroup>
  </div>
</template>

<style scoped>
.external-program { min-width: 0; max-width: 47.5rem; }
.program-path { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; width: 100%; min-width: 0; }
.program-path :deep(input) { flex: 1 1 9rem; min-width: 0; }
.program-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; }
.program-result { padding-top: .75rem; border-top: 1px solid var(--border); min-width: 0; }
.program-result strong { display: block; }
.program-alert, .program-saved { margin: .5rem 0 0; overflow-wrap: anywhere; }
.program-alert { color: var(--destructive); }
.program-saved { color: var(--success, #39ba80); }
</style>
