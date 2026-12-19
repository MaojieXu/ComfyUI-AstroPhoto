<script setup lang="ts">
import AssetSummaryRow from './AssetSummaryRow.vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Input, SingleSelect, Textarea } from '@/shared/ui'
import type { AssetImportFlow } from '../composables/useAssetImport'
import type { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'

const props = defineProps<{
  flow: AssetImportFlow
  equipmentOptions: ReturnType<typeof useAssetEquipmentOptions>
  plannedAssetCount: number
  checking: boolean
  combining: boolean
}>()
const flow = computed(() => props.flow)
const { t } = useI18n({ useScope: 'global' })
const { t: label } = useI18n({ useScope: 'parent' })

const frames = ['light', 'dark', 'dark_flat', 'flat', 'bias', 'unknown']
const roles = computed(() => ['capture', ...(flow.value.mediaType === 'image' ? ['master'] : []), 'intermediate', 'result', 'unknown'])
const captureFields = [
  ['gain', 'gain'], ['offset', 'offset'], ['iso', 'iso'], ['temperature', 'temperature'],
  ['bin', 'bin'], ['focalLength', 'focalLength'], ['fNumber', 'fNumber'],
] as const
const equipment = computed(() => props.equipmentOptions.equipment.value.phase === 'ready'
  ? props.equipmentOptions.equipment.value.data : undefined)
const setups = computed(() => props.equipmentOptions.setups.value.phase === 'ready' ? props.equipmentOptions.setups.value.data : [])
const selectedSetup = computed(() => setups.value.find(item => item.id === flow.value.equipmentSetupId))
const availableFilters = computed(() => (equipment.value?.filters ?? []).filter(item =>
  !selectedSetup.value || selectedSetup.value.summary.filters.includes(item.name)))
const equipmentFields = computed(() => [
  ['equipmentSetupId', 'equipmentSetup', setups.value],
  ['cameraId', 'camera', equipment.value?.cameras ?? []],
  ['primaryOpticsId', 'primaryOptics', equipment.value?.optics ?? []],
  ['filterId', 'filter', availableFilters.value],
] as const)
const calibrationSelection = computed({
  get: () => flow.value.isCalibrated === undefined ? 'none' : flow.value.isCalibrated === null
    ? 'undeclared' : flow.value.isCalibrated ? 'calibrated' : 'uncalibrated',
  set: (value: string | number | undefined) => {
    flow.value.isCalibrated = value === 'calibrated' ? true : value === 'uncalibrated' ? false : value === 'undeclared' ? null : undefined
  },
})

function choices(values: readonly string[], prefix: string) {
  return values.map(value => ({ value, name: t(prefix + value) }))
}
function equipmentChoices(items: { id: number; name: string; product_name?: string; status: string }[]) {
  return [{ value: 'none', name: t('notSet') }, ...items.map(item => ({
    value: item.id,
    name: [item.name, item.product_name, item.status === 'inactive' ? t('inactive') : ''].filter(Boolean).join(' · '),
  }))]
}
function setEquipmentId(field: typeof equipmentFields.value[number][0], value: unknown) {
  flow.value[field] = typeof value === 'number' ? value : undefined
  if (field === 'equipmentSetupId' && flow.value.equipmentSetupId) {
    flow.value.cameraId = undefined
    flow.value.primaryOpticsId = undefined
    if (equipment.value && !availableFilters.value.some(item => item.id === flow.value.filterId)) flow.value.filterId = undefined
  }
}
</script>

<template>
  <fieldset class="asset-import-fields" :disabled="flow.busy || flow.pendingCommit || checking">
    <label v-if="flow.mediaType === 'sequence'">
      {{ t(combining ? 'assetSequenceName' : 'assetName') }}
      <Input v-model="flow.name" :placeholder="flow.activeItems[0]?.asset_name || t('optionalSequenceName')" />
    </label>
    <template v-else>
      <label v-for="item in flow.activeItems" :key="item.source_index">
        {{ t('assetName') }} · {{ item.name }}
        <Input :model-value="flow.itemNames[item.source_index] ?? ''" :placeholder="item.asset_name"
          @update:model-value="flow.setItemName(item.source_index, $event)" />
      </label>
    </template>
    <p v-if="plannedAssetCount > 1" class="hint">{{ label('shared', { count: plannedAssetCount }) }}</p>
    <label>
      {{ t('frameType') }}
      <SingleSelect :accessible-label="t('frameType')" :model-value="flow.frameType || 'none'"
        :options="[{ value: 'none', name: t('notDeclared') }, ...choices(frames, 'frame_')]"
        @update:model-value="flow.frameType = frames.find(item => item === $event)" />
    </label>
    <label>
      {{ t('assetRole') }}
      <SingleSelect :accessible-label="t('assetRole')" :model-value="flow.role" :options="choices(roles, 'role_')"
        @update:model-value="flow.role = roles.find(item => item === $event) ?? flow.role" />
    </label>
    <label>
      {{ t('calibrationState') }}
      <SingleSelect v-model="calibrationSelection" :accessible-label="t('calibrationState')"
        :options="[{ value: 'none', name: t('notSet') }, ...choices(['calibrated', 'uncalibrated', 'undeclared'], 'calibration_')]" />
    </label>
    <label v-if="flow.mediaType !== 'video'">
      {{ t('exposureSeconds') }}
      <Input :model-value="flow.exposure" type="number" min="0" step="any" @update:model-value="flow.exposure = String($event ?? '')" />
    </label>
    <details>
      <AssetSummaryRow>{{ t('optionalCaptureAndEquipment') }}</AssetSummaryRow>
      <div class="asset-import-fields">
        <label>{{ t('assetNotes') }}<Textarea v-model="flow.notes" rows="2" /></label>
        <label>{{ t('target') }}<Input v-model="flow.targetName" /></label>
        <label>{{ t('capturedAt') }}<Input v-model="flow.capturedAt" type="datetime-local" step="1" /></label>
        <label v-for="[field, key] in captureFields" :key="field">
          {{ t(key) }}
          <Input type="number" :step="field === 'iso' || field === 'bin' ? 1 : 'any'"
            :min="field === 'iso' || field === 'bin' ? 1 : field === 'focalLength' || field === 'fNumber' ? 0 : undefined"
            :model-value="flow[field]" @update:model-value="flow[field] = String($event ?? '')" />
        </label>
        <label v-for="[field, key, items] in equipmentFields" :key="field">
          {{ t(key) }}
          <SingleSelect :accessible-label="t(key)" :model-value="flow[field] ?? 'none'" :options="equipmentChoices(items)"
            :disabled="!!flow.equipmentSetupId && (field === 'cameraId' || field === 'primaryOpticsId')"
            @update:model-value="setEquipmentId(field, $event)" />
        </label>
        <label class="check-row"><input v-model="flow.historical" type="checkbox">{{ t('historicalImport') }}</label>
      </div>
    </details>
  </fieldset>
</template>

<style scoped>
fieldset { border: none; margin: 0; padding: 0; min-width: 0; }
.asset-import-fields { display: grid; gap: 0.75rem; grid-template-columns: minmax(0, 1fr); }
.asset-import-fields label { display: grid; gap: 0.25rem; min-width: 0; }
.asset-import-fields input { max-width: 100%; }
.check-row { display: flex !important; align-items: center; gap: 0.375rem; }
.hint { color: var(--muted-foreground); font-size: var(--text-xs, 0.75rem); }
</style>
