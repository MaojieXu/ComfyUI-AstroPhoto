<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Button, Input, SingleSelect, Textarea, ToggleGroup, ToggleGroupItem, NumberField, NumberFieldInput, NumberFieldDecrement, NumberFieldIncrement } from '@/shared/ui'
import AssetSummaryRow from './AssetSummaryRow.vue'
import { extraFields } from '../model/captureFields'
import AssetEquipmentFields from './AssetEquipmentFields.vue'
import type { AssetDetail } from '../model/types'
import type { useAssetEdit } from '../composables/useAssetEdit'

defineEmits<{ cancel: [] }>()
defineProps<{ editor: ReturnType<typeof useAssetEdit>; currentDetail: AssetDetail; error?: string }>()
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
    <label>{{ t('assetName') }}<Input required :maxlength="256" :model-value="String(editor.draft.value.name ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField('name', $event)" /></label>
    <p v-if="editor.draft.value.name !== currentDetail.name" class="text-muted-foreground">{{ t('assetTitleHint') }}</p>
    <div class="asset-pair">
      <label v-for="field in [
        { key: 'frame_type', label: 'frameType', options: choices(['','light','dark','dark_flat','flat','bias','unknown'], 'frame_') },
        { key: 'role', label: 'assetRole', options: choices(currentDetail.media_type === 'image' ? ['capture','master','intermediate','result','unknown'] : ['capture','intermediate','result','unknown'], 'role_') },
      ]" :key="field.key">{{ t(field.label) }}
        <SingleSelect size="lg" :accessible-label="t(field.label)" :model-value="String(editor.draft.value[field.key] || 'none')" :disabled="editor.saving.value" :options="field.options" @update:model-value="value => editor.setField(field.key, value === 'none' ? '' : value)" />
      </label>
    </div>
    <fieldset class="calibration">
      <legend>{{ t('calibrationState') }}</legend>
      <ToggleGroup type="single" :allow-empty="false" :disabled="editor.saving.value" :aria-label="t('calibrationState')"
        :model-value="String(editor.draft.value.is_calibrated)" @update:model-value="editor.setField('is_calibrated', $event)">
        <ToggleGroupItem v-for="state in ['undeclared','uncalibrated','calibrated']" :key="state" :value="state">{{ t('calibration_' + state) }}</ToggleGroupItem>
      </ToggleGroup>
    </fieldset>
    <label>{{ t('target') }}<Input :model-value="String(editor.draft.value.target ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField('target', $event)" /></label>
    <div class="asset-pair">
      <label>{{ t('capturedAt') }}<Input type="datetime-local" step="any" :model-value="localDate(String(editor.draft.value.captured_at ?? ''))" :disabled="editor.saving.value" @update:model-value="editor.setField('captured_at', toOffset(String($event)) ?? '')" /></label>
      <div class="exposure">
        <span>{{ t('exposure') }}</span>
        <NumberField :model-value="editor.draft.value.exposure_s == null || editor.draft.value.exposure_s === '' ? NaN : Number(editor.draft.value.exposure_s)"
          :disabled="editor.saving.value" :min="0" :step="1" :step-snapping="false" :format-options="{ maximumFractionDigits: 12, useGrouping: false }"
          @update:model-value="value => editor.setField('exposure_s', Number.isFinite(value) ? value : '')">
          <NumberFieldDecrement :aria-label="t('decrease', { field: t('exposure') })" />
          <NumberFieldInput :aria-label="t('exposure')" />
          <NumberFieldIncrement :aria-label="t('increase', { field: t('exposure') })" />
        </NumberField>
      </div>
    </div>
    <details>
      <AssetSummaryRow>{{ t('assetAdvancedCapture') }}</AssetSummaryRow>
      <div class="asset-pair">
        <label v-for="[key, label] in extraFields" :key="key">{{ t(label) }}
          <Input type="number" :step="key === 'bin' || key === 'iso' ? '1' : 'any'" :model-value="String(editor.draft.value[key] ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField(key, $event)" />
        </label>
      </div>
    </details>
    <AssetEquipmentFields :editor="editor.equipment" :disabled="editor.saving.value" />
    <label>{{ t('assetNotes') }}<Textarea :model-value="String(editor.draft.value.notes ?? '')" :disabled="editor.saving.value" @update:model-value="editor.setField('notes', $event)" /></label>
    <p v-if="error" role="alert">{{ error }}</p>
    <div class="asset-form-actions">
      <Button type="button" variant="secondary" :disabled="editor.saving.value" @click="$emit('cancel')">{{ t('cancel') }}</Button>
      <Button type="submit" :disabled="!editor.canSave.value || !String(editor.draft.value.name ?? '').trim()">{{ editor.saving.value ? t('saving') : t('save') }}</Button>
    </div>
  </form>
</template>

<style scoped>
.latest { overflow-wrap: anywhere; padding-block: .5rem; }
.latest p { margin-block: .25rem; }
.asset-form { display: grid; grid-template-columns: minmax(0, 1fr); gap: .75rem; padding: .75rem .25rem; }
.asset-form label { display: grid; gap: .25rem; color: var(--muted-foreground); }
.asset-form > *, .asset-form label > * { min-width: 0; max-width: 100%; }
.asset-form-actions { position: sticky; bottom: 0; z-index: 1; padding-block: .5rem; background: var(--background); flex-wrap: wrap; }

.asset-form-actions { display: flex; justify-content: flex-end; gap: .5rem; }
.asset-pair { display: grid; gap: .75rem; grid-template-columns: minmax(0,1fr); }
.asset-pair > *, .exposure :deep(input) { min-width: 0; }
.exposure { display: grid; gap: .25rem; grid-template-columns: minmax(0,1fr); }
.exposure > span, .calibration legend { color: var(--muted-foreground); }
.calibration > div { display: flex; flex-wrap: wrap; background: var(--secondary); border-radius: .5rem; padding: .125rem; margin-top: .25rem; }
.calibration :deep(button) { flex: 1; min-width: 0; padding: .35rem; white-space: normal; height: auto; overflow-wrap: anywhere; }
@container (min-width: 30rem) { .asset-pair { grid-template-columns: repeat(2,minmax(0,1fr)); } }
</style>
