<script setup lang="ts">
import AssetHistorySwitch from './AssetHistorySwitch.vue'
import EquipmentSelectionMode from './EquipmentSelectionMode.vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, SearchInput } from '@/shared/ui'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import type { useAssetLibrary } from '../composables/useAssetLibrary'

const prefix = useId()
const props = defineProps<{ editor: ReturnType<typeof useAssetLibrary>['equipment']; disabled: boolean }>()
const { t } = useI18n()
const editor = computed(() => props.editor)
// SingleSelect only disables the whole field. Native options keep retired and missing records visible but unselectable.
const deviceSearchText = ref('')
const isSetupMode = ref(!!props.editor.selection.equipment_setup_id)
function matchesEquipmentSearch(equipment: { id: number; name: string }, selectedId: number | null) {
  const productName = 'product_name' in equipment ? equipment.product_name : ''
  return equipment.id === selectedId || [equipment.name, productName, equipment.id].join(' ').toLowerCase().includes(deviceSearchText.value.trim().toLowerCase())
}
const groups = computed(() => {
  const { devices, filters, selection, setup } = editor.value
  return [
    ...(!isSetupMode.value ? [
      { key: 'camera_id' as const, label: 'camera', items: devices?.cameras ?? [], ready: !!devices },
      { key: 'primary_optics_id' as const, label: 'primaryOptics', items: devices?.optics ?? [], ready: !!devices },
    ] : []),
    { key: 'filter_id' as const, label: 'filter', items: filters, ready: selection.equipment_setup_id ? !!setup : !!devices },
  ]
})
const members = computed(() => editor.value.setup?.members.filter(item => item.equipment_type !== 'filter') ?? [])
const outsideFilter = computed(() => editor.value.devices?.filters.find(item => item.id === editor.value.selection.filter_id))

function changeEquipmentMode(isSetupSelected: boolean) {
  isSetupMode.value = isSetupSelected
  if (!isSetupSelected) editor.value.selection.equipment_setup_id = null
}
</script>

<template>
    <fieldset class="asset-equipment" :disabled>
      <EquipmentSelectionMode :model-value="isSetupMode" @update:model-value="changeEquipmentMode" />
      <SearchInput v-model="deviceSearchText" size="md" :placeholder="t('assetDeviceSearch')" :accessible-label="t('assetDeviceSearch')" :clear-label="t('clear')" />
      <AssetHistorySwitch v-model="editor.historical" :disabled />
      <SettingGroup class="equipment-fields" responsive>
        <FormItem v-if="isSetupMode" :id="prefix + '-setup'" v-slot="{ control: setupControl }" :label="t('equipmentSetup')" :tooltip="t('helpAssetSetup')">
          <select v-bind="setupControl" v-model="editor.selection.equipment_setup_id" :aria-label="t('equipmentSetup')"
            :disabled="!editor.setups && !editor.selection.equipment_setup_id">
            <option :value="null">{{ t('notSet') }}</option>
            <option v-if="editor.selection.equipment_setup_id && !editor.setups?.some(item => item.id === editor.selection.equipment_setup_id)"
              :value="editor.selection.equipment_setup_id" disabled>#{{ editor.selection.equipment_setup_id }}</option>
            <option v-for="equipmentSetup in editor.setups?.filter(row => matchesEquipmentSearch(row, editor.selection.equipment_setup_id))" :key="equipmentSetup.id" :value="equipmentSetup.id" :disabled="equipmentSetup.status === 'inactive' && !editor.historical">
              {{ equipmentSetup.name }} · {{ equipmentSetup.summary.camera }}{{ equipmentSetup.status === 'inactive' ? ' · ' + t('inactive') : '' }}
            </option>
          </select>
        </FormItem>
        <p v-if="editor.detached">{{ t('assetDetachSetup') }}</p>
        <ul v-if="members.length">
          <li v-for="member in members" :key="member.id">
            {{ t(member.equipment_type) }} · {{ member.name }} · {{ member.product_name }}{{ member.status === 'inactive' ? ' · ' + t('inactive') : '' }}
          </li>
        </ul>
        <FormItem v-for="group in groups" :key="group.key" :id="prefix + group.key" v-slot="{ control: deviceControl }" :label="t(group.label)">
          <select v-bind="deviceControl" v-model="editor.selection[group.key]" :aria-label="t(group.label)" :disabled="!group.ready">
            <option :value="null">{{ t('notSet') }}</option>
            <option v-if="editor.selection[group.key] && !group.items.some(item => item.id === editor.selection[group.key])"
              :value="editor.selection[group.key]" disabled>
              {{ group.key === 'filter_id' ? outsideFilter?.name : '' }} #{{ editor.selection[group.key] }}
            </option>
            <option v-for="device in group.items.filter(row => matchesEquipmentSearch(row, editor.selection[group.key]))" :key="device.id" :value="device.id" :disabled="device.status === 'inactive' && !editor.historical">
              {{ device.name }} · {{ device.product_name }}{{ device.status === 'inactive' ? ' · ' + t('inactive') : '' }}
            </option>
          </select>
        </FormItem>
      </SettingGroup>
      <p v-if="editor.loading" role="status">{{ t('deviceLoading') }}</p>
      <template v-else>
        <InlineFeedback v-if="!editor.devices" severity="error" :message="t('failedList')" />
        <InlineFeedback v-if="!editor.setups || (editor.selection.equipment_setup_id && !editor.setup)" severity="warning" :message="t('setupsUnavailable')" />
        <InlineFeedback v-if="editor.error" severity="error" :message="t(editor.error)" />
        <template v-if="editor.changed">
          <p role="alert">{{ t('versionConflict') }}</p>
          <Button type="button" size="sm" variant="secondary" @click="editor.review">{{ t('continueDraft') }}</Button>
        </template>
      </template>
      <Button type="button" size="sm" variant="muted-textonly" :disabled="editor.loading" @click="editor.refresh">{{ t('refresh') }}</Button>
    </fieldset>
</template>

<style scoped>
.asset-equipment { min-width: 0; overflow-wrap: anywhere; }
fieldset { display: grid; grid-template-columns: minmax(0, 1fr); margin: 0; gap: .375rem; min-width: 0; border: none; padding: .5rem 0; }
/* Use the enclosing FormLayout for queries. Nested containment in a newly
   opened fieldset can leave the selectors at zero height in Chromium. */
.asset-equipment .equipment-fields { container-type: normal; }
select {
  box-sizing: border-box; min-width: 0; width: 100%; height: 2.5rem; padding-inline: 1rem;
  text-overflow: ellipsis; font: inherit; border: 0; border-radius: .5rem;
  color: var(--foreground); background-color: var(--secondary);
}
select:focus-visible { outline: 1px solid var(--ring); }
select:disabled { opacity: .5; }
</style>
