<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ArchiveStatusResponse } from '@/api/storage/archives'
import { createStorageService } from '@/api/storage/storageService'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import RequestReference from '@/runtime/components/RequestReference.vue'
import FormItem from '@/shared/components/FormItem.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { formatStorageCapacity } from '@/shared/storageCapacity'
import { Button, NumberField, NumberFieldInput, Switch } from '@/shared/ui'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; archiveStatus?: ArchiveStatusResponse }>()
const emit = defineEmits<{ openArchive: []; archiveChanged: [archiveSettings: ArchiveStatusResponse] }>()
const { t } = useI18n()
const requestController = new AbortController()
const storageTarget = props.owner.storageTarget()
const storageService = createStorageService(props.owner.client, storageTarget, requestController.signal)
const isArchiveBusy = ref(false)
const archiveFailure = shallowRef<unknown>()
const automaticArchive = ref(false)
const shouldWaitForIdle = ref(true)
const idleDays = ref(30)
const registeredBytes = computed(() => props.archiveStatus ? props.archiveStatus.fast_bytes + props.archiveStatus.archive_bytes : 0)
const savedBytes = computed(() => (props.archiveStatus?.pixel_bytes ?? 0) - registeredBytes.value)
const isPolicyChanged = computed(() => props.archiveStatus && (automaticArchive.value !== props.archiveStatus.automatic
  || shouldWaitForIdle.value !== props.archiveStatus.idle_only || idleDays.value !== props.archiveStatus.idle_days))
const canSave = computed(() => !isArchiveBusy.value && isPolicyChanged.value && Number.isSafeInteger(idleDays.value) && idleDays.value >= 1 && idleDays.value <= 365000)

async function saveArchivePolicy() {
  if (!canSave.value || !props.archiveStatus || props.owner.availableStorageTarget('storage_management') !== storageTarget) return
  archiveFailure.value = undefined
  isArchiveBusy.value = true
  try {
    const updatedArchiveStatus = await storageService.saveArchivePolicy({
      expected_version: props.archiveStatus.version, idle_only: shouldWaitForIdle.value,
      idle_days: idleDays.value, automatic: automaticArchive.value,
    })
    if (requestController.signal.aborted || props.owner.availableStorageTarget('storage_management') !== storageTarget) return
    emit('archiveChanged', updatedArchiveStatus)
  } catch (archiveSaveError) {
    if (!requestController.signal.aborted) archiveFailure.value = archiveSaveError
  } finally {
    isArchiveBusy.value = false
  }
}
watch(() => props.archiveStatus, archiveSettings => {
  if (!archiveSettings) return
  automaticArchive.value = archiveSettings.automatic
  shouldWaitForIdle.value = archiveSettings.idle_only
  idleDays.value = archiveSettings.idle_days
}, { immediate: true })
defineExpose({ isPolicyChanged, isArchiveBusy })
onUnmounted(() => requestController.abort())
</script>

<template>
  <InlineFeedback v-if="archiveFailure" severity="error" :message="t('storageConflict')"><RequestReference :error="archiveFailure" /></InlineFeedback>
  <FormLayout v-if="archiveStatus">
    <SettingGroup v-if="archiveStatus.frames" :title="t('archiveStatistics')">
      <div v-if="!archiveStatus.unknown_frames && archiveStatus.pixel_bytes" class="ap-line">
        {{ t('archiveOriginal') }}<output>{{ formatStorageCapacity(archiveStatus.pixel_bytes) }}</output>
      </div>
      <div class="ap-line">{{ t('archiveStored') }}<output>{{ formatStorageCapacity(registeredBytes) }}</output></div>
      <div v-if="!archiveStatus.unknown_frames && archiveStatus.pixel_bytes" class="ap-line">
        {{ t(savedBytes >= 0 ? 'archiveSaved' : 'archiveGrew') }}<output>{{ formatStorageCapacity(Math.abs(savedBytes)) }}</output>
      </div>
      <small v-if="archiveStatus.unknown_frames">{{ t('archiveUnknown', { count: archiveStatus.unknown_frames }) }}</small>
      <small v-if="archiveStatus.cleanup_pending">{{ t('archivePending') }}</small>
    </SettingGroup>
    <SettingGroup :title="t('archiveImport')">
      <FormItem id="fast-codec" v-slot="{ control: importOutput }" size="compact" :label="t('archiveCodec')" :tooltip="t('archiveFastHelp', { codec: archiveStatus.codec.toUpperCase() })">
        <output v-bind="importOutput">{{ t('archiveFastLossless') }}</output>
      </FormItem>
    </SettingGroup>
    <SettingGroup :title="t('archiveLongTerm')">
      <FormItem id="archive-codec" v-slot="{ control: archiveOutput }" size="compact" :label="t('archiveCodec')"
        :tooltip="t('archiveCodecHelp', { codec: archiveStatus.archive_codec === 'pco' ? 'Pco' : archiveStatus.archive_codec, level: archiveStatus.archive_level })">
        <output v-bind="archiveOutput">{{ t('archiveHighLossless') }}</output>
      </FormItem>
      <p v-if="!archiveStatus.available" role="alert">{{ t('archiveUnavailable') }}</p>
      <FormItem id="archive-automatic" v-slot="{ control: automaticToggle }" size="compact" :label="t('archiveAutomatic')" :tooltip="t('archiveAutomaticHelp')">
        <Switch v-bind="automaticToggle" v-model="automaticArchive" :disabled="isArchiveBusy || (!archiveStatus.available && !automaticArchive)" />
      </FormItem>
      <template v-if="automaticArchive">
        <FormItem id="archive-days" v-slot="{ control: daysControl }" :label="t('archiveDays')" :tooltip="t('archiveDaysHelp')">
          <NumberField v-model="idleDays" :min="1" :max="365000" :disabled="isArchiveBusy"><NumberFieldInput v-bind="daysControl" /></NumberField>
        </FormItem>
        <FormItem id="archive-idle" v-slot="{ control: idleToggle }" size="compact" :label="t('archiveIdle')" :tooltip="t('archiveIdleHelp')">
          <Switch v-bind="idleToggle" v-model="shouldWaitForIdle" :disabled="isArchiveBusy" />
        </FormItem>
      </template>
      <Button v-if="isPolicyChanged" variant="secondary" :disabled="!canSave" @click="saveArchivePolicy">{{ t('save') }}</Button>
    </SettingGroup>
    <Button v-if="archiveStatus.fast_bytes" :disabled="!archiveStatus.available || isArchiveBusy" @click="$emit('openArchive')">{{ t('archiveNow') }}</Button>
  </FormLayout>
</template>
