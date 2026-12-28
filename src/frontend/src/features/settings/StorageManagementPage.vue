<script setup lang="ts">
import DisclosureRow from '@/shared/components/DisclosureRow.vue'
import { computed, inject, ref, useTemplateRef, watch } from 'vue'
import { confirmKey } from '@/host/types'
import { useI18n } from 'vue-i18n'
import type { CacheUsageResponse, StorageActionKind, StorageCatalogResponse, StorageLocationResponse } from '@/api/storage/storageTypes'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import RequestReference from '@/runtime/components/RequestReference.vue'
import StorageActionDialog from '@/runtime/components/StorageActionDialog.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import FormActions from '@/shared/components/FormActions.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, type MenuItem } from '@/shared/ui'
import { useStorageLocations } from './composables/useStorageLocations'
import { useStorageUsage } from './composables/useStorageUsage'
import { calculateAvailableStorageBytes, formatStorageCapacity } from '@/shared/storageCapacity'
import { groupStorageLocationsByVolume } from './storageCapacity'
import StorageDiagnostics from './components/StorageDiagnostics.vue'
import StorageBackups from './components/StorageBackups.vue'
import ArchiveSettings from './components/ArchiveSettings.vue'
import StorageCacheUsage from './components/StorageCacheUsage.vue'
import ResourceNavigationRow from '@/shared/components/ResourceNavigationRow.vue'
import StorageLocationEditor from './components/StorageLocationEditor.vue'
import StorageVolumeSummary from './components/StorageVolumeSummary.vue'
import StorageLocationItem from './components/StorageLocationItem.vue'
import StorageAllocationSettings from './components/StorageAllocationSettings.vue'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; isCacheEntry?: boolean }>()
const emit = defineEmits<{ back: []; openLibrary: [] }>()
const { t, locale } = useI18n()
const { storagePurpose, storageCatalog, storagePolicy, storageTarget, storageDraft, draftReservedBytes, storageFailure, storageErrorKey,
  orderedLocations, sharedLocations, selectedLocation, isDuplicateLocation, isStorageBusy, isStorageDraftValid, canLeaveStorage, cancelLocationEdit,
  reloadStorageCatalog, openLocationEditor, selectLocationDirectory, saveStorageDraft, saveStoragePolicy, moveStorageLocation } = useStorageLocations(props.owner)
const { archiveStatus, backupHistory, assetBytes, cacheBytes, nodesByLocation, hasUsageFailure, refreshStorageUsage, replaceLocationCacheNodes } = useStorageUsage(props.owner, storageCatalog)
const pageTitles = { overview: 'storageTitle', assets: 'storageTab_assets', cache: 'storageTab_cache',
  compression: 'storageTab_compression', backups: 'backupTitle', volumes: 'storageVolumes', diagnostics: 'storageDiagnostics' }
type StoragePage = keyof typeof pageTitles
const storagePage = ref<StoragePage>('overview')
if (props.isCacheEntry) openStoragePage('cache')
const locationAction = ref<{ actionKind: StorageActionKind; locationId?: number }>()
const isLocationPage = computed(() => storagePage.value === 'assets' || storagePage.value === 'cache')
const volumeGroups = computed(() => groupStorageLocationsByVolume(storageCatalog.value?.locations ?? []))
const purposeVolumes = computed(() => groupStorageLocationsByVolume(orderedLocations.value))
const assetVolumeIds = computed(() => {
  const assetLocationIds = new Set(storageCatalog.value?.policies.find(policy => policy.purpose === 'assets')?.location_ids)
  return new Set(storageCatalog.value?.locations.filter(location => assetLocationIds.has(location.id)).map(location => location.volume_id))
})
const onlineVolumes = computed(() => volumeGroups.value.filter(volume => volume.capacityLocation.status === 'online'))
const availableBytes = computed(() => onlineVolumes.value.reduce((totalBytes, volume) =>
  totalBytes + calculateAvailableStorageBytes(volume.capacityLocation.free_bytes, storageCatalog.value?.minimum_free_bytes ?? 0, volume.capacityLocation.reserved_bytes), 0))
const unavailableLocations = computed(() => storageCatalog.value?.locations.filter(location => location.status !== 'online') ?? [])
const defaultLocationId = computed(() => storagePolicy.value?.mode === 'priority' ? orderedLocations.value[0]?.id : storagePolicy.value?.preferred_location_id)
const addLocationKey = computed(() => storagePurpose.value === 'assets' ? 'storageAdd' : 'storageAddCache')
const pageTitle = computed(() => {
  if (!storageDraft.value) return t(pageTitles[storagePage.value])
  if (storageDraft.value.isVolumeEdit) return t('storageSpaceSettings')
  return t(storageDraft.value.originalLocation ? 'storageEdit' : addLocationKey.value)
})
const navigationRows = computed(() => {
  const lastBackup = backupHistory.value?.versions[0]
  return (['assets', 'cache', 'compression', 'backups', 'volumes'] as const).map(pageKey => {
    let description: string | undefined
    if (pageKey === 'assets' || pageKey === 'cache') description = t('storageLocationCount', {
      count: storageCatalog.value?.policies.find(policy => policy.purpose === pageKey)?.location_ids.length ?? 0,
    })
    if (pageKey === 'compression' && archiveStatus.value) description = t(archiveStatus.value.automatic ? 'storageAutomaticOn' : 'storageAutomaticOff')
    if (pageKey === 'backups' && backupHistory.value) description = lastBackup
      ? t('storageLatestBackup', { date: new Date(lastBackup.created_at_utc).toLocaleString(locale.value) }) : t('backupEmpty')
    if (pageKey === 'volumes') description = t('storageOnlineCount', { count: onlineVolumes.value.length })
    return { pageKey, description }
  })
})

const archiveEditor = useTemplateRef<InstanceType<typeof ArchiveSettings>>('archiveEditor')
const backupEditor = useTemplateRef<InstanceType<typeof StorageBackups>>('backupEditor')
const confirmDiscard = inject(confirmKey)
const isSettingsBusy = computed(() => isStorageBusy.value || archiveEditor.value?.isArchiveBusy || backupEditor.value?.isBackupBusy)
async function canLeaveStoragePage() {
  if (isSettingsBusy.value || !await canLeaveStorage()) return false
  if (archiveEditor.value?.isPolicyChanged || backupEditor.value?.hasRetentionChanges)
    return !!await confirmDiscard?.(t('storageTitle'), t('storageDiscard'))
  return true
}
function applyStorageRemoval(updatedCatalog: StorageCatalogResponse) {
  storageCatalog.value = updatedCatalog
  refreshStorageUsage()
}
function applyCacheCleanup(locationId: number, remainingNodes: CacheUsageResponse['nodes']) {
  replaceLocationCacheNodes(locationId, remainingNodes)
  void reloadStorageCatalog()
}
async function refreshStoragePage() {
  if (!await canLeaveStoragePage()) return
  refreshStorageUsage()
  await reloadStorageCatalog()
}
defineExpose({ canLeave: canLeaveStoragePage })
watch(storageTarget, () => { locationAction.value = undefined })

function openStoragePage(pageKey: StoragePage) {
  if (pageKey === 'assets' || pageKey === 'cache') storagePurpose.value = pageKey
  storagePage.value = pageKey
  storageFailure.value = undefined
}

async function returnFromStorage() {
  if (storageDraft.value) {
    if (await canLeaveStorage()) {
      cancelLocationEdit()
      if (!storageCatalog.value && storageTarget.value) await reloadStorageCatalog()
    }
  } else if (await canLeaveStoragePage()) {
    if (storagePage.value === 'overview' || (props.isCacheEntry && storagePage.value === 'cache')) emit('back')
    else openStoragePage('overview')
  }
}

function buildStorageLocationMenu(location: StorageLocationResponse): MenuItem[] {
  const actions: MenuItem[] = [{ label: t('storageEdit'), command: () => openLocationEditor(location) }]
  const policy = storagePolicy.value
  if (policy && policy.mode !== 'balanced' && defaultLocationId.value !== location.id && location.status === 'online')
    actions.push({ label: t('storageDefault'), command: () => policy.mode === 'priority'
      ? moveStorageLocation(location.id, 0) : saveStoragePolicy({ preferred_location_id: location.id }) })
  if (location.id !== 1 && location.status !== 'online')
    actions.push({ label: t('storageReconnect'), command: () => selectLocationDirectory(location) })
  if (storagePurpose.value === 'assets' && location.status === 'online')
    actions.push({ label: t('storageMoveAll'), command: () => { locationAction.value = { actionKind: 'migration', locationId: location.id } } })
  if (location.id !== 1) {
    const actionKind = location.status === 'online' ? 'retire' : 'detach'
    actions.push({ separator: true }, { label: t('storageAction_' + actionKind), variant: 'destructive',
      command: () => { locationAction.value = { actionKind, locationId: location.id } } })
  }
  return actions
}
</script>

<template>
  <section class="ap-panel storage-page">
    <StorageActionDialog v-if="locationAction" :owner :storage-action="locationAction.actionKind" :source-location-id="locationAction.locationId"
      @close="locationAction = undefined" @storage-changed="applyStorageRemoval" />
    <ResourceDetailHeader :key="pageTitle" :title="pageTitle" :back-disabled="!!isSettingsBusy" @back="returnFromStorage">
      <template #actions>
        <template v-if="storageTarget && !storageDraft && storagePage !== 'diagnostics' && storagePage !== 'backups'">
          <Button size="icon" icon="icon-[lucide--refresh-cw]" variant="muted-textonly"
            :aria-label="t('refresh')" :disabled="!!isSettingsBusy" @click="refreshStoragePage" />
          <Button v-if="isLocationPage && storageCatalog" size="icon" icon="icon-[lucide--plus]" variant="secondary"
            :aria-label="t(addLocationKey)" :title="t(addLocationKey)" :disabled="isStorageBusy" @click="openLocationEditor()" />
        </template>
      </template>
    </ResourceDetailHeader>
    <div :key="pageTitle" class="ap-scroll-body">
      <InlineFeedback v-if="storageFailure" severity="error" :message="t(storageErrorKey)">
        <RequestReference :error="storageFailure" />
        <Button variant="secondary" :disabled="isStorageBusy" @click="reloadStorageCatalog">{{ t('envReload') }}</Button>
      </InlineFeedback>
      <StorageBackups v-if="storagePage === 'backups' && (storageTarget || owner.state.value.snapshot?.storage.status === 'unavailable')" ref="backupEditor"
        :key="storageTarget?.instanceId ?? 'offline'" :owner :initial-history="storageTarget ? backupHistory : undefined"
        :asset-volume-ids
        @history-changed="backupHistory = $event" />
      <template v-else-if="!storageTarget">
        <p>{{ t('storageNotOpen') }}</p>
        <ResourceNavigationRow :title="t('envStorage')" @click="emit('openLibrary')" />
        <Button v-if="owner.state.value.snapshot?.storage.status === 'unavailable'" variant="secondary" @click="openStoragePage('backups')">{{ t('backupTitle') }}</Button>
      </template>
      <StorageDiagnostics v-else-if="storagePage === 'diagnostics'" :owner />
      <form v-else-if="storageDraft" id="storage-location" @submit.prevent="saveStorageDraft" @keydown.stop>
        <StorageLocationEditor v-model="storageDraft" :storage-catalog :storage-purpose :shared-locations :selected-location :is-duplicate-location :draft-reserved-bytes
          :can-prefer="storagePolicy?.mode !== 'balanced'" :disabled="isStorageBusy || !storageCatalog" @select-directory="selectLocationDirectory()" />
      </form>
      <p v-else-if="!storageCatalog && isStorageBusy" role="status">{{ t('loading') }}</p>
      <template v-else-if="storageCatalog && storagePolicy">
        <small v-if="hasUsageFailure" role="alert">{{ t('storageUsageFailure') }}</small>
        <FormLayout v-if="storagePage === 'overview'">
          <SettingGroup :title="t('storageOverview')">
            <ResourceDetailFields :items="[
              { label: t('storageAssetBytes'), value: assetBytes == null ? null : formatStorageCapacity(assetBytes) },
              { label: t('storageCacheBytes'), value: cacheBytes == null ? null : formatStorageCapacity(cacheBytes) },
              { label: t('storageAvailable'), value: formatStorageCapacity(availableBytes) },
            ]" />
          </SettingGroup>
          <div v-if="unavailableLocations.length || storageFailure || hasUsageFailure" class="ap-line">
            <small v-if="unavailableLocations.length" role="alert">{{ t('storageUnavailableCount', { count: unavailableLocations.length }) }}</small>
            <Button variant="muted-textonly" @click="openStoragePage('diagnostics')">{{ t('storageDiagnostics') }}</Button>
          </div>
          <nav>
            <ResourceNavigationRow v-for="row in navigationRows" :key="row.pageKey" :title="t(pageTitles[row.pageKey])"
              :description="row.description" @click="openStoragePage(row.pageKey)" />
          </nav>
          <details>
            <DisclosureRow>{{ t('settingsAdvanced') }}</DisclosureRow>
            <ResourceNavigationRow :title="t('envStorage')" :description="t('envNextPath')" @click="emit('openLibrary')" />
          </details>
        </FormLayout>
        <ArchiveSettings v-else-if="storagePage === 'compression'" ref="archiveEditor" :key="storageTarget.instanceId" :owner :archive-status
          @archive-changed="archiveStatus = $event" @open-archive="locationAction = { actionKind: 'archive' }" />
        <FormLayout v-else-if="storagePage === 'volumes'">
          <StorageVolumeSummary v-for="volume in volumeGroups" :key="volume.capacityLocation.volume_id" :capacity-location="volume.capacityLocation" is-reserve-visible
            :minimum-free-bytes="storageCatalog.minimum_free_bytes">
            <ResourceNavigationRow :title="t('storageSpaceSettings')" @click="openLocationEditor(volume.capacityLocation, true)" />
          </StorageVolumeSummary>
        </FormLayout>
        <FormLayout v-else>
          <div v-if="storagePurpose === 'cache' && cacheBytes != null" class="ap-line">
            {{ t('storageCacheBytes') }}<output>{{ formatStorageCapacity(cacheBytes) }}</output>
          </div>
          <StorageVolumeSummary v-for="volume in purposeVolumes" :key="volume.capacityLocation.volume_id" :capacity-location="volume.capacityLocation"
            :minimum-free-bytes="storageCatalog.minimum_free_bytes">
            <StorageLocationItem v-for="location in volume.locations" :key="location.id" :location :purpose="storagePurpose"
              :actions="buildStorageLocationMenu(location)" :disabled="isStorageBusy" :is-default="defaultLocationId === location.id"
              :asset-bytes="storagePurpose === 'assets' && archiveStatus ? archiveStatus.location_bytes[location.id] ?? 0 : undefined">
              <StorageCacheUsage v-if="storagePurpose === 'cache'" :owner :storage-location="location" :system-limit="storageCatalog.system_cache_limit_bytes"
                :cache-nodes="cacheBytes == null ? undefined : nodesByLocation.get(location.id) ?? []" @cache-usage-changed="applyCacheCleanup" />
            </StorageLocationItem>
          </StorageVolumeSummary>
          <StorageAllocationSettings v-if="orderedLocations.length > 1" :policy="storagePolicy" :locations="orderedLocations"
            :disabled="isStorageBusy" @save-policy="saveStoragePolicy" @move-location="moveStorageLocation" />
        </FormLayout>
      </template>
    </div>
    <FormActions v-if="storageDraft" :cancel-label="t('cancel')" :cancel-disabled="isStorageBusy" @cancel="returnFromStorage">
      <Button type="submit" form="storage-location" variant="primary" :disabled="!isStorageDraftValid || isStorageBusy || !storageTarget">
        {{ t(storageDraft.originalLocation ? 'save' : 'storageConfirmAdd') }}
      </Button>
    </FormActions>
  </section>
</template>

<style scoped>
.storage-page { display: flex; flex-direction: column; }
.storage-page .ap-scroll-body { flex: 1; padding-bottom: 1rem; }
.storage-page :deep(.ap-setting-group + .ap-setting-group) { margin-top: .5rem; padding-top: 1rem; }
.storage-page :deep(small) { color: var(--muted-foreground); font-size: var(--text-xs, .75rem); line-height: 1rem; }
.storage-page :deep([role="alert"]) { color: var(--destructive); }
nav { border-top: 1px solid var(--border); padding-top: .5rem; }
</style>
