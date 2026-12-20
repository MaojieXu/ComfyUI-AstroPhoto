<script setup lang="ts">
import Button from '@comfyorg/design-system/button/Button';
import { computed, ref, shallowRef, useId } from 'vue';
import { useI18n } from 'vue-i18n';
import { ApiError, getJson, isRecord, requestJson } from '../../api/client';
import { allCatalogRows } from './api';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { calibrationTypes } from './calibrationTypes';
import { calibrationOption, type CalibrationMaster } from './calibrationOption';
import LibraryError from './LibraryError.vue';
import RetryCalibrationBinding from './RetryCalibrationBinding.vue';

const props = defineProps<{ id: string }>();
const { t } = useI18n();
const error = shallowRef<unknown>();
const busy = ref(false);
const selectedMasterId = ref('');
const selectId = useId();
const path = computed(() => '/astrophoto/v1/catalog/subframe_collection/' + encodeURIComponent(props.id));
const { resource, refresh } = useResource(computed(() => {
  const endpoint = path.value;
  return async (signal: AbortSignal) => {
    const collection = await getJson(endpoint, signal);
    if (!isRecord(collection) || typeof collection.frame_type !== 'string' ||
        !['light', 'dark', 'flat', 'bias', 'dark_flat', 'unknown'].includes(collection.frame_type) ||
        !Array.isArray(collection.master_ids) || !collection.master_ids.every(id => typeof id === 'string' && id)) throw new ApiError('schema');
    const masterIds = collection.master_ids as string[];
    const allowed = calibrationTypes(collection.frame_type);
    const mastersPath = '/astrophoto/v1/catalog/calibration_master';
    const valid = (row: Record<string, unknown>) => typeof row.master_type === 'string';
    const [assigned, candidates] = await Promise.all([
      masterIds.length ? getJson(endpoint + '/bindings', signal) : { items: [] },
      allCatalogRows<CalibrationMaster>(mastersPath + '?collection=' + encodeURIComponent(props.id), signal, valid),
    ]);
    if (!isRecord(assigned) || !Array.isArray(assigned.items) ||
      !assigned.items.every(row => isRecord(row) && typeof row.id === 'string' &&
        typeof row.name === 'string' && valid(row))) throw new ApiError('schema');
    return { allowed, assigned: assigned.items as CalibrationMaster[], candidates };
  };
}));
const rows = computed(() => {
  if (resource.value.state !== 'ready') return [];
  const { allowed, assigned, candidates } = resource.value.data;
  return allowed.map(type => {
    const bound = assigned.find(master => master.master_type === type);
    const available = candidates.filter(master => master.master_type === type);
    return {
      type, bound, available,
      candidate: available.find(master => master.id === selectedMasterId.value),
      options: [
        bound ? { value: bound.id, label: bound.name } : { value: '', label: t('assetLibrary.selectCalibration') },
        ...available.map(master => calibrationOption(master, t)),
      ],
    };
  });
});
function reload() { selectedMasterId.value = ''; refresh(); }
async function unlink(master: string) {
  busy.value = true;
  error.value = undefined;
  try {
    await requestJson(path.value + '/bindings/' + encodeURIComponent(master), 'DELETE');
    reload();
  } catch (cause) {
    error.value = cause;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section v-if="resource.state === 'ready'" class="ap-asset-section ap-asset-fields">
    <h3>{{ t('assetLibrary.master') }}</h3>
    <div v-for="row in rows" :key="row.type" class="ap-asset-field">
      <label :for="selectId + '-' + row.type">{{ t('assetLibrary.values.' + row.type) }}</label>
      <div class="ap-asset-field-value">
        <ComfySingleSelect :id="selectId + '-' + row.type" :label="t('assetLibrary.values.' + row.type)"
          :value="row.candidate?.id ?? row.bound?.id ?? ''" :options="row.options"
          :disabled="busy || !row.available.length" @change="selectedMasterId = $event" />
        <small v-if="!row.bound && !row.available.length" class="ap-catalog-meta">{{ t('assetLibrary.noMatchingMasters') }}</small>
        <div v-if="row.candidate" class="ap-assets-form">
          <RetryCalibrationBinding :key="row.candidate.id" :collection-id="id" :master-ids="[row.candidate.id]"
            new-binding @busy-change="busy = $event" @changed="reload" />
        </div>
        <Button v-else-if="row.bound" type="button" class="ap-calibration-unlink" variant="textonly" size="md"
          :disabled="busy" @click="unlink(row.bound.id)">{{ t('assetLibrary.remove') }}</Button>
      </div>
    </div>
    <LibraryError v-if="error" :error="error" />
  </section>
  <LibraryError v-else-if="resource.state === 'error'" :error="resource.error" :retry="refresh" />
</template>
