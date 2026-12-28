<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { StorageAllocationMode, StorageLocationResponse, StoragePolicyResponse } from '@/api/storage/storageTypes'
import { Button, SingleSelect, Switch } from '@/shared/ui'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import FormItem from '@/shared/components/FormItem.vue'
import { formatStorageVolumeName } from '../storageCapacity'

defineProps<{ policy: StoragePolicyResponse; locations: StorageLocationResponse[]; disabled: boolean }>()
const emit = defineEmits<{ savePolicy: [changes: Partial<StoragePolicyResponse>]; moveLocation: [locationId: number, targetIndex: number] }>()
const { t } = useI18n()
const draggedLocationId = ref<number>()
const allocationModes: StorageAllocationMode[] = ['priority', 'balanced', 'pinned']

function applyStorageLocationDrop(targetPriorityIndex: number) {
  if (draggedLocationId.value !== undefined) emit('moveLocation', draggedLocationId.value, targetPriorityIndex)
  draggedLocationId.value = undefined
}
</script>

<template>
  <SettingGroup :title="t('storageAllocation')">
    <FormItem id="storage-policy" v-slot="{ control: policyControl }" :label="t('storageMode')" :tooltip="t('storageModeHint')">
      <SingleSelect v-bind="policyControl" :disabled :accessible-label="t('storageMode')" :model-value="policy.mode"
        :options="allocationModes.map(mode => ({ name: t('storageMode_' + mode), value: mode }))"
        @update:model-value="emit('savePolicy', { mode: $event as StorageAllocationMode })" />
    </FormItem>
    <FormItem v-if="policy.mode === 'pinned'" id="storage-fixed" v-slot="{ control: destinationControl }" :label="t('storageDestination')">
      <SingleSelect v-bind="destinationControl" :disabled :accessible-label="t('storageDestination')" :model-value="String(policy.preferred_location_id)"
        :options="locations.map(location => ({ name: location.name + ' · ' + formatStorageVolumeName(location.path), value: String(location.id) }))"
        @update:model-value="emit('savePolicy', { preferred_location_id: Number($event) })" />
    </FormItem>
    <template v-if="policy.mode === 'priority'">
      <span>{{ t('storagePriority') }}</span>
      <div v-for="(location, locationIndex) in locations" :key="location.id" class="priority-row"
        @dragover.prevent @drop.prevent="applyStorageLocationDrop(locationIndex)">
        <span :draggable="!disabled" @dragstart="draggedLocationId = location.id" @dragend="draggedLocationId = undefined">
          <i class="icon-[lucide--grip-vertical]" /> {{ locationIndex + 1 }} · {{ location.name }} ({{ formatStorageVolumeName(location.path) }})
        </span>
        <Button size="icon" variant="muted-textonly" icon="icon-[lucide--arrow-up]" :aria-label="t('moveUp', { name: location.name })"
          :disabled="disabled || !locationIndex" @click="emit('moveLocation', location.id, locationIndex - 1)" />
        <Button size="icon" variant="muted-textonly" icon="icon-[lucide--arrow-down]" :aria-label="t('moveDown', { name: location.name })"
          :disabled="disabled || locationIndex === locations.length - 1" @click="emit('moveLocation', location.id, locationIndex + 1)" />
      </div>
    </template>
    <FormItem id="storage-group" v-slot="{ control: groupToggle }" size="compact" :label="t(policy.purpose === 'assets' ? 'storageGroupBatch' : 'storageGroupWorkflow')"
      :tooltip="t(policy.purpose === 'assets' ? 'storageBatchHelp' : 'storageWorkflowHelp')">
      <Switch v-bind="groupToggle" :disabled :model-value="policy.group_batch" @update:model-value="emit('savePolicy', { group_batch: $event })" />
    </FormItem>
    <FormItem v-if="policy.purpose === 'assets' && policy.mode !== 'pinned'" id="storage-split" v-slot="{ control: splitToggle }" size="compact" :label="t('storageSuggestSplit')">
      <Switch v-bind="splitToggle" :disabled :model-value="policy.suggest_split" @update:model-value="emit('savePolicy', { suggest_split: $event })" />
    </FormItem>
  </SettingGroup>
</template>

<style scoped>
.priority-row { display: flex; align-items: center; gap: .25rem; }
.priority-row span { flex: 1; min-width: 0; cursor: grab; }
</style>
