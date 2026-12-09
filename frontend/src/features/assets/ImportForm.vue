<script setup lang="ts">
import { computed, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import Button from '@comfyorg/design-system/button/Button';
import { ApiError, getJson, isRecord, requestJson } from '../../api/client';
import { fetchEquipmentList, fetchOpticalTrains, fetchTrain, type Device, type Train } from '../equipment/api';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { calibrationTypes } from './calibrationTypes';
import CaptureFields from './CaptureFields.vue';
import LibraryError from './LibraryError.vue';
import CameraPresetSelect from './CameraPresetSelect.vue';
import { listProjects } from './projects/api';
import {
    captureKeys, catalogFromForm, frameTypes, numericKeys, type ImportForm,
} from './importForm';
import './assets.css';

const props = defineProps<{ form: ImportForm; disabled?: boolean; nameError?: boolean }>();
const loadError = shallowRef<unknown>();
const { t } = useI18n();
const nameId = useId(), projectId = useId(), frameTypeId = useId(), masterTypeId = useId(), biasCalibrationId = useId();
const sourceId = useId(), cameraId = useId(), stateId = useId(), trainSelectId = useId(), filterSelectId = useId(), masterSelectId = useId();

const form = computed(() => props.form);
const grouped = computed(() => form.value.kind === 'subframe_collection');
const capture = computed(() => grouped.value || form.value.kind === 'master_frame' || form.value.kind === 'image_result');

type Master = { id: string; name: string; master_type: string; status: 'match' | 'difference' | 'unknown';
  comparison: Record<string, { status: 'match' | 'difference' | 'unknown'; actual: unknown; expected: unknown }>; warnings?: string[] };

const candidateRequest = computed(() => {
  const body: Record<string, unknown> = { frame_type: form.value.frameType, equipment_train_id: form.value.trainId || null,
    filter_state: ['unknown', 'none'].includes(form.value.filter) ? form.value.filter : 'selected',
    filter_id: ['unknown', 'none'].includes(form.value.filter) ? null : form.value.filter, selected_master_ids: form.value.masterIds };
  for (const key of captureKeys) {
    const value = form.value.parameters[key];
    if (value != null && String(value).trim() !== '') body[key] = numericKeys.includes(key) ? Number(value) : String(value).trim();
  }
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
          typeof item.master_type === 'string' && ['match', 'difference', 'unknown'].includes(String(item.status)) &&
          isRecord(item.comparison) && Object.values(item.comparison).every(field => isRecord(field) &&
            ['match', 'difference', 'unknown'].includes(String(field.status)) && 'actual' in field && 'expected' in field))) throw new ApiError('schema');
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
const calibrationRows = computed(() => calibrationTypes(form.value.frameType).map(type => {
  const candidates = lastCandidates.value.filter(master => master.master_type === type);
  return {
    type,
    selected: candidates.find(master => form.value.masterIds.includes(master.id)),
    options: [{ value: '', label: t('assetLibrary.selectCalibration') }, ...candidates.map(master => ({ value: master.id, label: master.name }))],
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
    rows.push(...page.items.filter(item => item.status !== 'archived' && item.status !== 'deleted'));
    after = page.next;
  } while (after);
  return rows;
});
const { resource: cameras } = useResource(async signal => {
  const rows: Device[] = [];
  let after: string | null = null;
  do {
    const page = await fetchEquipmentList({ type: 'camera', after: after ?? undefined }, signal);
    rows.push(...page.items.filter(item => !item.archived_at_utc));
    after = page.next;
  } while (after);
  return rows;
});
const { resource: calibrationSources } = useResource(async signal => {
  const rows: { id: string; name: string; frame_type: string }[] = [];
  let after = '';
  do {
    const page = await getJson('/astrophoto/v1/catalog/subframe_collection?after=' + after, signal) as
      { items: typeof rows; next: string | null };
    rows.push(...page.items);
    after = page.next ?? '';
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
watch(() => form.value.frameType, () => { form.value.masterIds = []; lastCandidates.value = []; });
watch(() => form.value.masterType, () => { form.value.sourceCollection = ''; });
watch(() => form.value.sourceCollection, (id, _old, cleanup) => {
  if (!id) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  void getJson('/astrophoto/v1/catalog/subframe_collection/' + encodeURIComponent(id) + '?summary=1', controller.signal)
    .then(raw => {
      const row = raw as Record<string, unknown>;
      for (const key of captureKeys) {
        if (row[key] != null && (form.value.parameters[key] == null || form.value.parameters[key] === '' || key === 'binning' && form.value.parameters[key] === '1')) form.value.parameters[key] = row[key] as string | number;
      }
      if (!form.value.trainId && row.equipment_train_id && trains.value.state === 'ready' && trains.value.data.some(item => item.id === row.equipment_train_id)) {
        form.value.trainId = String(row.equipment_train_id);
        form.value.filter = row.filter_state === 'selected' ? String(row.filter_id) : String(row.filter_state || 'unknown');
      }
    }).catch(cause => { if (!controller.signal.aborted) loadError.value = cause; });
});

defineExpose({ catalog: () => catalogFromForm(props.form), pending: calibrationPending, empty: computed(() => !props.form.name.trim()) });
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
      <LibraryError v-if="projects.state === 'error'" :error="projects.error" />
      <label v-if="projects.state === 'ready'" :for="projectId">{{ t('assetLibrary.importProject') }}
        <ComfySingleSelect :id="projectId" :label="t('assetLibrary.importProject')" :value="form.projectId" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...projects.data.map(item => ({ value: item.id, label: item.name }))]"
          @change="form.projectId = $event" />
      </label>
      <label v-if="grouped" :for="frameTypeId">{{ t('assetLibrary.catalogFields.frame_type') }}
        <ComfySingleSelect :id="frameTypeId" :label="t('assetLibrary.catalogFields.frame_type')" :value="form.frameType" :disabled="disabled"
          :options="frameTypes.map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="form.frameType = $event" />
      </label>
      <label v-if="form.kind === 'master_frame'" :for="masterTypeId">{{ t('assetLibrary.facet.master_type') }}
        <ComfySingleSelect :id="masterTypeId" :label="t('assetLibrary.facet.master_type')" :value="form.masterType" :disabled="disabled"
          :options="['unknown', 'light', 'dark', 'bias', 'dark_flat', 'flat'].map(value => ({ value, label: value === 'light' ? t('assetLibrary.masterPurpose.light') : t('assetLibrary.values.' + value) }))"
          @change="form.masterType = $event" />
      </label>
      <label v-if="form.kind === 'master_frame' && ['dark', 'flat', 'dark_flat', 'bias'].includes(form.masterType)" :for="biasCalibrationId">
        {{ t('assetLibrary.biasCalibrationState') }}
        <ComfySingleSelect :id="biasCalibrationId" :label="t('assetLibrary.biasCalibrationState')" :value="form.biasCalibrationState" :disabled="disabled"
          :options="['unknown', 'uncalibrated', 'calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))"
          @change="form.biasCalibrationState = $event" />
      </label>
      <label v-if="form.kind === 'master_frame' && calibrationSources.state === 'ready'" :for="sourceId">
        {{ t('assetLibrary.calibrationSource') }}
        <ComfySingleSelect :id="sourceId" :label="t('assetLibrary.calibrationSource')" :value="form.sourceCollection" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...calibrationSources.data.filter(item => form.masterType === 'unknown' || item.frame_type === form.masterType).map(row => ({ value: row.id, label: row.name }))]"
          @change="form.sourceCollection = $event" />
      </label>
      <label v-if="(form.kind === 'master_frame' || form.kind === 'image_result') && !form.trainId && cameras.state === 'ready'" :for="cameraId">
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
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.equipmentAndFilter') }}</h3>
      <label :for="trainSelectId">{{ t('assetLibrary.catalogFields.equipment_train_id') }}
        <ComfySingleSelect :id="trainSelectId" :label="t('assetLibrary.catalogFields.equipment_train_id')" :value="form.trainId" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...(trains.state === 'ready' ? trains.data : []).map(item => ({ value: item.id, label: item.name }))]"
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
    <CaptureFields v-if="capture" v-model="form.parameters" @binning-confirmed="form.binningConfirmed = true">
      <CameraPresetSelect :camera-id="form.trainId ? (train?.camera_id || null) : (form.cameraId || null)" :values="form.parameters"
        @binning-confirmed="form.binningConfirmed = true" />
    </CaptureFields>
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
          <template v-if="row.selected && masters.state === 'ready'">
            <span class="ap-catalog-meta">{{ t('assetLibrary.comparison.' + row.selected.status) }}</span>
            <template v-for="(field, key) in row.selected.comparison" :key="key">
              <small v-if="field.status !== 'match'" class="ap-catalog-meta">{{ t('assetLibrary.catalogFields.' + key, key) }}: {{ t('assetLibrary.comparison.' + field.status) }} ({{ field.actual ?? t('assetLibrary.values.unknown') }} / {{ field.expected ?? t('assetLibrary.values.unknown') }})</small>
            </template>
            <small v-for="warning in row.selected.warnings || []" :key="warning">{{ t('assetLibrary.calibrationWarnings.' + warning) }}</small>
          </template>
        </div>
      </div>
    </section>
    <LibraryError v-if="loadError" :error="loadError" />
    <section class="ap-asset-section ap-asset-fields">
      <label>{{ t('assetLibrary.fields.notes') }}<Textarea v-model="form.notes" maxlength="4000" :rows="2" :disabled="disabled" /></label>
    </section>
  </div>
</template>

