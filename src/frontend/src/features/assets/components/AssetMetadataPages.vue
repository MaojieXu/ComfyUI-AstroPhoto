<script setup lang="ts">
import { onBeforeUnmount, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import ResourceNavigationRow from '@/shared/components/ResourceNavigationRow.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import FormActions from '@/shared/components/FormActions.vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Input, Textarea } from '@/shared/ui'
import AssetCaptureNumber from './AssetCaptureNumber.vue'
import { extraFields } from '../model/captureFields'

type CaptureDraft = Record<typeof extraFields[number][1] | 'targetName' | 'capturedAt' | 'exposure', string>
type MetadataPage = 'capture' | 'equipment' | 'notes'
const props = defineProps<{
  capture: CaptureDraft
  notes: string
  equipmentSummary: string
  isVideo?: boolean
  disabled?: boolean
}>()
const emit = defineEmits<{
  saveCapture: [captureFields: CaptureDraft]
  saveNotes: [notes: string]
  openEquipment: []
  finishEquipment: [isAccepted: boolean]
}>()
const isEditingMetadata = defineModel<boolean>('editing', { default: false })
const { t } = useI18n()
const fieldPrefix = useId()
const metadataPage = ref<MetadataPage>()
const captureFields = ref<CaptureDraft>({ ...props.capture })
const notesDraft = ref('')
onBeforeUnmount(() => { if (isEditingMetadata.value) isEditingMetadata.value = false })
const pageTitles = { capture: 'assetCapture', equipment: 'assetDeviceFilter', notes: 'assetNotes' } as const

function openMetadataPage(pageName: MetadataPage) {
  if (props.disabled) return
  if (pageName === 'capture') captureFields.value = { ...props.capture }
  if (pageName === 'notes') notesDraft.value = props.notes
  if (pageName === 'equipment') emit('openEquipment')
  metadataPage.value = pageName
  isEditingMetadata.value = true
}
function preventInputSubmit(event: KeyboardEvent) {
  if (event.target instanceof HTMLInputElement) event.preventDefault()
}
function finishMetadataPage(isAccepted: boolean) {
  if (isAccepted && props.disabled) return
  if (metadataPage.value === 'equipment') emit('finishEquipment', isAccepted)
  if (isAccepted && metadataPage.value === 'capture') emit('saveCapture', captureFields.value)
  if (isAccepted && metadataPage.value === 'notes') emit('saveNotes', notesDraft.value)
  metadataPage.value = undefined
  isEditingMetadata.value = false
}
</script>

<template>
  <nav v-if="!metadataPage" class="metadata-links" :aria-label="t('basicInfo')">
    <ResourceNavigationRow :title="t('assetCapture')" :disabled
      :description="[capture.targetName, !isVideo && capture.exposure && capture.exposure + ' s', capture.gain && t('gain') + ' ' + capture.gain, capture.capturedAt.replace('T', ' ')].filter(Boolean).join(' · ') || (extraFields.some(([, captureKey]) => capture[captureKey]) ? t('captureProvided') : t('notSet'))"
      @click="openMetadataPage('capture')" />
    <ResourceNavigationRow :title="t('assetDeviceFilter')" :disabled :description="equipmentSummary || t('notSet')" @click="openMetadataPage('equipment')" />
    <ResourceNavigationRow :title="t('assetNotes')" :disabled :description="notes.trim() || t('notSet')" @click="openMetadataPage('notes')" />
  </nav>
  <section v-else class="metadata-page" @keydown.esc.stop="!$event.defaultPrevented && finishMetadataPage(false)" @keydown.enter="preventInputSubmit">
    <ResourceDetailHeader :title="t(pageTitles[metadataPage])" @back="finishMetadataPage(false)" />
    <template v-if="metadataPage === 'capture'">
      <SettingGroup>
        <FormItem :id="fieldPrefix + '-target'" v-slot="{ control: targetControl }" size="wide" :label="t('target')">
          <Input v-bind="targetControl" v-model="captureFields.targetName" />
        </FormItem>
        <AssetCaptureNumber v-if="!isVideo" v-model="captureFields.exposure" field="exposureSeconds" />
        <FormItem :id="fieldPrefix + '-time'" v-slot="{ control: timeControl }" size="date" :label="t('capturedAt')">
          <Input v-bind="timeControl" v-model="captureFields.capturedAt" type="datetime-local" step="any" />
        </FormItem>
      </SettingGroup>
      <SettingGroup :title="t('captureCamera')">
        <AssetCaptureNumber v-for="[, captureKey] in extraFields.slice(0, 5)" :key="captureKey" v-model="captureFields[captureKey]" :field="captureKey" />
      </SettingGroup>
      <SettingGroup :title="t('captureOptics')">
        <AssetCaptureNumber v-for="[, opticsKey] in extraFields.slice(5)" :key="opticsKey" v-model="captureFields[opticsKey]" :field="opticsKey" />
      </SettingGroup>
    </template>
    <slot v-else-if="metadataPage === 'equipment'" />
    <Textarea v-else v-model="notesDraft" :aria-label="t('assetNotes')" rows="6" />
    <FormActions :cancel-label="t('cancel')" @cancel="finishMetadataPage(false)">
      <Button type="button" :disabled @click="finishMetadataPage(true)">{{ t('finishMetadata') }}</Button>
    </FormActions>
  </section>
</template>

<style scoped>
.metadata-links { border-top: 1px solid var(--border); margin-top: .75rem; padding-block: .5rem; }
.metadata-links :deep(small) { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.metadata-page { min-width: 0; }
.metadata-page :deep(.item) { max-width: none; }
</style>
