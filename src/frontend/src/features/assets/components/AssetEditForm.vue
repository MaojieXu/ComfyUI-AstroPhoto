<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import FormActions from '@/shared/components/FormActions.vue'
import AssetCalibrationField from './AssetCalibrationField.vue'
import AssetMetadataPages from './AssetMetadataPages.vue'
import { computed, ref, useId } from 'vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { useI18n } from 'vue-i18n'
import { Button, Input, SingleSelect } from '@/shared/ui'
import { extraFields } from '../model/captureFields'
import AssetEquipmentFields from './AssetEquipmentFields.vue'
import type { AssetDetail } from '../model/types'
import type { useAssetEdit } from '../composables/useAssetEdit'

defineEmits<{ cancel: [] }>()
const props = defineProps<{ editor: ReturnType<typeof useAssetEdit>; currentDetail: AssetDetail; error?: string }>()
const prefix = useId()
const { t } = useI18n()

function choices(values: readonly string[], prefix: string) {
  return values.map(value => ({ name: value ? t(prefix + value) : t('notSet'), value: value || 'none' }))
}
const isEditingMetadata = defineModel<boolean>('editing', { default: false })
const captureFieldPairs = [...extraFields, ['target', 'targetName'], ['exposure_s', 'exposure']] as const
const captureValues = computed(() => {
  const draft = props.editor.draft.value
  const fields = {} as Record<typeof captureFieldPairs[number][1], string>
  for (const [key, captureKey] of captureFieldPairs) fields[captureKey] = String(draft[key] ?? '')
  return { ...fields, capturedAt: localDate(String(draft.captured_at ?? '')) }
})
function saveCaptureDraft(changes: typeof captureValues.value) {
  const original = captureValues.value
  for (const [key, captureKey] of captureFieldPairs) {
    if (changes[captureKey] !== original[captureKey]) props.editor.setField(key, changes[captureKey])
  }
  if (changes.capturedAt !== original.capturedAt) props.editor.setField('captured_at', toOffset(changes.capturedAt) ?? '')
}
function readEquipmentDraft() {
  const { selection, historical } = props.editor.equipment
  return { selection: { ...selection }, historical }
}
const equipmentEditor = computed(() => props.editor.equipment)
const previousEquipment = ref(readEquipmentDraft())
function openEquipmentEditor() {
  previousEquipment.value = readEquipmentDraft()
  equipmentEditor.value.opened = true
}
function finishEquipmentEditor(isAccepted: boolean) {
  if (!isAccepted) Object.assign(equipmentEditor.value, previousEquipment.value)
}
const equipmentSummary = computed(() => {
  const { selection, devices, setups, dirty } = props.editor.equipment
  if (!dirty && props.currentDetail.equipment_snapshot) return props.currentDetail.equipment_snapshot.members.map(member => member.name).join(' · ')
  const selectedName = (equipmentChoices: { id: number; name: string }[] | undefined, id: number | null) =>
    id ? equipmentChoices?.find(choice => choice.id === id)?.name ?? '#' + id : ''
  const names = selection.equipment_setup_id ? [selectedName(setups, selection.equipment_setup_id)]
    : [selectedName(devices?.cameras, selection.camera_id), selectedName(devices?.optics, selection.primary_optics_id)]
  return [...names, selectedName(devices?.filters, selection.filter_id)].filter(Boolean).join(' · ')
})

function toOffset(value: string) {
  if (!value) return undefined
  const parsed = new Date(value)
  return Number.isFinite(parsed.getTime()) ? parsed.toISOString() : undefined
}

function localDate(value: string) {
  if (!value) return ''
  const date = new Date(value)
  if (!Number.isFinite(date.getTime())) return ''
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 23)
}
</script>

<template>
  <form class="asset-form" @submit.prevent="!isEditingMetadata && editor.save()">
    <FormLayout>
      <div v-if="editor.editIssue.value" role="alert">
        {{ t(editor.editIssue.value) }}
        <Button v-if="editor.editIssue.value === 'draftRestart'" type="button" variant="secondary" @click="editor.resumeEdit">{{ t('continueDraft') }}</Button>
        <template v-else>
          <Button type="button" variant="secondary" :disabled="editor.saving.value" @click="editor.compareLatest">{{ t('compareAsset') }}</Button>
          <section v-if="editor.latest.value" class="latest">
            <strong>{{ t('savedAsset', { version: editor.latest.value.row_version }) }}</strong>
            <p>{{ editor.latest.value.name }} · {{ t('role_' + editor.latest.value.role) }} · {{ t('frame_' + (editor.latest.value.frame_type || 'unknown')) }}</p>
            <p>{{ t('calibration_' + (editor.latest.value.is_calibrated === null ? 'undeclared' : editor.latest.value.is_calibrated ? 'calibrated' : 'uncalibrated')) }}</p>
            <p v-for="[key, label] in [['target', 'target'], ['captured_at','capturedAt'], ['exposure_s','exposure'], ...extraFields] as const" :key="key">
              {{ t(label) }} · {{ editor.latest.value.capture_fields[key] ?? t('notSet') }}
            </p>
            <p>{{ t('devices') }} · {{ editor.latest.value.equipment_snapshot?.members.map(member => member.name).join(' · ') || t('notSet') }}</p>
            <p>{{ t('assetNotes') }} · {{ editor.latest.value.notes || t('notSet') }}</p>
            <Button type="button" variant="secondary" :disabled="editor.saving.value || editor.latest.value.row_version !== currentDetail.row_version" @click="editor.continueEditing">{{ t('applyAssetDraft') }}</Button>
          </section>
        </template>
      </div>
      <SettingGroup v-if="!isEditingMetadata">
        <FormItem :id="prefix + '-name'" v-slot="{ control: nameControl }" size="wide" required :label="t('assetName')">
          <Input v-bind="nameControl" required :maxlength="256" :model-value="String(editor.draft.value.name ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField('name', $event)" />
        </FormItem>
        <p v-if="editor.draft.value.name !== currentDetail.name" class="text-muted-foreground">{{ t('assetTitleHint') }}</p>
        <FormItem v-for="assetField in [
          { key: 'role', label: 'assetRole', options: choices(currentDetail.media_type === 'image' ? ['capture','master','intermediate','result','unknown'] : ['capture','intermediate','result','unknown'], 'role_') },
          { key: 'frame_type', label: 'frameType', options: choices(['','light','dark','dark_flat','flat','bias','unknown'], 'frame_') },
        ]" :key="assetField.key" :id="prefix + assetField.key" v-slot="{ control: selectionControl }" :label="t(assetField.label)" :tooltip="t('help_' + assetField.label)">
          <SingleSelect v-bind="selectionControl" size="lg" :accessible-label="t(assetField.label)" :model-value="String(editor.draft.value[assetField.key] || 'none')" :disabled="editor.saving.value" :options="assetField.options" @update:model-value="value => editor.setField(assetField.key, value === 'none' ? '' : value)" />
        </FormItem>
        <AssetCalibrationField :disabled="editor.saving.value" :model-value="String(editor.draft.value.is_calibrated)"
          @update:model-value="editor.setField('is_calibrated', $event)" />
      </SettingGroup>
      <AssetMetadataPages v-model:editing="isEditingMetadata" :capture="captureValues"
        :notes="String(editor.draft.value.notes ?? '')" :equipment-summary :disabled="editor.saving.value"
        @save-capture="saveCaptureDraft" @save-notes="editor.setField('notes', $event)"
        @open-equipment="openEquipmentEditor" @finish-equipment="finishEquipmentEditor">
        <AssetEquipmentFields :editor="editor.equipment" :disabled="editor.saving.value" />
      </AssetMetadataPages>
      <InlineFeedback v-if="error" severity="error" :message="error"><RequestReference :error="editor.saveError.value" /></InlineFeedback>
      <FormActions v-if="!isEditingMetadata" :cancel-label="t('cancel')" :cancel-disabled="editor.saving.value" @cancel="$emit('cancel')">
        <Button size="md" type="submit" :disabled="!editor.canSave.value || !String(editor.draft.value.name ?? '').trim()">{{ editor.saving.value ? t('saving') : t('save') }}</Button>
      </FormActions>
    </FormLayout>
  </form>
</template>

<style scoped>
.latest { overflow-wrap: anywhere; padding-block: .5rem; }
.latest p { margin-block: .25rem; }
.asset-form { padding: .75rem .25rem; }
</style>
