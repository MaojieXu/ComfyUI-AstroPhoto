<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { StorageLocationPurpose, StorageLocationResponse } from '@/api/storage/storageTypes'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import StorageDirectoryPath from './StorageDirectoryPath.vue'
import { formatStorageCapacity } from '@/shared/storageCapacity'

defineProps<{
  location: StorageLocationResponse
  purpose: StorageLocationPurpose
  actions: MenuItem[]
  isDefault: boolean
  disabled: boolean
  assetBytes?: number
}>()
const { t } = useI18n()
</script>

<template>
  <article>
    <div class="location-heading">
      <i class="icon-[lucide--folder]" aria-hidden="true" />
      <span>{{ location.name }}</span>
      <small v-if="isDefault">{{ t('storagePinned') }}</small>
      <small v-if="location.status !== 'online'" role="alert">{{ t('storageStatus_' + location.status) }}</small>
      <Menu :items="actions" align="end">
        <template #trigger>
          <Button size="icon" variant="muted-textonly" icon="icon-[lucide--ellipsis]" :disabled :aria-label="t('moreActions') + ' · ' + location.name" />
        </template>
      </Menu>
    </div>
    <StorageDirectoryPath :directory-path="location.path + '\\' + (purpose === 'assets' ? 'storage' : 'cache')" />
    <small v-if="assetBytes != null">{{ t('storageUsed', { size: formatStorageCapacity(assetBytes) }) }}</small>
    <slot />
  </article>
</template>

<style scoped>
article { display: grid; gap: .25rem; min-width: 0; }
article + article { border-top: 1px solid var(--border); padding-top: .75rem; }
.location-heading { display: flex; align-items: center; gap: .5rem; flex-wrap: wrap; }
.location-heading span { min-width: 0; flex: 1; }
</style>
