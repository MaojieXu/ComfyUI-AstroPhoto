<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { StorageLocationResponse } from '@/api/storage/storageTypes'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import CapacityBar from '@/shared/components/CapacityBar.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import { calculateAvailableStorageBytes, formatStorageCapacity } from '@/shared/storageCapacity'
import { formatStorageVolumeName } from '../storageCapacity'

defineProps<{ capacityLocation: StorageLocationResponse; minimumFreeBytes: number; isReserveVisible?: boolean }>()
const { t } = useI18n()
</script>

<template>
  <SettingGroup>
    <template v-if="capacityLocation.total_bytes && capacityLocation.free_bytes !== null">
      <CapacityBar :capacity-label="t('storageVolume', { drive: formatStorageVolumeName(capacityLocation.path) })"
        :used-bytes="capacityLocation.total_bytes - capacityLocation.free_bytes" :total-bytes="capacityLocation.total_bytes"
        :reserved-bytes="Math.max(minimumFreeBytes, capacityLocation.reserved_bytes)" />
      <ResourceDetailFields v-if="isReserveVisible" :items="[
        { label: t('storageReserved'), value: formatStorageCapacity(Math.max(minimumFreeBytes, capacityLocation.reserved_bytes)) },
        { label: t('storageAvailable'), value: formatStorageCapacity(calculateAvailableStorageBytes(capacityLocation.free_bytes, minimumFreeBytes, capacityLocation.reserved_bytes)) },
      ]" />
    </template>
    <small v-else>{{ t('storageVolume', { drive: formatStorageVolumeName(capacityLocation.path) }) }} · {{ t('storageUnknownCapacity') }}</small>
    <slot />
  </SettingGroup>
</template>
