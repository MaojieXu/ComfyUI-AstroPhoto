<script setup lang="ts">
import AssetSummaryRow from './AssetSummaryRow.vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Input } from '@/shared/ui'
import type { useAssetLibrary } from '../composables/useAssetLibrary'

const prefix = useId()
const props = defineProps<{ editor: ReturnType<typeof useAssetLibrary>['equipment']; disabled: boolean }>()
const { t } = useI18n()
const editor = computed(() => props.editor)
// SingleSelect only disables the whole field. Native options keep retired and missing records visible but unselectable.
const selectClass = 'h-10 w-full min-w-0 rounded-lg border-none bg-secondary px-4 py-2 text-sm text-foreground focus-visible:ring-1 focus-visible:ring-ring focus-visible:outline-none disabled:pointer-events-none disabled:opacity-50'
const search = ref('')
function matches(item: { id: number; name: string }, selected: number | null) {
  const model = 'product_name' in item ? item.product_name : ''
  return item.id === selected || [item.name, model, item.id].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
}
const groups = computed(() => {
  const { devices, filters, selection, setup } = editor.value
  return [
    ...(!selection.equipment_setup_id ? [
      { key: 'camera_id' as const, label: 'camera', items: devices?.cameras ?? [], ready: !!devices },
      { key: 'primary_optics_id' as const, label: 'primaryOptics', items: devices?.optics ?? [], ready: !!devices },
    ] : []),
    { key: 'filter_id' as const, label: 'filter', items: filters, ready: selection.equipment_setup_id ? !!setup : !!devices },
  ]
})
const members = computed(() => editor.value.setup?.members.filter(item => item.equipment_type !== 'filter') ?? [])
const outsideFilter = computed(() => editor.value.devices?.filters.find(item => item.id === editor.value.selection.filter_id))

function load(event: Event) {
  if (event.target instanceof HTMLDetailsElement && event.target.open) editor.value.opened = true
}
</script>

<template>
  <details class="asset-equipment" :open="editor.opened" @toggle="load">
    <AssetSummaryRow>{{ t('devices') }}</AssetSummaryRow>
    <fieldset v-if="editor.opened" :disabled="disabled">
      <Input v-model="search" type="search" :placeholder="t('assetDeviceSearch')" :aria-label="t('assetDeviceSearch')" />
      <label class="history">
        <input v-model="editor.historical" type="checkbox">{{ t('assetHistoricalEquipment') }}
      </label>
      <SettingGroup class="equipment-fields" responsive>
        <FormItem :id="prefix + '-setup'" v-slot="{ control }" :label="t('equipmentSetup')">
          <select v-bind="control" v-model="editor.selection.equipment_setup_id" :class="selectClass" :aria-label="t('equipmentSetup')"
            :disabled="!editor.setups && !editor.selection.equipment_setup_id">
            <option :value="null">{{ t('notSet') }}</option>
            <option v-if="editor.selection.equipment_setup_id && !editor.setups?.some(item => item.id === editor.selection.equipment_setup_id)"
              :value="editor.selection.equipment_setup_id" disabled>#{{ editor.selection.equipment_setup_id }}</option>
            <option v-for="item in editor.setups?.filter(row => matches(row, editor.selection.equipment_setup_id))" :key="item.id" :value="item.id" :disabled="item.status === 'inactive' && !editor.historical">
              {{ item.name }} · {{ item.summary.camera }}{{ item.status === 'inactive' ? ' · ' + t('inactive') : '' }}
            </option>
          </select>
        </FormItem>
        <p v-if="editor.detached">{{ t('assetDetachSetup') }}</p>
        <ul v-if="members.length">
          <li v-for="member in members" :key="member.id">
            {{ t(member.equipment_type) }} · {{ member.name }} · {{ member.product_name }}{{ member.status === 'inactive' ? ' · ' + t('inactive') : '' }}
          </li>
        </ul>
        <FormItem v-for="group in groups" :key="group.key" :id="prefix + group.key" v-slot="{ control }" :label="t(group.label)">
          <select v-bind="control" v-model="editor.selection[group.key]" :class="selectClass" :aria-label="t(group.label)" :disabled="!group.ready">
            <option :value="null">{{ t('notSet') }}</option>
            <option v-if="editor.selection[group.key] && !group.items.some(item => item.id === editor.selection[group.key])"
              :value="editor.selection[group.key]" disabled>
              {{ group.key === 'filter_id' ? outsideFilter?.name : '' }} #{{ editor.selection[group.key] }}
            </option>
            <option v-for="item in group.items.filter(row => matches(row, editor.selection[group.key]))" :key="item.id" :value="item.id" :disabled="item.status === 'inactive' && !editor.historical">
              {{ item.name }} · {{ item.product_name }}{{ item.status === 'inactive' ? ' · ' + t('inactive') : '' }}
            </option>
          </select>
        </FormItem>
      </SettingGroup>
      <p v-if="editor.loading" role="status">{{ t('deviceLoading') }}</p>
      <template v-else>
        <p v-if="!editor.devices" role="alert">{{ t('failedList') }}</p>
        <p v-if="!editor.setups || (editor.selection.equipment_setup_id && !editor.setup)" role="alert">{{ t('setupsUnavailable') }}</p>
        <p v-if="editor.error" role="alert">{{ t(editor.error) }}</p>
        <template v-if="editor.changed">
          <p role="alert">{{ t('versionConflict') }}</p>
          <Button type="button" size="sm" variant="secondary" @click="editor.review">{{ t('continueDraft') }}</Button>
        </template>
      </template>
      <Button type="button" size="sm" variant="muted-textonly" :disabled="editor.loading" @click="editor.refresh">{{ t('refresh') }}</Button>
    </fieldset>
  </details>
</template>

<style scoped>
.asset-equipment { min-width: 0; overflow-wrap: anywhere; }
fieldset { display: grid; grid-template-columns: minmax(0, 1fr); margin: 0; gap: .375rem; min-width: 0; border: none; padding: .5rem 0; }
/* Use the enclosing FormLayout for queries. Nested containment in a newly
   opened fieldset can leave the selectors at zero height in Chromium. */
.asset-equipment .equipment-fields { container-type: normal; }
.history { display: flex; align-items: center; }
select { box-sizing: border-box; text-overflow: ellipsis; }
</style>
