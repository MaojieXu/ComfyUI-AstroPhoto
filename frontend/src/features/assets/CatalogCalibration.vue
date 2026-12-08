<script setup lang="ts">
import Button from '@comfyorg/design-system/button/Button';
import { computed, ref, shallowRef, useId } from 'vue';
import { useI18n } from 'vue-i18n';
import { ApiError, getJson, isRecord, requestJson } from '../../api/client';
import { allCatalogRows, type CalibrationComparison } from './api';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { calibrationTypes } from './calibrationTypes';
import LibraryError from './LibraryError.vue';
import RetryCalibrationBinding from './RetryCalibrationBinding.vue';

const props = defineProps<{ id: string }>();
const { t } = useI18n();
const error = shallowRef<unknown>();
const busy = ref(false);
const selectedMasterId = ref('');
const selectId = useId();
const path = computed(() => '/astrophoto/v1/catalog/subframe_collection/' + encodeURIComponent(props.id));
type Master = { id: string; name: string; master_type: string };
const { resource, refresh } = useResource(computed(() => {
  const endpoint = path.value;
  return async (signal: AbortSignal) => {
    const collection = await getJson(endpoint, signal);
    if (!isRecord(collection) || typeof collection.frame_type !== 'string' ||
        !['light', 'dark', 'flat', 'bias', 'dark_flat', 'unknown'].includes(collection.frame_type) ||
        !Array.isArray(collection.master_ids) || !collection.master_ids.every(id => typeof id === 'string' && id)) throw new ApiError('schema');
    const masterIds = collection.master_ids as string[];
    const masters = await allCatalogRows<Master>('/astrophoto/v1/catalog/calibration_master', signal,
      row => typeof row.master_type === 'string' && ['dark', 'bias', 'dark_flat', 'flat'].includes(row.master_type));
    const masterIndex = new Map(masters.map(master => [master.id, master]));
    if (masterIds.some(id => !masterIndex.has(id))) throw new ApiError('REVISION_CONFLICT');
    const allowed = calibrationTypes(collection.frame_type);
    const candidates = masters.filter(row => allowed.includes(row.master_type) && !masterIds.includes(row.id));
    const comparisons: CalibrationComparison[] = [];
    for (let start = 0; start < candidates.length; start += 1000) {
      const requested = candidates.slice(start, start + 1000).map(row => row.id);
      const preview = await requestJson(endpoint + '/bindings', 'POST', { master_ids: requested, preview: true }, signal);
      if (!isRecord(preview) || !Array.isArray(preview.items) || preview.items.length !== requested.length ||
          !preview.items.every(item => isRecord(item) && typeof item.id === 'string' && requested.includes(item.id) &&
            isRecord(item.fields) && Object.keys(item.fields).length > 0 && Object.values(item.fields).every(field => isRecord(field) && typeof field.status === 'string' &&
              ['match', 'difference', 'unknown'].includes(field.status) && 'actual' in field && 'expected' in field)) ||
          new Set(preview.items.map(item => item.id)).size !== requested.length) throw new ApiError('schema');
      comparisons.push(...preview.items as CalibrationComparison[]);
    }
    const rank = (item: CalibrationComparison) => Object.values(item.fields).some(field => field.status === 'difference') ? 2 : Object.values(item.fields).some(field => field.status === 'unknown') ? 1 : 0;
    const compared = candidates.map(row => ({ ...row, comparison: comparisons.find(item => item.id === row.id)! })).sort((a, b) => rank(a.comparison) - rank(b.comparison));
    return {
      allowed,
      assigned: masters.filter(row => masterIds.includes(row.id)),
      candidates: compared,
    };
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
        ...available.map(master => ({ value: master.id, label: master.name })),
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
          <p class="ap-catalog-meta">{{ Object.values(row.candidate.comparison.fields).some(field => field.status === 'difference') ? t('assetLibrary.comparison.difference') : Object.values(row.candidate.comparison.fields).some(field => field.status === 'unknown') ? t('assetLibrary.comparison.unknown') : t('assetLibrary.comparison.match') }}</p>
          <div v-for="(field, key) in row.candidate.comparison.fields" :key="key" class="ap-catalog-meta"><template v-if="field.status !== 'match'">{{ t('assetLibrary.catalogFields.' + key, key) }}: {{ t('assetLibrary.comparison.' + field.status) }} ({{ field.actual ?? t('assetLibrary.values.unknown') }} / {{ field.expected ?? t('assetLibrary.values.unknown') }})</template></div>
          <p v-for="warning in row.candidate.comparison.warnings || []" :key="warning" class="ap-catalog-meta">{{ t('assetLibrary.calibrationWarnings.' + warning) }}</p>
          <p v-if="row.candidate.comparison.bias_exposure_seconds != null" class="ap-catalog-meta">{{ t('assetLibrary.catalogFields.exposure_seconds') }}: {{ row.candidate.comparison.bias_exposure_seconds }}</p>
          <RetryCalibrationBinding :key="row.candidate.id" :collection-id="id" :master-ids="[row.candidate.id]"
            new-binding @busy-change="busy = $event" @changed="reload" />
        </div>
        <Button v-else-if="row.bound" type="button" class="ap-native-button ap-calibration-unlink" variant="textonly" size="md"
          :disabled="busy" @click="unlink(row.bound.id)">{{ t('assetLibrary.remove') }}</Button>
      </div>
    </div>
    <LibraryError v-if="error" :error="error" />
  </section>
  <LibraryError v-else-if="resource.state === 'error'" :error="resource.error" :retry="refresh" />
</template>
