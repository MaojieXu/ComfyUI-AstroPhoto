<script setup lang="ts">
import { computed, inject, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { createStorageService } from '@/api/storage/storageService'
import type { StorageActionKind, StorageActionRequest, StorageCatalogResponse, StorageImpactResponse } from '@/api/storage/storageTypes'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { calculateAvailableStorageBytes, formatStorageCapacity } from '@/shared/storageCapacity'
import { Button, SingleSelect } from '@/shared/ui'
import { useHostNotifications } from '@/host/notifications'
import { confirmKey } from '@/host/types'
import ResourceDialog from '@/shared/components/ResourceDialog.vue'
import RequestReference from './RequestReference.vue'

const props = defineProps<{
  owner: ReturnType<typeof useRuntimeStatus>
  storageAction: StorageActionKind
  sourceLocationId?: number
  selectedAssetIds?: number[]
}>()
const emit = defineEmits<{ close: []; storageChanged: [updatedCatalog: StorageCatalogResponse]; operationAccepted: [operationId: number] }>()
const { t } = useI18n()
const notify = useHostNotifications()
const confirmLocationRemoval = inject(confirmKey, undefined)
const isReviewDialogOpen = ref(props.storageAction !== 'retire' || !confirmLocationRemoval)
const storageTarget = props.owner.availableStorageTarget('storage_management')
const requestController = new AbortController()
const storageService = storageTarget && createStorageService(props.owner.client, storageTarget, requestController.signal)
const storageCatalog = shallowRef<StorageCatalogResponse>()
const reviewedImpact = shallowRef<StorageImpactResponse>()
const actionFailure = shallowRef<unknown>()
const destinationId = ref<number>()
const isSubmitting = ref(false)
const isReviewing = ref(false)
const requestKey = crypto.randomUUID()
const locationEntries = computed(() => storageCatalog.value?.locations ?? [])
const sourceLocation = computed(() => locationEntries.value.find(locationEntry => locationEntry.id === props.sourceLocationId))
const destinationOptions = computed(() => {
  const enabledLocationIds = new Set(storageCatalog.value?.policies.find(policyEntry => policyEntry.purpose === 'assets')?.location_ids)
  return locationEntries.value.filter(locationEntry => enabledLocationIds.has(locationEntry.id)
    && locationEntry.status === 'online' && locationEntry.id !== props.sourceLocationId)
    .map(locationEntry => ({ name: locationEntry.name + ' · ' + t('storageFree', {
      size: formatStorageCapacity(calculateAvailableStorageBytes(locationEntry.free_bytes, storageCatalog.value?.minimum_free_bytes ?? 0, locationEntry.reserved_bytes)),
    }), value: String(locationEntry.id) }))
})
const requestSelection = computed<StorageActionRequest>(() => ({
  action: props.storageAction,
  asset_ids: props.selectedAssetIds,
  storage_location_id: props.selectedAssetIds?.length ? undefined : props.sourceLocationId,
  destination_location_id: destinationId.value,
}))
const isRetirement = computed(() => props.storageAction === 'retire' || props.storageAction === 'detach')
const isSharedLocation = computed(() => isRetirement.value && storageCatalog.value?.policies.every(
  policy => policy.location_ids.includes(props.sourceLocationId!)))
const storageActionTitle = computed(() => t('storageAction_' + props.storageAction))
const hasAffectedFiles = computed(() => !!(reviewedImpact.value?.asset_count || reviewedImpact.value?.file_count || reviewedImpact.value?.total_bytes))
let reviewGeneration = 0
function closeActionDialog() {
  if (!isSubmitting.value) emit('close')
}
watch(() => props.owner.state.value, () => {
  if (props.owner.state.value.phase !== 'loading' && props.owner.availableStorageTarget('storage_management') !== storageTarget) {
    requestController.abort()
    emit('close')
  }
})
async function inspectStorageAction() {
  if (!storageService || isSubmitting.value) return
  const currentRevision = ++reviewGeneration
  reviewedImpact.value = undefined
  actionFailure.value = undefined
  isReviewing.value = true
  try {
    const currentCatalog = await storageService.readStorageCatalog()
    if (requestController.signal.aborted || currentRevision !== reviewGeneration) return
    storageCatalog.value = currentCatalog
    if (props.storageAction === 'migration' && !destinationId.value) {
      if (!destinationOptions.value.length) return
      destinationId.value = Number(destinationOptions.value[0].value)
    }
    const storageImpact = await storageService.inspectStorageAction(requestSelection.value)
    if (requestController.signal.aborted || currentRevision !== reviewGeneration) return
    reviewedImpact.value = storageImpact
    if (!isReviewDialogOpen.value && confirmLocationRemoval && sourceLocation.value && storageImpact.confirmation
      && !isSharedLocation.value && !hasAffectedFiles.value && !storageImpact.blockers.length
      && !storageImpact.operations.length && !Object.keys(storageImpact.skipped).length) {
      const locationSummary = sourceLocation.value.name + ' · ' + sourceLocation.value.path
      const isRemovalConfirmed = await confirmLocationRemoval(storageActionTitle.value, locationSummary + '\n\n' + t('storageEffect_retire'))
      if (requestController.signal.aborted || currentRevision !== reviewGeneration) return
      if (!isRemovalConfirmed) return closeActionDialog()
      await submitStorageAction()
      if (!actionFailure.value) return
    }
    isReviewDialogOpen.value = true
  } catch (reviewError) {
    if (currentRevision === reviewGeneration && !requestController.signal.aborted) {
      actionFailure.value = reviewError
      reviewedImpact.value = undefined
      isReviewDialogOpen.value = true
    }
  } finally {
    if (currentRevision === reviewGeneration) isReviewing.value = false
  }
}
async function submitStorageAction() {
  const confirmationToken = reviewedImpact.value?.confirmation
  if (!storageService || !confirmationToken || isSubmitting.value || props.owner.availableStorageTarget('storage_management') !== storageTarget) return
  isSubmitting.value = true
  actionFailure.value = undefined
  try {
    if (isRetirement.value) {
      if (!sourceLocation.value) throw new Error('Storage location unavailable')
      const updatedCatalog = await storageService.removeStorageLocation(sourceLocation.value.id, sourceLocation.value.version, props.storageAction === 'detach', confirmationToken)
      if (requestController.signal.aborted) return
      emit('storageChanged', updatedCatalog)
    } else {
      const storageReceipt = await storageService.submitStorageAction(requestSelection.value, confirmationToken, requestKey)
      if (requestController.signal.aborted) return
      emit('operationAccepted', storageReceipt.operation_id)
      notify?.('success', t('assetSeeTask', { id: storageReceipt.operation_id }))
    }
    emit('close')
  } catch (submitError) {
    actionFailure.value = submitError
    reviewedImpact.value = undefined
  } finally {
    isSubmitting.value = false
  }
}
onMounted(inspectStorageAction)
onUnmounted(() => requestController.abort())
</script>

<template>
  <ResourceDialog :open="isReviewDialogOpen" :title="storageActionTitle" :close-label="t('close')" :is-close-disabled="isSubmitting" @close="closeActionDialog">
    <p v-if="sourceLocation" class="location-summary">{{ sourceLocation.name }} · {{ sourceLocation.path }}</p>
    <template v-if="storageAction === 'migration'">
      <label for="storage-destination">{{ t('storageDestination') }}</label>
      <SingleSelect v-if="destinationOptions.length" id="storage-destination" :options="destinationOptions"
        :model-value="String(destinationId)" :disabled="isSubmitting || isReviewing" :accessible-label="t('storageDestination')"
        @update:model-value="destinationId = Number($event); inspectStorageAction()" />
      <p v-else-if="storageCatalog">{{ t('storageNoDestination') }}</p>
    </template>
    <p v-if="isReviewing" role="status">{{ t('loading') }}</p>
    <section v-if="reviewedImpact">
      <p v-if="hasAffectedFiles">{{ t('storageScope', { count: reviewedImpact.asset_count, files: reviewedImpact.file_count, size: formatStorageCapacity(reviewedImpact.total_bytes) }) }}</p>
      <p v-for="(assetCount, locationKey) in reviewedImpact.locations" :key="locationKey">
        {{ locationEntries.find(locationEntry => locationEntry.id === Number(locationKey))?.name }} · {{ assetCount }}
      </p>
      <p v-if="!reviewedImpact.blockers.length">{{ t('storageEffect_' + storageAction) }}</p>
      <p v-if="isSharedLocation" role="alert">{{ t('storageRemoveBoth') }}</p>
      <p v-for="(skippedIds, reasonKey) in reviewedImpact.skipped" :key="reasonKey">{{ t('storageSkip_' + reasonKey) }} · {{ skippedIds.length }}</p>
      <p v-for="blockerKey in reviewedImpact.blockers" :key="blockerKey" role="alert">{{ t('storageBlock_' + blockerKey) }}</p>
      <p v-if="reviewedImpact.operations.length">{{ t('tasks') }} · {{ reviewedImpact.operations.join(', ') }}</p>
    </section>
    <p v-if="actionFailure" role="alert">{{ t('storageConflict') }} <RequestReference :error="actionFailure" /></p>
    <template #actions>
      <Button variant="muted-textonly" :disabled="isSubmitting" @click="closeActionDialog">{{ t('cancel') }}</Button>
      <Button v-if="actionFailure" variant="secondary" :disabled="isSubmitting" @click="inspectStorageAction">{{ t('storageRecheck') }}</Button>
      <Button v-else :disabled="isSubmitting || isReviewing || !reviewedImpact?.confirmation" :variant="isRetirement ? 'destructive' : 'primary'"
        @click="submitStorageAction">{{ storageActionTitle }}</Button>
    </template>
  </ResourceDialog>
</template>

<style scoped>
p { margin: .5rem 0 0; overflow-wrap: anywhere; }
.location-summary { color: var(--muted-foreground); user-select: text; }
label { display: block; margin-block: .75rem .25rem; }
[role="alert"] { color: var(--destructive); }
</style>
