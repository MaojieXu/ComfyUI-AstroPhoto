<script setup lang="ts">
import DisclosureRow from '@/shared/components/DisclosureRow.vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import AssetCalibrationField from './AssetCalibrationField.vue'
import AssetMetadataPages from './AssetMetadataPages.vue'
import EquipmentSelectionMode from './EquipmentSelectionMode.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import AssetHistorySwitch from './AssetHistorySwitch.vue'
import { Button, Input, SingleSelect } from '@/shared/ui'
import type { AssetImportFlow } from '../composables/useAssetImport'
import type { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'
import type { EquipmentOption } from '../services/assetEquipmentOptions'

const props = defineProps<{
  flow: Pick<AssetImportFlow, 'busy' | 'pendingCommit' | 'mediaType' | 'name' | 'activeItems' | 'itemNames' | 'setItemName'
    | 'frameType' | 'role' | 'targetName' | 'notes' | 'capturedAt' | 'exposure' | 'gain' | 'offset' | 'iso' | 'temperature'
    | 'bin' | 'focalLength' | 'fNumber' | 'equipmentSetupId' | 'cameraId' | 'primaryOpticsId' | 'filterId' | 'isCalibrated' | 'isHistoricalCapture'>
  equipmentOptions: ReturnType<typeof useAssetEquipmentOptions>
  plannedAssetCount: number
  checking: boolean
  nodeRoles?: readonly string[]
}>()
const flow = computed(() => props.flow)
const sequenceUnits = computed(() => [...new Map(flow.value.activeItems.map(item => [item.unit_index, item])).values()])
const emit = defineEmits<{ requestEquipment: [] }>()
const isEditingMetadata = defineModel<boolean>('editing', { default: false })
const captureValues = computed(() => {
  const { targetName, capturedAt, exposure, gain, offset, iso, temperature, bin, focalLength, fNumber } = props.flow
  return { targetName, capturedAt, exposure, gain, offset, iso, temperature, bin, focalLength, fNumber }
})
function readEquipmentSelection() {
  const { equipmentSetupId, cameraId, primaryOpticsId, filterId, isHistoricalCapture } = props.flow
  return { equipmentSetupId, cameraId, primaryOpticsId, filterId, isHistoricalCapture }
}
const equipmentDraft = ref(readEquipmentSelection())
const isSetupMode = ref(false)
function startEquipmentSelection() {
  equipmentDraft.value = readEquipmentSelection()
  isSetupMode.value = !!equipmentDraft.value.equipmentSetupId
  emit('requestEquipment')
}
function changeEquipmentMode(isSetupSelected: boolean) {
  isSetupMode.value = isSetupSelected
  if (!isSetupSelected) equipmentDraft.value.equipmentSetupId = undefined
}
const { t } = useI18n({ useScope: 'global' })
const prefix = useId()
const nameLimit = ref(20)

const frames = ['light', 'dark', 'flat', 'bias', 'dark_flat', 'unknown']
const roles = computed(() => props.nodeRoles ??
  ['capture', ...(flow.value.mediaType === 'image' ? ['master'] : []), 'intermediate', 'result', 'unknown'])
const equipment = computed(() => props.equipmentOptions.equipment.value.phase === 'ready'
  ? props.equipmentOptions.equipment.value.data : undefined)
const setups = computed(() => props.equipmentOptions.setups.value.phase === 'ready' ? props.equipmentOptions.setups.value.data : [])
const selectedSetup = computed(() => setups.value.find(setup => setup.id === equipmentDraft.value.equipmentSetupId))
const availableFilters = computed(() => (equipment.value?.filters ?? []).filter(filter =>
  !selectedSetup.value || selectedSetup.value.summary.filters.includes(filter.name)))
const equipmentFields = computed(() => [
  ['equipmentSetupId', 'equipmentSetup', setups.value],
  ['cameraId', 'camera', equipment.value?.cameras ?? []],
  ['primaryOpticsId', 'primaryOptics', equipment.value?.optics ?? []],
  ['filterId', 'filter', availableFilters.value],
] as const)
const equipmentUnavailable = computed(() => [props.equipmentOptions.equipment.value, props.equipmentOptions.setups.value]
  .some(readState => readState.phase === 'failed' || readState.phase === 'unavailable'))
const selectedEquipmentSummary = computed(() => equipmentFields.value.flatMap(([equipmentKey, labelKey, equipmentChoices]) => {
  const selectedId = flow.value[equipmentKey]
  return selectedId ? [equipmentChoices.find(choice => choice.id === selectedId)?.name ?? t(labelKey) + ' #' + selectedId] : []
}).join(' · '))
const calibrationSelection = computed({
  get: () => flow.value.isCalibrated === undefined ? 'none' : flow.value.isCalibrated === null
    ? 'undeclared' : flow.value.isCalibrated ? 'calibrated' : 'uncalibrated',
  set: (calibrationState: string | number | undefined) => {
    flow.value.isCalibrated = calibrationState === 'calibrated' ? true : calibrationState === 'uncalibrated' ? false : calibrationState === 'undeclared' ? null : undefined
  },
})

function createTranslatedChoices(choiceValues: readonly string[], prefix: string) {
  return choiceValues.map(choiceValue => ({ value: choiceValue, name: t(prefix + choiceValue) }))
}
function createEquipmentChoices(equipmentOptions: (Pick<EquipmentOption, 'id' | 'name' | 'status'> & Partial<Pick<EquipmentOption, 'product_name'>>)[], selectedId?: number) {
  return [{ value: 'none', name: t('notSet') }, ...equipmentOptions
    .filter(choice => equipmentDraft.value.isHistoricalCapture || choice.status !== 'inactive' || choice.id === selectedId)
    .map(equipmentOption => ({
    value: equipmentOption.id,
    name: [equipmentOption.name, equipmentOption.product_name, equipmentOption.status === 'inactive' ? t('inactive') : ''].filter(Boolean).join(' · '),
  }))]
}
function setEquipmentId(equipmentField: typeof equipmentFields.value[number][0], selectedId: unknown) {
  equipmentDraft.value[equipmentField] = typeof selectedId === 'number' ? selectedId : undefined
  if (equipmentField === 'equipmentSetupId' && equipmentDraft.value.equipmentSetupId) {
    equipmentDraft.value.cameraId = undefined
    equipmentDraft.value.primaryOpticsId = undefined
    if (equipment.value && !availableFilters.value.some(filter => filter.id === equipmentDraft.value.filterId)) equipmentDraft.value.filterId = undefined
  }
}
</script>

<template>
  <fieldset class="fields" :disabled="flow.busy || flow.pendingCommit || checking" :inert="flow.busy">
    <FormLayout>
      <SettingGroup v-if="!isEditingMetadata">
        <template v-if="flow.mediaType === 'sequence' && sequenceUnits.length > 1 && !nodeRoles">
          <FormItem size="wide" v-for="(sequenceUnit, sequenceIndex) in sequenceUnits" :key="sequenceUnit.unit_index"
            :id="prefix + '-sequence-' + sequenceUnit.unit_index" v-slot="{ control: nameControl }"
            :label="t('assetSequenceName')">
            <Input v-bind="nameControl" :maxlength="256"
              :model-value="sequenceIndex === 0 ? flow.name : flow.itemNames[sequenceUnit.unit_index] ?? ''"
              :placeholder="sequenceUnit.asset_name"
              @update:model-value="sequenceIndex === 0 ? flow.name = String($event ?? '') : flow.setItemName(sequenceUnit.unit_index, $event)" />
          </FormItem>
        </template>
        <FormItem size="wide" v-else-if="nodeRoles || flow.mediaType === 'sequence'" :id="prefix + '-name'" v-slot="{ control: nameControl }"
          :required="!!nodeRoles" :label="t(flow.mediaType === 'sequence' ? 'assetSequenceName' : 'assetName')">
          <Input v-bind="nameControl" v-model="flow.name" :maxlength="256" :placeholder="flow.activeItems[0]?.asset_name || t('optionalSequenceName')" />
        </FormItem>
        <FormItem size="wide" v-else-if="flow.activeItems.length === 1" :id="prefix + '-name'" v-slot="{ control: nameControl }" :label="t('assetName')">
          <Input v-bind="nameControl" :maxlength="256" :model-value="flow.itemNames[flow.activeItems[0]!.source_index] ?? ''"
            :placeholder="flow.activeItems[0]!.asset_name" @update:model-value="flow.setItemName(flow.activeItems[0]!.source_index, $event)" />
        </FormItem>
        <details v-else>
          <DisclosureRow :count="plannedAssetCount">{{ t('importRename') }}</DisclosureRow>
          <SettingGroup responsive>
            <FormItem size="wide" v-for="sourceItem in flow.activeItems.slice(0, nameLimit)" :id="prefix + '-item-' + sourceItem.source_index"
              :key="sourceItem.source_index" v-slot="{ control: nameControl }" :label="sourceItem.name">
              <Input v-bind="nameControl" :maxlength="256" :model-value="flow.itemNames[sourceItem.source_index] ?? ''"
                :placeholder="sourceItem.asset_name" @update:model-value="flow.setItemName(sourceItem.source_index, $event)" />
            </FormItem>
            <Button v-if="nameLimit < flow.activeItems.length" variant="secondary" @click="nameLimit += 20">{{ t('loadMore') }}</Button>
          </SettingGroup>
        </details>
        <small v-if="plannedAssetCount > 1">{{ t('importShared', { count: plannedAssetCount }) }}</small>
        <FormItem :id="prefix + '-role'" v-slot="{ control: roleControl }" :label="t('assetRole')" :tooltip="t('help_assetRole')">
          <SingleSelect v-bind="roleControl" size="lg" :accessible-label="t('assetRole')" :model-value="flow.role" :options="createTranslatedChoices(roles, 'role_')"
            @update:model-value="flow.role = roles.find(item => item === $event) ?? flow.role" />
        </FormItem>
        <FormItem :id="prefix + '-frame'" v-slot="{ control: frameControl }" :label="t('frameType')" :tooltip="t('help_frameType')">
          <SingleSelect v-bind="frameControl" size="lg" :accessible-label="t('frameType')" :model-value="flow.frameType || 'none'"
            :options="[{ value: 'none', name: t('notDeclared') }, ...createTranslatedChoices(frames, 'frame_')]"
            @update:model-value="flow.frameType = frames.find(item => item === $event)" />
        </FormItem>
        <AssetCalibrationField v-model="calibrationSelection" :default-role="flow.role" />
      </SettingGroup>
      <AssetMetadataPages v-model:editing="isEditingMetadata" :capture="captureValues" :notes="flow.notes"
        :equipment-summary="selectedEquipmentSummary" :is-video="flow.mediaType === 'video'"
        @save-capture="Object.assign(flow, $event)" @save-notes="flow.notes = $event"
        @open-equipment="startEquipmentSelection" @finish-equipment="isAccepted => isAccepted && Object.assign(flow, equipmentDraft)">
        <div v-if="equipmentUnavailable" role="alert">
          {{ t('failedList') }}
          <Button type="button" variant="secondary" @click="equipmentOptions.retry()">{{ t('retry') }}</Button>
        </div>
        <p v-else-if="!equipment || equipmentOptions.setups.value.phase !== 'ready'" role="status">{{ t('deviceLoading') }}</p>
        <p v-else-if="!equipmentFields.some(([, , equipmentChoices]) => equipmentChoices.length) && !selectedEquipmentSummary">{{ t('noCaptureEquipment') }}</p>
        <SettingGroup v-else>
          <EquipmentSelectionMode :model-value="isSetupMode" @update:model-value="changeEquipmentMode" />
          <template v-for="[equipmentKey, labelKey, equipmentItems] in equipmentFields" :key="equipmentKey">
            <FormItem v-if="equipmentKey === 'filterId' || (equipmentKey === 'equipmentSetupId') === isSetupMode"
              :id="prefix + equipmentKey" v-slot="{ control: equipmentControl }" :label="t(labelKey)"
              :tooltip="equipmentKey === 'equipmentSetupId' ? t('helpAssetSetup') : undefined">
              <SingleSelect v-bind="equipmentControl" size="lg" :accessible-label="t(labelKey)"
                :model-value="equipmentDraft[equipmentKey] ?? 'none'" :options="createEquipmentChoices(equipmentItems, equipmentDraft[equipmentKey])"
                @update:model-value="setEquipmentId(equipmentKey, $event)" />
            </FormItem>
            <small v-if="equipmentKey === 'equipmentSetupId' && selectedSetup">{{ [selectedSetup.summary.camera, selectedSetup.summary.primary_optics].filter(Boolean).join(' · ') }}</small>
          </template>
          <AssetHistorySwitch v-model="equipmentDraft.isHistoricalCapture" />
        </SettingGroup>
      </AssetMetadataPages>
    </FormLayout>
  </fieldset>
</template>

<style scoped>
.fields { border: 0; margin: 0; min-width: 0; padding: 0; }
small { color: var(--muted-foreground); }
</style>
