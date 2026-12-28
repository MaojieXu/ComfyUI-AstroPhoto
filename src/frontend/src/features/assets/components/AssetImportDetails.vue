<script setup lang="ts">
import AssetSummaryRow from './AssetSummaryRow.vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import AssetCalibrationField from './AssetCalibrationField.vue'
import AssetCaptureNumber from './AssetCaptureNumber.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import { extraFields } from '../model/captureFields'
import AssetHistorySwitch from './AssetHistorySwitch.vue'
import { Button, Input, SingleSelect, Textarea } from '@/shared/ui'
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
  isCaptureCollapsed?: boolean
  nodeRoles?: readonly string[]
}>()
const flow = computed(() => props.flow)
const sequenceUnits = computed(() => [...new Map(flow.value.activeItems.map(item => [item.unit_index, item])).values()])
const emit = defineEmits<{ requestEquipment: [] }>()
const mountedGroups = ref({ equipment: false, capture: false, advanced: false })
function openGroup(event: Event, group: keyof typeof mountedGroups.value) {
  if (!(event.currentTarget as HTMLDetailsElement).open || mountedGroups.value[group]) return
  mountedGroups.value[group] = true
  if (group === 'equipment') emit('requestEquipment')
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
const selectedSetup = computed(() => setups.value.find(setup => setup.id === flow.value.equipmentSetupId))
const availableFilters = computed(() => (equipment.value?.filters ?? []).filter(filter =>
  !selectedSetup.value || selectedSetup.value.summary.filters.includes(filter.name)))
const equipmentFields = computed(() => [
  ['equipmentSetupId', 'equipmentSetup', setups.value],
  ['cameraId', 'camera', equipment.value?.cameras ?? []],
  ['primaryOpticsId', 'primaryOptics', equipment.value?.optics ?? []],
  ['filterId', 'filter', availableFilters.value],
] as const)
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
function createEquipmentChoices(equipmentOptions: (Pick<EquipmentOption, 'id' | 'name' | 'status'> & Partial<Pick<EquipmentOption, 'product_name'>>)[]) {
  return [{ value: 'none', name: t('notSet') }, ...equipmentOptions.map(equipmentOption => ({
    value: equipmentOption.id,
    name: [equipmentOption.name, equipmentOption.product_name, equipmentOption.status === 'inactive' ? t('inactive') : ''].filter(Boolean).join(' · '),
  }))]
}
function setEquipmentId(equipmentField: typeof equipmentFields.value[number][0], selectedId: unknown) {
  flow.value[equipmentField] = typeof selectedId === 'number' ? selectedId : undefined
  if (equipmentField === 'equipmentSetupId' && flow.value.equipmentSetupId) {
    flow.value.cameraId = undefined
    flow.value.primaryOpticsId = undefined
    if (equipment.value && !availableFilters.value.some(filter => filter.id === flow.value.filterId)) flow.value.filterId = undefined
  }
}
</script>

<template>
  <fieldset class="fields" :disabled="flow.busy || flow.pendingCommit || checking" :inert="flow.busy">
    <FormLayout>
      <SettingGroup responsive :title="t('basicInfo')">
        <template v-if="flow.mediaType === 'sequence' && sequenceUnits.length > 1 && !nodeRoles">
          <FormItem v-for="(sequenceUnit, sequenceIndex) in sequenceUnits" :key="sequenceUnit.unit_index"
            :id="prefix + '-sequence-' + sequenceUnit.unit_index" v-slot="{ control: nameControl }"
            :label="t('assetSequenceName')">
            <Input v-bind="nameControl" :maxlength="256"
              :model-value="sequenceIndex === 0 ? flow.name : flow.itemNames[sequenceUnit.unit_index] ?? ''"
              :placeholder="sequenceUnit.asset_name"
              @update:model-value="sequenceIndex === 0 ? flow.name = String($event ?? '') : flow.setItemName(sequenceUnit.unit_index, $event)" />
          </FormItem>
        </template>
        <FormItem size="text" v-else-if="nodeRoles || flow.mediaType === 'sequence'" :id="prefix + '-name'" v-slot="{ control: nameControl }"
          :required="!!nodeRoles" :label="t(flow.mediaType === 'sequence' ? 'assetSequenceName' : 'assetName')">
          <Input v-bind="nameControl" v-model="flow.name" :maxlength="256" :placeholder="flow.activeItems[0]?.asset_name || t('optionalSequenceName')" />
        </FormItem>
        <FormItem size="text" v-else-if="flow.activeItems.length === 1" :id="prefix + '-name'" v-slot="{ control: nameControl }" :label="t('assetName')">
          <Input v-bind="nameControl" :maxlength="256" :model-value="flow.itemNames[flow.activeItems[0]!.source_index] ?? ''"
            :placeholder="flow.activeItems[0]!.asset_name" @update:model-value="flow.setItemName(flow.activeItems[0]!.source_index, $event)" />
        </FormItem>
        <details v-else>
          <AssetSummaryRow :count="plannedAssetCount">{{ t('importRename') }}</AssetSummaryRow>
          <SettingGroup responsive>
            <FormItem size="text" v-for="sourceItem in flow.activeItems.slice(0, nameLimit)" :id="prefix + '-item-' + sourceItem.source_index"
              :key="sourceItem.source_index" v-slot="{ control: nameControl }" :label="sourceItem.name">
              <Input v-bind="nameControl" :maxlength="256" :model-value="flow.itemNames[sourceItem.source_index] ?? ''"
                :placeholder="sourceItem.asset_name" @update:model-value="flow.setItemName(sourceItem.source_index, $event)" />
            </FormItem>
            <Button v-if="nameLimit < flow.activeItems.length" variant="secondary" @click="nameLimit += 20">{{ t('loadMore') }}</Button>
          </SettingGroup>
        </details>
        <small v-if="plannedAssetCount > 1">{{ t('importShared', { count: plannedAssetCount }) }}</small>
      </SettingGroup>
      <component :is="isCaptureCollapsed ? 'details' : 'div'">
        <AssetSummaryRow v-if="isCaptureCollapsed">{{ t('assetCapture') }}</AssetSummaryRow>
        <SettingGroup responsive :title="isCaptureCollapsed ? undefined : t('assetCapture')">
          <FormItem :id="prefix + '-frame'" v-slot="{ control: frameControl }" :label="t('frameType')" :tooltip="t('help_frameType')">
            <SingleSelect v-bind="frameControl" size="lg" :accessible-label="t('frameType')" :model-value="flow.frameType || 'none'"
              :options="[{ value: 'none', name: t('notDeclared') }, ...createTranslatedChoices(frames, 'frame_')]"
              @update:model-value="flow.frameType = frames.find(item => item === $event)" />
          </FormItem>
          <AssetCalibrationField v-model="calibrationSelection" allow-default />
          <FormItem size="text" :id="prefix + '-target'" v-slot="{ control: targetControl }" :label="t('target')">
            <Input v-bind="targetControl" v-model="flow.targetName" />
          </FormItem>
          <AssetCaptureNumber v-if="flow.mediaType !== 'video'" v-model="flow.exposure" field="exposureSeconds" />
        </SettingGroup>
      </component>
      <section class="optional">
        <details @toggle="openGroup($event, 'equipment')">
          <AssetSummaryRow>{{ t('assetDeviceFilter') }}</AssetSummaryRow>
          <SettingGroup v-if="mountedGroups.equipment" responsive>
            <FormItem v-for="[equipmentFieldKey, labelKey, equipmentItems] in equipmentFields" :key="equipmentFieldKey" :id="prefix + equipmentFieldKey" v-slot="{ control: equipmentControl }" :label="t(labelKey)"
              :tooltip="equipmentFieldKey === 'equipmentSetupId' ? t('helpAssetSetup') : undefined">
              <SingleSelect v-bind="equipmentControl" size="lg" :accessible-label="t(labelKey)" :model-value="flow[equipmentFieldKey] ?? 'none'" :options="createEquipmentChoices(equipmentItems)"
                :disabled="!!flow.equipmentSetupId && (equipmentFieldKey === 'cameraId' || equipmentFieldKey === 'primaryOpticsId')"
                @update:model-value="setEquipmentId(equipmentFieldKey, $event)" />
            </FormItem>
            <AssetHistorySwitch v-model="flow.isHistoricalCapture" />
          </SettingGroup>
        </details>
        <details @toggle="openGroup($event, 'capture')">
          <AssetSummaryRow>{{ t('assetAdvancedCapture') }}</AssetSummaryRow>
          <SettingGroup v-if="mountedGroups.capture" responsive>
            <AssetCaptureNumber v-for="[, captureFieldKey] in extraFields" :key="captureFieldKey" v-model="flow[captureFieldKey]" :field="captureFieldKey" />
            <FormItem :id="prefix + '-date'" v-slot="{ control: dateControl }" size="date" :label="t('capturedAt')">
              <Input v-bind="dateControl" v-model="flow.capturedAt" type="datetime-local" step="1" />
            </FormItem>
          </SettingGroup>
        </details>
        <details @toggle="openGroup($event, 'advanced')">
          <AssetSummaryRow>{{ t('importAdvance') }}<small v-if="flow.role !== 'capture'"> · {{ t('role_' + flow.role) }}</small></AssetSummaryRow>
          <SettingGroup v-if="mountedGroups.advanced" responsive>
            <FormItem :id="prefix + '-role'" v-slot="{ control: roleControl }" :label="t('assetRole')" :tooltip="t('help_assetRole')">
              <SingleSelect v-bind="roleControl" size="lg" :accessible-label="t('assetRole')" :model-value="flow.role" :options="createTranslatedChoices(roles, 'role_')"
                @update:model-value="flow.role = roles.find(item => item === $event) ?? flow.role" />
            </FormItem>
            <FormItem :id="prefix + '-notes'" v-slot="{ control: notesControl }" size="notes" :label="t('assetNotes')">
              <Textarea v-bind="notesControl" v-model="flow.notes" rows="2" />
            </FormItem>
          </SettingGroup>
        </details>
      </section>
    </FormLayout>
  </fieldset>
</template>

<style scoped>
.fields { border: 0; margin: 0; min-width: 0; padding: 0; }
.fields .optional { border-top: 1px solid var(--border); margin-top: .75rem; padding-block: .75rem; }
small { color: var(--muted-foreground); }
</style>
