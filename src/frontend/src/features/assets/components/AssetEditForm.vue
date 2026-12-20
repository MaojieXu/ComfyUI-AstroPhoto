<script setup lang="ts">
import FormLayout from '@/shared/components/FormLayout.vue'
import FormActions from '@/shared/components/FormActions.vue'
import AssetCalibrationField from './AssetCalibrationField.vue'
import AssetCaptureNumber from './AssetCaptureNumber.vue'
import { useId } from 'vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { useI18n } from 'vue-i18n'
import { Button, Input, SingleSelect, Textarea } from '@/shared/ui'
import AssetSummaryRow from './AssetSummaryRow.vue'
import { extraFields } from '../model/captureFields'
import AssetEquipmentFields from './AssetEquipmentFields.vue'
import type { AssetDetail } from '../model/types'
import type { useAssetEdit } from '../composables/useAssetEdit'

defineEmits<{ cancel: [] }>()
defineProps<{ editor: ReturnType<typeof useAssetEdit>; currentDetail: AssetDetail; error?: string }>()
const prefix = useId()
const { t } = useI18n()

function choices(values: readonly string[], prefix: string) {
  return values.map(value => ({ name: value ? t(prefix + value) : t('notSet'), value: value || 'none' }))
}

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
  <form class="asset-form" @submit.prevent="editor.save">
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
      <SettingGroup responsive :title="t('basicInfo')">
        <FormItem :id="prefix + '-name'" v-slot="{ control }" size="text" required :label="t('assetName')">
          <Input v-bind="control" required :maxlength="256" :model-value="String(editor.draft.value.name ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField('name', $event)" />
        </FormItem>
        <p v-if="editor.draft.value.name !== currentDetail.name" class="text-muted-foreground">{{ t('assetTitleHint') }}</p>
        <FormItem v-for="field in [
          { key: 'frame_type', label: 'frameType', options: choices(['','light','dark','dark_flat','flat','bias','unknown'], 'frame_') },
          { key: 'role', label: 'assetRole', options: choices(currentDetail.media_type === 'image' ? ['capture','master','intermediate','result','unknown'] : ['capture','intermediate','result','unknown'], 'role_') },
        ]" :key="field.key" :id="prefix + field.key" v-slot="{ control }" :label="t(field.label)" :tooltip="t('help_' + field.label)">
          <SingleSelect v-bind="control" size="lg" :accessible-label="t(field.label)" :model-value="String(editor.draft.value[field.key] || 'none')" :disabled="editor.saving.value" :options="field.options" @update:model-value="value => editor.setField(field.key, value === 'none' ? '' : value)" />
        </FormItem>
        <AssetCalibrationField :disabled="editor.saving.value" :model-value="String(editor.draft.value.is_calibrated)"
          @update:model-value="editor.setField('is_calibrated', $event)" />
      </SettingGroup>
      <SettingGroup responsive :title="t('assetCapture')">
        <FormItem :id="prefix + '-target'" v-slot="{ control }" size="text" :label="t('target')">
          <Input v-bind="control" :model-value="String(editor.draft.value.target ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField('target', $event)" />
        </FormItem>
        <AssetCaptureNumber field="exposure" :model-value="String(editor.draft.value.exposure_s ?? '')"
          :disabled="editor.saving.value" @update:model-value="editor.setField('exposure_s', $event)" />
        <FormItem :id="prefix + '-date'" v-slot="{ control }" size="date" :label="t('capturedAt')">
          <Input v-bind="control" type="datetime-local" step="any" :model-value="localDate(String(editor.draft.value.captured_at ?? ''))" :disabled="editor.saving.value" @update:model-value="editor.setField('captured_at', toOffset(String($event)) ?? '')" />
        </FormItem>
      </SettingGroup>
      <details>
        <AssetSummaryRow>{{ t('assetAdvancedCapture') }}</AssetSummaryRow>
        <SettingGroup responsive>
          <AssetCaptureNumber v-for="[key, field] in extraFields" :key="key" :field
            :model-value="String(editor.draft.value[key] ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField(key, $event)" />
        </SettingGroup>
      </details>
      <AssetEquipmentFields :editor="editor.equipment" :disabled="editor.saving.value" />
      <FormItem :id="prefix + '-notes'" v-slot="{ control }" size="notes" :label="t('assetNotes')">
        <Textarea v-bind="control" :model-value="String(editor.draft.value.notes ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField('notes', $event)" />
      </FormItem>
      <p v-if="error" role="alert">{{ error }} <RequestReference :error="editor.saveError.value" /></p>
      <FormActions :cancel-label="t('cancel')" :cancel-disabled="editor.saving.value" @cancel="$emit('cancel')">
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
