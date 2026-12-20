<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { ApiError, isRecord, requestJson } from '../../api/client';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { calibrationTypes } from './calibrationTypes';
import { calibrationOption, type CalibrationMaster } from './calibrationOption';
import LibraryError from './LibraryError.vue';
import { captureKeys, catalogFromForm, type ImportForm } from './importForm';

const props = defineProps<{ form: ImportForm; disabled?: boolean }>();
const { t } = useI18n();
const form = computed(() => props.form);
const masterSelectId = useId();
const removed = ref(false);
const emptyReason = ref('');
type Master = CalibrationMaster;

const candidateRequest = computed(() => {
  const body: Record<string, unknown> = { frame_type: form.value.frameType, equipment_train_id: form.value.trainId || null,
    filter_state: ['unknown', 'none'].includes(form.value.filter) ? form.value.filter : 'selected',
    filter_id: ['unknown', 'none'].includes(form.value.filter) ? null : form.value.filter, selected_master_ids: form.value.masterIds };
  if (!form.value.trainId && form.value.cameraId) body.camera_id = form.value.cameraId;
  const values = catalogFromForm(form.value);
  for (const key of captureKeys) if (values[key] != null) body[key] = values[key];
  return body;
});
const { resource: masters, refresh: refreshMasters } = useResource(computed(() => {
  const body = candidateRequest.value;
  const enabled = calibrationTypes(form.value.frameType).length > 0;
  return async (signal: AbortSignal) => {
    if (!enabled) return [];
    const rows: Master[] = []; const cursors = new Set<string>(); const ids = new Set<string>(); let after = '';
    do {
      const value = await requestJson('/astrophoto/v1/catalog/calibration-candidates?' + new URLSearchParams({ limit: '100', ...(after ? { after } : {}) }), 'POST', body, signal);
      if (!isRecord(value) || !Array.isArray(value.items) || !(value.next === null || typeof value.next === 'string') ||
        !value.items.every(item => isRecord(item) && typeof item.id === 'string' && typeof item.name === 'string' &&
          typeof item.master_type === 'string')) throw new ApiError('schema');
      for (const item of value.items as Master[]) {
        if (ids.has(item.id)) throw new ApiError('schema');
        ids.add(item.id); rows.push(item);
      }
      if (!signal.aborted && !after) emptyReason.value = typeof value.empty_reason === 'string' ? value.empty_reason : '';
      after = value.next || '';
      if (after && cursors.has(after)) throw new ApiError('schema');
      if (after) cursors.add(after);
    } while (after);
    return rows;
  };
}));
const lastCandidates = shallowRef<Master[]>([]);
const calibrationPending = computed(() => form.value.masterIds.length > 0 && masters.value.state !== 'ready');
const calibrationRows = computed(() => calibrationTypes(form.value.frameType).map(type => {
  const candidates = lastCandidates.value.filter(master => master.master_type === type);
  return {
    type,
    selected: candidates.find(master => form.value.masterIds.includes(master.id)),
    options: [{ value: '', label: t('assetLibrary.selectCalibration') }, ...candidates.map(master => calibrationOption(master, t))],
  };
}));
watch([() => form.value.trainId, () => form.value.cameraId, () => form.value.frameType], () => {
  lastCandidates.value = [];
}, { flush: 'sync' });
watch(masters, result => {
  if (result.state !== 'ready') return;
  lastCandidates.value = result.data;
  const valid = form.value.masterIds.filter(id => result.data.some(row => row.id === id));
  if (valid.length !== form.value.masterIds.length) {
    removed.value = true;
    form.value.masterIds = valid;
  }
});
function selectMaster(type: string, id: string) {
  if (masters.value.state !== 'ready') return;
  removed.value = false;
  const sameType = new Set(lastCandidates.value.filter(item => item.master_type === type).map(item => item.id));
  const otherTypes = form.value.masterIds.filter(item => !sameType.has(item));
  form.value.masterIds = id ? [...otherTypes, id] : otherTypes;
}


defineExpose({ pending: calibrationPending });
</script>

<template>
  <p v-if="removed" role="status">{{ t('assetLibrary.invalidatedMasters') }}</p>
    <section v-if="calibrationRows.length" class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.calibration') }}</h3>
      <template v-if="masters.state === 'error'">
        <LibraryError :error="masters.error" />
        <p v-if="calibrationPending" role="status" class="ap-catalog-meta">{{ t('assetLibrary.calibrationRefreshRequired') }}</p>
        <div class="ap-assets-toolbar">
          <Button v-if="calibrationPending" type="button" variant="textonly" size="md" @click="form.masterIds = []">{{ t('assetLibrary.clearMasters') }}</Button>
          <Button type="button" variant="secondary" size="md" @click="refreshMasters">{{ t('actions.retry') }}</Button>
        </div>
      </template>
      <div v-for="row in calibrationRows" :key="row.type" class="ap-asset-field">
        <label :for="masterSelectId + '-' + row.type">{{ t('assetLibrary.values.' + row.type) }}</label>
        <div class="ap-asset-field-value">
          <ComfySingleSelect :id="masterSelectId + '-' + row.type" :label="t('assetLibrary.values.' + row.type)"
            :value="row.selected?.id ?? ''" :options="row.options"
            :disabled="disabled || masters.state !== 'ready' || row.options.length === 1"
            @change="selectMaster(row.type, $event)" />
          <small v-if="masters.state === 'ready' && row.options.length === 1" class="ap-catalog-meta">{{ emptyReason === 'missing_camera' || emptyReason === 'missing_group' ? t('assetLibrary.importOwnershipRequired') : t('assetLibrary.noMatchingMasters') }}</small>
        </div>
      </div>
    </section>
</template>
