<script setup lang="ts">
import { computed, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import Button from '@comfyorg/design-system/button/Button';
import { ApiError, isRecord, requestJson } from '../../api/client';
import { fetchEquipmentList, fetchOpticalTrains, fetchTrain, type Device, type Train } from '../equipment/api';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { calibrationTypes } from './calibrationTypes';
import { calibrationOption, type CalibrationMaster } from './calibrationOption';
import CaptureFields from './CaptureFields.vue';
import LibraryError from './LibraryError.vue';
import { listProjects } from './projects/api';
import {
    catalogFromForm, frameTypes, type ImportForm,
} from './importForm';
import './assets.css';

const props = defineProps<{ form: ImportForm; disabled?: boolean; nameError?: boolean }>();
const loadError = shallowRef<unknown>();
const { t } = useI18n();
const nameId = useId(), projectId = useId(), frameTypeId = useId(), masterTypeId = useId();
const cameraId = useId(), stateId = useId(), trainSelectId = useId(), filterSelectId = useId(), masterSelectId = useId();

const form = computed(() => props.form);
const grouped = computed(() => form.value.kind === 'subframe_collection');
const capture = computed(() => grouped.value || form.value.kind === 'master_frame');
const purpose = computed(() => grouped.value ? form.value.frameType : form.value.masterType);
const requiresTrain = computed(() => ['light', 'flat'].includes(purpose.value));
const requiresCamera = computed(() => capture.value && !requiresTrain.value && purpose.value !== 'unknown');

type Master = CalibrationMaster;

const candidateRequest = computed(() => {
  const body: Record<string, unknown> = { frame_type: form.value.frameType, equipment_train_id: form.value.trainId || null,
    filter_state: ['unknown', 'none'].includes(form.value.filter) ? form.value.filter : 'selected',
    filter_id: ['unknown', 'none'].includes(form.value.filter) ? null : form.value.filter, selected_master_ids: form.value.masterIds };
  if (!form.value.trainId && form.value.cameraId) body.camera_id = form.value.cameraId;
  return body;
});
const { resource: masters, refresh: refreshMasters } = useResource(computed(() => {
  const body = candidateRequest.value;
  const enabled = grouped.value && calibrationTypes(form.value.frameType).length > 0;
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
      after = value.next || '';
      if (after && cursors.has(after)) throw new ApiError('schema');
      if (after) cursors.add(after);
    } while (after);
    return rows;
  };
}));
const lastCandidates = shallowRef<Master[]>([]);
const calibrationPending = computed(() => form.value.masterIds.length > 0 && masters.value.state !== 'ready');
const ownershipMissing = computed(() => capture.value && (purpose.value === 'unknown' ||
  (requiresTrain.value ? !form.value.trainId : !form.value.cameraId)));
const calibrationRows = computed(() => calibrationTypes(form.value.frameType).map(type => {
  const candidates = lastCandidates.value.filter(master => master.master_type === type);
  return {
    type,
    selected: candidates.find(master => form.value.masterIds.includes(master.id)),
    options: [{ value: '', label: t('assetLibrary.selectCalibration') }, ...candidates.map(master => calibrationOption(master, t))],
  };
}));
watch(masters, result => {
  if (result.state !== 'ready') return;
  lastCandidates.value = result.data;
  const valid = form.value.masterIds.filter(id => result.data.some(row => row.id === id));
  if (valid.length !== form.value.masterIds.length) form.value.masterIds = valid;
});
function selectMaster(type: string, id: string) {
  if (masters.value.state !== 'ready') return;
  const sameType = new Set(lastCandidates.value.filter(item => item.master_type === type).map(item => item.id));
  const otherTypes = form.value.masterIds.filter(item => !sameType.has(item));
  form.value.masterIds = id ? [...otherTypes, id] : otherTypes;
}

const { resource: projects } = useResource(listProjects);
const { resource: trains } = useResource(async signal => {
  const rows: Train[] = [];
  let after: string | null = null;
  do {
    const page = await fetchOpticalTrains({ after: after ?? undefined }, signal);
    rows.push(...page.items);
    after = page.next;
  } while (after);
  return rows;
});
const { resource: cameras } = useResource(async signal => {
  const rows: Device[] = [];
  let after: string | null = null;
  do {
    const page = await fetchEquipmentList({ type: 'camera', after: after ?? undefined }, signal);
    rows.push(...page.items);
    after = page.next;
  } while (after);
  return rows;
});
const train = shallowRef<Train>();
watch(() => form.value.trainId, (id, previousId, cleanup) => {
  if (previousId !== undefined) form.value.filter = 'unknown';
  train.value = undefined;
  if (!id) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  void fetchTrain(id, controller.signal).then(row => {
    if (!controller.signal.aborted) train.value = row;
  }).catch(cause => { if (!controller.signal.aborted) loadError.value = cause; });
}, { immediate: true, flush: 'sync' });
watch(purpose, () => {
  form.value.masterIds = [];
  lastCandidates.value = [];
  form.value.trainId = '';
  form.value.cameraId = '';
});
defineExpose({ catalog: () => catalogFromForm(props.form), pending: computed(() => calibrationPending.value || ownershipMissing.value),
  empty: computed(() => !props.form.name.trim()) });
</script>

<template>
  <div class="ap-import-form">
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.basicInformation') }}</h3>
      <div class="ap-asset-field">
        <label :for="nameId">{{ t('assetLibrary.fields.name') }}</label>
        <div class="ap-asset-field-value">
          <Input :id="nameId" v-model="form.name" maxlength="120" required :disabled="disabled"
            :aria-invalid="nameError || undefined" :aria-describedby="nameError ? 'ap-import-name-error' : 'ap-import-name-hint'" />
          <small id="ap-import-name-hint" class="ap-catalog-meta">{{ t('assetLibrary.uniqueAssetName') }}</small>
          <small v-if="nameError" id="ap-import-name-error" class="ap-asset-field-error">{{ t('errors.ASSET_NAME_CONFLICT') }}</small>
        </div>
      </div>
      <label v-if="grouped" :for="frameTypeId">{{ t('assetLibrary.catalogFields.frame_type') }}
        <ComfySingleSelect :id="frameTypeId" :label="t('assetLibrary.catalogFields.frame_type')" :value="form.frameType" :disabled="disabled"
          :options="frameTypes.map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="form.frameType = $event" />
      </label>
      <label v-if="form.kind === 'master_frame'" :for="masterTypeId">{{ t('assetLibrary.facet.master_type') }}
        <ComfySingleSelect :id="masterTypeId" :label="t('assetLibrary.facet.master_type')" :value="form.masterType" :disabled="disabled"
          :options="['unknown', 'light', 'dark', 'bias', 'dark_flat', 'flat'].map(value => ({ value, label: value === 'light' ? t('assetLibrary.masterPurpose.light') : t('assetLibrary.values.' + value) }))"
          @change="form.masterType = $event" />
      </label>
      <label v-if="grouped && requiresCamera && !form.trainId && cameras.state === 'ready'" :for="cameraId">
        {{ t('assetLibrary.catalogFields.camera_id') }}
        <ComfySingleSelect :id="cameraId" :label="t('assetLibrary.catalogFields.camera_id')" :value="form.cameraId" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...cameras.data.map(row => ({ value: row.id, label: row.name }))]"
          @change="form.cameraId = $event" />
      </label>
      <label v-if="grouped" :for="stateId">{{ t('assetLibrary.fields.calibration_state') }}
        <ComfySingleSelect :id="stateId" :label="t('assetLibrary.fields.calibration_state')" :value="form.calibrationState" :disabled="disabled"
          :options="['unknown', 'uncalibrated', 'calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))"
          @change="form.calibrationState = $event" />
      </label>
    </section>
    <section v-if="form.kind === 'master_frame' && requiresCamera" class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.equipmentAndFilter') }}</h3>
      <label v-if="requiresCamera && !form.trainId && cameras.state === 'ready'" :for="cameraId">
        {{ t('assetLibrary.catalogFields.camera_id') }}
        <ComfySingleSelect :id="cameraId" :label="t('assetLibrary.catalogFields.camera_id')" :value="form.cameraId" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...cameras.data.map(row => ({ value: row.id, label: row.name }))]"
          @change="form.cameraId = $event" />
      </label>
    </section>
    <section v-if="capture && requiresTrain" class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.equipmentAndFilter') }}</h3>
      <label :for="trainSelectId">{{ t('assetLibrary.catalogFields.equipment_train_id') }}
        <ComfySingleSelect :id="trainSelectId" :label="t('assetLibrary.catalogFields.equipment_train_id')" :value="form.trainId" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...(trains.state === 'ready' ? trains.data.filter(item => item.camera_id) : []).map(item => ({ value: item.id, label: item.name }))]"
          @change="form.trainId = $event" />
      </label>
      <dl v-if="train" class="ap-import-equipment">
        <template v-if="train.summary.camera"><dt>{{ t('assetLibrary.catalogFields.camera_id') }}</dt><dd>{{ train.summary.camera }}</dd></template>
        <template v-if="train.summary.primary_optics"><dt>{{ t('assetLibrary.importCompact.primaryOptics') }}</dt><dd>{{ train.summary.primary_optics }}</dd></template>
        <template v-for="item in train.summary.accessories" :key="item"><dt>{{ t('assetLibrary.importCompact.accessory') }}</dt><dd>{{ item }}</dd></template>
        <template v-for="item in train.summary.others" :key="item"><dt>{{ t('assetLibrary.importCompact.otherEquipment') }}</dt><dd>{{ item }}</dd></template>
      </dl>
      <label :for="filterSelectId">{{ t('assetLibrary.fields.filter') }}
        <ComfySingleSelect :id="filterSelectId" :label="t('assetLibrary.fields.filter')" :value="form.filter" :disabled="disabled || !form.trainId"
          :options="[{ value: 'unknown', label: t('assetLibrary.values.unknown') }, { value: 'none', label: t('assetLibrary.noFilter') }, ...(train?.filter_ids ?? []).map((id, index) => ({ value: id, label: train?.components?.find(item => item.id === id)?.name ?? train?.summary.filters[index] ?? id }))]"
          @change="form.filter = $event" />
      </label>
    </section>
    <CaptureFields v-if="capture" v-model="form.parameters" @binning-confirmed="form.binningConfirmed = true" />
    <small v-if="ownershipMissing" class="ap-catalog-meta">{{ t('assetLibrary.importOwnershipRequired') }}</small>
    <section v-if="grouped && calibrationRows.length" class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.calibration') }}</h3>
      <template v-if="masters.state === 'error'">
        <LibraryError :error="masters.error" />
        <p v-if="calibrationPending" role="status" class="ap-catalog-meta">{{ t('assetLibrary.calibrationRefreshRequired') }}</p>
        <div class="ap-assets-toolbar">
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
          <small v-if="masters.state === 'ready' && row.options.length === 1" class="ap-catalog-meta">{{ t('assetLibrary.noMatchingMasters') }}</small>
        </div>
      </div>
    </section>
    <LibraryError v-if="loadError" :error="loadError" />
    <section class="ap-asset-section ap-asset-fields">
      <label>{{ t('assetLibrary.fields.notes') }}<Textarea v-model="form.notes" maxlength="4000" :rows="2" :disabled="disabled" /></label>
    </section>
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.importProjectSection') }}</h3>
      <LibraryError v-if="projects.state === 'error'" :error="projects.error" />
      <label v-if="projects.state === 'ready'" :for="projectId">{{ t('assetLibrary.importProject') }}
        <ComfySingleSelect :id="projectId" :label="t('assetLibrary.importProject')" :value="form.projectId" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...projects.data.map(item => ({ value: item.id, label: item.name }))]"
          @change="form.projectId = $event" />
      </label>
    </section>
  </div>
</template>

