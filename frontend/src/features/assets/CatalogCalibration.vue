<script setup lang="ts">
import Button from '@comfyorg/design-system/button/Button';
import { computed, ref, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import { ApiError, getJson, isRecord, requestJson } from '../../api/client';
import { allCatalogRows, type CalibrationComparison } from './api';
import { useResource } from '../../shared/useResource';
import { DetailAccordion } from '../library/components/DetailAccordion';
import LibraryError from './LibraryError.vue';
import RetryCalibrationBinding from './RetryCalibrationBinding.vue';

const props = defineProps<{ id: string }>();
const { t } = useI18n();
const error = shallowRef<unknown>();
const busy = ref(false);
const choosing = ref('');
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
    const allowed = collection.frame_type === 'light' ? ['dark', 'bias', 'flat'] :
      collection.frame_type === 'flat' ? ['bias', 'dark_flat'] :
      ['dark', 'dark_flat'].includes(collection.frame_type) ? ['bias'] : [];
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
function reload() { choosing.value = ''; refresh(); }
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
  <DetailAccordion v-if="resource.state === 'ready'" :title="t('assetLibrary.master')">
    <div v-for="type in resource.data.allowed" :key="type" class="ap-calibration-type">
      <strong>{{ t('assetLibrary.values.' + type) }}</strong>
      <div v-for="row in resource.data.assigned.filter(item => item.master_type === type)" :key="row.id">{{ row.name }} <Button type="button" class="ap-native-button" variant="textonly" size="md" :disabled="busy" @click="unlink(row.id)">{{ t('assetLibrary.remove') }}</Button></div>
        <Button type="button" class="ap-native-button" variant="secondary" size="md" @click="choosing = choosing === type ? '' : type">{{ t('assetLibrary.selectCalibration') }}</Button>
        <template v-if="choosing === type">
        <p v-if="!resource.data.candidates.some(item => item.master_type === type)" class="ap-catalog-meta">{{ t('assetLibrary.noMatchingMasters') }}</p>
        <div v-for="row in resource.data.candidates.filter(item => item.master_type === type)" :key="row.id">
          <span>{{ row.name }}</span>
          <p class="ap-catalog-meta">{{ Object.values(row.comparison.fields).some(field => field.status === 'difference') ? t('assetLibrary.comparison.difference') : Object.values(row.comparison.fields).some(field => field.status === 'unknown') ? t('assetLibrary.comparison.unknown') : t('assetLibrary.comparison.match') }}</p>
          <div v-for="(field, key) in row.comparison.fields" :key="key" class="ap-catalog-meta"><template v-if="field.status !== 'match'">{{ t('assetLibrary.catalogFields.' + key, key) }}: {{ t('assetLibrary.comparison.' + field.status) }}</template></div>
          <p v-for="warning in row.comparison.warnings || []" :key="warning" class="ap-catalog-meta">{{ t('assetLibrary.calibrationWarnings.' + warning) }}</p>
          <p v-if="row.comparison.bias_exposure_seconds != null" class="ap-catalog-meta">{{ t('assetLibrary.catalogFields.exposure_seconds') }}: {{ row.comparison.bias_exposure_seconds }}</p>
          <RetryCalibrationBinding :collection-id="id" :master-ids="[row.id]" :previous-master="row.comparison.previous_master_name" new-binding @changed="reload" />
        </div>
        </template>
    </div>
    <LibraryError v-if="error" :error="error" />
  </DetailAccordion>
  <LibraryError v-else-if="resource.state === 'error'" :error="resource.error" :retry="refresh" />
</template>
