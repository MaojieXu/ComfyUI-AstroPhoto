<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { StorageLocationDraft } from '../composables/useStorageLocations'
import type { StorageCatalogResponse, StorageLocationPurpose, StorageLocationResponse } from '@/api/storage/storageTypes'
import { Button, Input, NumberField, NumberFieldInput, Switch } from '@/shared/ui'
import FormLayout from '@/shared/components/FormLayout.vue'
import FormItem from '@/shared/components/FormItem.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import StorageDirectoryPath from './StorageDirectoryPath.vue'
import { calculateAvailableStorageBytes, formatStorageCapacity } from '@/shared/storageCapacity'
import { formatStorageVolumeName } from '../storageCapacity'

const props = defineProps<{
  storageCatalog?: StorageCatalogResponse
  draftReservedBytes: number
  storagePurpose: StorageLocationPurpose
  sharedLocations: StorageLocationResponse[]
  selectedLocation?: StorageLocationResponse
  isDuplicateLocation: boolean
  canPrefer: boolean
  disabled: boolean
}>()
const storageDraft = defineModel<StorageLocationDraft>({ required: true })
defineEmits<{ selectDirectory: [] }>()
const { t } = useI18n()
const originalLocation = computed(() => storageDraft.value.originalLocation)
const directoryPath = computed(() => originalLocation.value?.path ?? storageDraft.value.directoryGrant?.path)
const volumeFreeBytes = computed(() => originalLocation.value?.free_bytes ?? storageDraft.value.directoryGrant?.freeBytes)
const capacityFormat = { maximumFractionDigits: 9, useGrouping: false }
function formatLocationPurposes(locationId: number) {
  return props.storageCatalog?.policies.filter(policy => policy.location_ids.includes(locationId))
    .map(policy => t('storageTab_' + policy.purpose)).join(' · ')
}
</script>

<template>
  <FormLayout>
    <template v-if="storageDraft.isVolumeEdit && originalLocation && storageCatalog">
      <SettingGroup :title="t('storageVolume', { drive: formatStorageVolumeName(originalLocation.path) })">
        <div v-if="volumeFreeBytes != null" class="ap-line">{{ t('storageRemaining') }}<output>{{ formatStorageCapacity(volumeFreeBytes) }}</output></div>
        <FormItem id="volume-reserve" v-slot="{ control: reserveControl }" :label="t('storageReserve')" :tooltip="t('storageReserveHint')">
          <NumberField v-model="storageDraft.reservedGigabytes" :min="0" :step-snapping="false" :format-options="capacityFormat" :disabled>
            <NumberFieldInput v-bind="reserveControl" />
          </NumberField>
        </FormItem>
        <small v-if="draftReservedBytes < storageCatalog.minimum_free_bytes">{{ t('storageMinimum', { size: formatStorageCapacity(storageCatalog.minimum_free_bytes) }) }}</small>
        <div v-if="volumeFreeBytes != null && Number.isFinite(draftReservedBytes)" class="ap-line" role="status">
          {{ t('storageAvailable') }}<output>{{ formatStorageCapacity(calculateAvailableStorageBytes(volumeFreeBytes, storageCatalog.minimum_free_bytes, draftReservedBytes)) }}</output>
        </div>
      </SettingGroup>
      <SettingGroup :title="t('storageVolumeLocations')">
        <div v-for="location in sharedLocations" :key="location.id" class="ap-line">
          <output>{{ location.name }}</output><small>{{ formatLocationPurposes(location.id) }}</small>
        </div>
      </SettingGroup>
    </template>
    <template v-else>
      <SettingGroup :title="t('storageFolder')">
        <template v-if="!originalLocation && directoryPath" #actions>
          <Button type="button" variant="muted-textonly" :disabled @click="$emit('selectDirectory')">{{ t('storageChange') }}</Button>
        </template>
        <Button v-if="!directoryPath" type="button" variant="secondary" icon="icon-[lucide--folder-open]" :disabled @click="$emit('selectDirectory')">{{ t('importChooseFolder') }}</Button>
        <template v-else>
          <StorageDirectoryPath :directory-path="directoryPath + '\\' + (storagePurpose === 'cache' ? 'cache' : 'storage')" />
          <small v-if="volumeFreeBytes != null">{{ t('storageFree', { size: formatStorageCapacity(volumeFreeBytes) }) }}</small>
          <small v-if="isDuplicateLocation" role="alert">{{ t('storageDuplicate') }}</small>
          <div v-else-if="selectedLocation" class="ap-line">{{ t('storageName') }}<output>{{ selectedLocation.name }}</output></div>
          <FormItem v-else id="location-name" v-slot="{ control: nameControl }" :label="t('storageName')" required>
            <Input v-bind="nameControl" v-model="storageDraft.locationName" :disabled maxlength="128" />
          </FormItem>
          <template v-if="storagePurpose === 'cache'">
            <FormItem id="cache-limited" v-slot="{ control: limitToggle }" size="compact" :label="t('storageLimitEnabled')" :tooltip="t('storageLimitHint')">
              <Switch v-bind="limitToggle" v-model="storageDraft.isCacheLimited" :disabled />
            </FormItem>
            <FormItem v-if="storageDraft.isCacheLimited" id="cache-limit" v-slot="{ control: limitControl }" :label="t('storageCacheLimit')" required
              :hint="storageDraft.cacheLimitGigabytes > 0 ? undefined : t('storageLimitRequired')">
              <NumberField v-model="storageDraft.cacheLimitGigabytes" :min="0" :step-snapping="false" :format-options="capacityFormat" :disabled>
                <NumberFieldInput v-bind="limitControl" />
              </NumberField>
            </FormItem>
            <small v-else-if="storageCatalog?.system_cache_limit_bytes">{{ t('storageSystemLimit', { size: formatStorageCapacity(storageCatalog.system_cache_limit_bytes) }) }}</small>
          </template>
          <FormItem v-if="!originalLocation && canPrefer" id="location-default" v-slot="{ control: preferenceToggle }" size="compact"
            :label="t('storagePrefer')" :tooltip="t('storagePreferHelp')">
            <Switch v-bind="preferenceToggle" v-model="storageDraft.shouldPreferLocation" :disabled />
          </FormItem>
        </template>
      </SettingGroup>
    </template>
  </FormLayout>
</template>
