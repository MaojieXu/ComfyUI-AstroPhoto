<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, SingleSelect } from '@/shared/ui'
import FormItem from '@/shared/components/FormItem.vue'
import type { AssetImportFlow } from '../composables/useAssetImport'

const props = defineProps<{ flow: AssetImportFlow }>()
const { t } = useI18n()
const areUnitChoicesVisible = ref(false)
const locationOptions = computed(() => props.flow.plan?.locations?.filter(storageLocation => storageLocation.online)
  .map(storageLocation => ({ name: storageLocation.name, value: String(storageLocation.id) })) ?? [])
const assignedLocationIds = computed(() => new Set(props.flow.importDestinations?.map(storageTarget => storageTarget.storage_location_id)))
const unitNamesByIndex = computed(() => {
  const sequenceUnits = [...new Map(props.flow.activeItems.map(importEntry => [importEntry.unit_index, importEntry])).values()]
  return new Map(sequenceUnits.map((importEntry, unitPosition) => [
    importEntry.unit_index,
    props.flow.mediaType === 'sequence'
      ? (unitPosition === 0 ? props.flow.name : props.flow.itemNames[importEntry.unit_index]) || importEntry.asset_name
      : props.flow.itemNames[importEntry.source_index] || importEntry.asset_name || importEntry.name,
  ]))
})
</script>

<template>
  <section v-if="flow.importDestinations?.length" class="destinations">
    <FormItem v-if="(flow.plan?.locations?.length ?? 0) > 1" id="batch-destination" v-slot="{ control: locationControl }" :label="t('storageImportTarget')">
      <SingleSelect v-bind="locationControl" :options="locationOptions" :disabled="flow.busy" :accessible-label="t('storageImportTarget')"
        :model-value="assignedLocationIds.size === 1 ? String(flow.importDestinations[0].storage_location_id) : ''"
        :placeholder="t('storageSplit')" @update:model-value="flow.selectImportLocation(Number($event))" />
    </FormItem>
    <small v-else-if="flow.plan?.append_to || flow.plan?.locations?.[0]?.online === false">
      {{ t('storageImportTarget') }} · {{ flow.plan.locations?.[0]?.name }}
    </small>
    <small v-if="flow.plan?.size_warning">{{ t('storageSizeWarning') }}</small>
    <Button v-if="flow.importDestinations.length > 1 && locationOptions.length > 1 && assignedLocationIds.size === 1" size="sm" variant="muted-textonly"
      @click="areUnitChoicesVisible = !areUnitChoicesVisible">{{ t('storageSplit') }}</Button>
    <template v-if="areUnitChoicesVisible || assignedLocationIds.size > 1">
      <FormItem v-for="storageTarget in flow.importDestinations" :id="'destination-' + storageTarget.unit_index" :key="storageTarget.unit_index"
        v-slot="{ control: destinationControl }" :label="unitNamesByIndex.get(storageTarget.unit_index) ?? ''">
        <SingleSelect v-bind="destinationControl" :options="locationOptions" :disabled="flow.busy" :accessible-label="t('storageImportTarget')"
          :model-value="String(storageTarget.storage_location_id)" @update:model-value="flow.selectImportLocation(Number($event), storageTarget.unit_index)" />
      </FormItem>
    </template>
    <Button v-if="flow.importError || !locationOptions.length" size="sm" variant="secondary" :disabled="flow.busy" @click="flow.refreshImportLocations()">
      {{ t('storageRecheck') }}
    </Button>
  </section>
</template>

<style scoped>
.destinations { display: grid; gap: .5rem; }
small { color: var(--muted-foreground); }
</style>
