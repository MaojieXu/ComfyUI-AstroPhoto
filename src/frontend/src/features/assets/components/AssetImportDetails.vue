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

const props = defineProps<{
  flow: Pick<AssetImportFlow, 'busy' | 'pendingCommit' | 'mediaType' | 'name' | 'activeItems' | 'itemNames' | 'setItemName'
    | 'frameType' | 'role' | 'targetName' | 'notes' | 'capturedAt' | 'exposure' | 'gain' | 'offset' | 'iso' | 'temperature'
    | 'bin' | 'focalLength' | 'fNumber' | 'equipmentSetupId' | 'cameraId' | 'primaryOpticsId' | 'filterId' | 'isCalibrated' | 'historical'>
  equipmentOptions: ReturnType<typeof useAssetEquipmentOptions>
  plannedAssetCount: number
  checking: boolean
  nodeRoles?: readonly string[]
}>()
const flow = computed(() => props.flow)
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
  <fieldset class="fields" :disabled="flow.busy || flow.pendingCommit || checking" :inert="flow.busy">
    <FormLayout>
      <SettingGroup responsive :title="t('basicInfo')">
        <FormItem size="text" v-if="nodeRoles || flow.mediaType === 'sequence'" :id="prefix + '-name'" v-slot="{ control }"
          :required="!!nodeRoles" :label="t(flow.mediaType === 'sequence' ? 'assetSequenceName' : 'assetName')">
          <Input v-bind="control" v-model="flow.name" :maxlength="256" :placeholder="flow.activeItems[0]?.asset_name || t('optionalSequenceName')" />
        </FormItem>
        <FormItem size="text" v-else-if="flow.activeItems.length === 1" :id="prefix + '-name'" v-slot="{ control }" :label="t('assetName')">
          <Input v-bind="control" :maxlength="256" :model-value="flow.itemNames[flow.activeItems[0]!.source_index] ?? ''"
            :placeholder="flow.activeItems[0]!.asset_name" @update:model-value="flow.setItemName(flow.activeItems[0]!.source_index, $event)" />
        </FormItem>
        <details v-else>
          <AssetSummaryRow :count="plannedAssetCount">{{ t('importRename') }}</AssetSummaryRow>
          <SettingGroup responsive>
            <FormItem size="text" v-for="item in flow.activeItems.slice(0, nameLimit)" :id="prefix + '-item-' + item.source_index"
              :key="item.source_index" v-slot="{ control }" :label="item.name">
              <Input v-bind="control" :maxlength="256" :model-value="flow.itemNames[item.source_index] ?? ''"
                :placeholder="item.asset_name" @update:model-value="flow.setItemName(item.source_index, $event)" />
            </FormItem>
            <Button v-if="nameLimit < flow.activeItems.length" variant="secondary" @click="nameLimit += 20">{{ t('loadMore') }}</Button>
          </SettingGroup>
        </details>
        <small v-if="plannedAssetCount > 1">{{ t('importShared', { count: plannedAssetCount }) }}</small>
        <FormItem :id="prefix + '-frame'" v-slot="{ control }" :label="t('frameType')" :tooltip="t('help_frameType')">
          <SingleSelect v-bind="control" size="lg" :accessible-label="t('frameType')" :model-value="flow.frameType || 'none'"
            :options="[{ value: 'none', name: t('notDeclared') }, ...choices(frames, 'frame_')]"
            @update:model-value="flow.frameType = frames.find(item => item === $event)" />
        </FormItem>
        <AssetCalibrationField v-model="calibrationSelection" allow-default />
      </SettingGroup>
      <SettingGroup responsive :title="t('assetCapture')">
        <FormItem size="text" :id="prefix + '-target'" v-slot="{ control }" :label="t('target')">
          <Input v-bind="control" v-model="flow.targetName" />
        </FormItem>
        <AssetCaptureNumber v-if="flow.mediaType !== 'video'" v-model="flow.exposure" field="exposureSeconds" />
      </SettingGroup>
      <section class="optional">
        <details @toggle="openGroup($event, 'equipment')">
          <AssetSummaryRow>{{ t('assetDeviceFilter') }}</AssetSummaryRow>
          <SettingGroup v-if="mountedGroups.equipment" responsive>
            <FormItem v-for="[field, key, items] in equipmentFields" :key="field" :id="prefix + field" v-slot="{ control }" :label="t(key)"
              :tooltip="field === 'equipmentSetupId' ? t('helpAssetSetup') : undefined">
              <SingleSelect v-bind="control" size="lg" :accessible-label="t(key)" :model-value="flow[field] ?? 'none'" :options="equipmentChoices(items)"
                :disabled="!!flow.equipmentSetupId && (field === 'cameraId' || field === 'primaryOpticsId')"
                @update:model-value="setEquipmentId(field, $event)" />
            </FormItem>
            <AssetHistorySwitch v-model="flow.historical" />
          </SettingGroup>
        </details>
        <details @toggle="openGroup($event, 'capture')">
          <AssetSummaryRow>{{ t('assetAdvancedCapture') }}</AssetSummaryRow>
          <SettingGroup v-if="mountedGroups.capture" responsive>
            <AssetCaptureNumber v-for="[, field] in extraFields" :key="field" v-model="flow[field]" :field />
            <FormItem :id="prefix + '-date'" v-slot="{ control }" size="date" :label="t('capturedAt')">
              <Input v-bind="control" v-model="flow.capturedAt" type="datetime-local" step="1" />
            </FormItem>
          </SettingGroup>
        </details>
        <details @toggle="openGroup($event, 'advanced')">
          <AssetSummaryRow>{{ t('importAdvance') }}<small v-if="flow.role !== 'capture'"> · {{ t('role_' + flow.role) }}</small></AssetSummaryRow>
          <SettingGroup v-if="mountedGroups.advanced" responsive>
            <FormItem :id="prefix + '-role'" v-slot="{ control }" :label="t('assetRole')" :tooltip="t('help_assetRole')">
              <SingleSelect v-bind="control" size="lg" :accessible-label="t('assetRole')" :model-value="flow.role" :options="choices(roles, 'role_')"
                @update:model-value="flow.role = roles.find(item => item === $event) ?? flow.role" />
            </FormItem>
            <FormItem :id="prefix + '-notes'" v-slot="{ control }" size="notes" :label="t('assetNotes')">
              <Textarea v-bind="control" v-model="flow.notes" rows="2" />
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
