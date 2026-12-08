<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import { ApiError, getJson, requestJson } from '../../api/client';
import { fetchEquipmentList, fetchOpticalTrains, fetchTrain, type Train } from '../equipment/api';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { confirmAction } from '../../host/dialog';
import LibraryError from './LibraryError.vue';
import CaptureFields from './CaptureFields.vue';
import CameraPresetSelect from './CameraPresetSelect.vue';

const fields = ['exposure_seconds', 'iso', 'gain', 'offset', 'binning', 'readout_mode', 'temperature_c'] as const;
type CaptureKey = typeof fields[number];
type CatalogRecord = Partial<Record<CaptureKey, string | number | null>> & {
  name: string;
  notes?: string | null;
  revision?: number;
  frame_type?: string;
  calibration_state?: string;
  master_type?: string;
  bias_calibration_state?: string;
  camera_id?: string | null;
  camera_snapshot?: { name?: string } | null;
  source_collection_id?: string | null;
  source_collection_name?: string | null;
  asset_type?: string;
  equipment_train_id?: string | null;
  filter_state?: string;
  filter_id?: string | null;
  equipment_snapshot?: { name?: string; components?: { equipment_type: string; name: string }[] } | null;
  filter_snapshot?: { name?: string } | null;
};
const props = defineProps<{ endpoint: string; record: CatalogRecord; group: boolean }>();
const emit = defineEmits<{ saved: [name: string]; cancel: [] }>();
const { t } = useI18n();
const nameInputId = useId();
const masterId = useId();
const cameraId = useId();
const sourceId = useId();
const trainSelectId = useId();
const filterSelectId = useId();
const biasCalibrationId = useId();

const numeric = new Set(['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c']);
const draft = ref({ name: props.record.name, notes: props.record.notes || '',
  frame_type: props.record.frame_type ?? 'unknown', calibration_state: props.record.calibration_state ?? 'unknown',
  master_type: props.record.asset_type === 'master_frame' ? props.record.master_type! : 'unknown', bias_calibration_state: props.record.bias_calibration_state ?? 'unknown', camera_id: props.record.camera_id || '', source_collection_id: props.record.source_collection_id || '',
  ...Object.fromEntries(fields.map(key => [key, props.record[key] ?? ''])) as Record<CaptureKey, string | number> });
const initial = JSON.stringify(draft.value);
const binningConfirmed = ref(false);
const isMaster = computed(() => !props.group && props.record.asset_type === 'master_frame');
const isCalibration = computed(() => isMaster.value && ['dark', 'bias', 'dark_flat', 'flat'].includes(draft.value.master_type));
const initialTrain = props.record.equipment_train_id || '';
const initialFilter = props.record.filter_state === 'selected' ? props.record.filter_id || 'unknown' : props.record.filter_state || 'unknown';
const trainId = ref(initialTrain);
const filter = ref(initialFilter);
const train = shallowRef<Train>();
const equipmentSummary = computed(() => {
  if (trainId.value === (props.record.equipment_train_id || '') && props.record.equipment_snapshot) {
    const components = props.record.equipment_snapshot.components || [];
    return { camera: components.find(item => item.equipment_type === 'camera')?.name,
      primary_optics: components.find(item => item.equipment_type === 'primary_optics')?.name,
      accessories: components.filter(item => item.equipment_type === 'optical_accessory').map(item => item.name),
      others: components.filter(item => item.equipment_type === 'other').map(item => item.name) };
  }
  return train.value?.summary;
});
const busy = ref(false);
const error = shallowRef<unknown>();
const nameConflict = computed(() => error.value instanceof ApiError && error.value.code === 'ASSET_NAME_CONFLICT');
const { resource: trains } = useResource(async signal => {
  const rows: Train[] = []; let after: string | null = null;
  do { const page = await fetchOpticalTrains({ after: after ?? undefined }, signal); rows.push(...page.items.filter(row => row.status !== 'archived' && row.status !== 'deleted')); after = page.next; } while (after);
  return rows;
});
const { resource: cameras } = useResource(async signal => {
  const rows = []; let after: string | undefined;
  do { const page = await fetchEquipmentList({ type: 'camera', after }, signal); rows.push(...page.items.filter(row => !row.archived_at_utc)); after = page.next || undefined; } while (after);
  return rows;
});
const { resource: sources } = useResource(async signal => {
  const rows: { id: string; name: string; frame_type: string }[] = []; let after = '';
  do { const page = await getJson('/astrophoto/v1/catalog/subframe_collection?after=' + encodeURIComponent(after), signal) as { items: typeof rows; next: string | null }; rows.push(...page.items); after = page.next || ''; } while (after);
  return rows;
});
const cameraOptions = computed(() => {
  const rows = cameras.value.state === 'ready' ? cameras.value.data : [];
  const options = [{ value: '', label: t('assetLibrary.values.unspecified') }, ...rows.map(row => ({ value: row.id, label: row.name }))];
  if (draft.value.camera_id && !rows.some(row => row.id === draft.value.camera_id))
    options.push({ value: draft.value.camera_id, label: props.record.camera_snapshot?.name || draft.value.camera_id });
  return options;
});
const sourceOptions = computed(() => {
  const rows = sources.value.state === 'ready' ? sources.value.data : [];
  const available = rows.filter(row => draft.value.master_type === 'unknown' || row.frame_type === draft.value.master_type);
  const options = [{ value: '', label: t('assetLibrary.values.unspecified') }, ...available.map(row => ({ value: row.id, label: row.name }))];
  if (draft.value.source_collection_id && !available.some(row => row.id === draft.value.source_collection_id))
    options.push({ value: draft.value.source_collection_id, label: rows.find(row => row.id === draft.value.source_collection_id)?.name || props.record.source_collection_name || draft.value.source_collection_id });
  return options;
});
const trainOptions = computed(() => {
  const rows = trains.value.state === 'ready' ? trains.value.data : [];
  const options = [{ value: '', label: t('assetLibrary.values.unspecified') }, ...rows.map(row => ({ value: row.id, label: row.name }))];
  if (trainId.value && !rows.some(row => row.id === trainId.value))
    options.push({ value: trainId.value, label: props.record.equipment_snapshot?.name || trainId.value });
  return options;
});
watch(trainId, (id, old, cleanup) => {
  if (old !== undefined && id !== old) filter.value = 'unknown';
  train.value = undefined;
  if (!id) return;
  const controller = new AbortController(); cleanup(() => controller.abort());
  void fetchTrain(id, controller.signal).then(row => { train.value = row; }).catch(cause => { if (!controller.signal.aborted) error.value = cause; });
}, { immediate: true });
const dirty = computed(() => JSON.stringify(draft.value) !== initial || binningConfirmed.value || trainId.value !== initialTrain || filter.value !== initialFilter);
async function discard() {
  if (!dirty.value || await confirmAction(t('assetLibrary.discard'), t('assetLibrary.discardConfirm'))) { emit('cancel'); return true; }
  return false;
}
defineExpose({ discard });
async function save() {
  if (busy.value || !draft.value.name.trim()) return;
  busy.value = true; error.value = undefined;
  try {
    const body: Record<string, unknown> = { revision: props.record.revision };
    if (draft.value.name.trim() !== props.record.name) body.name = draft.value.name.trim();
    const notes = draft.value.notes.trim() || null;
    if (notes !== (props.record.notes ?? null)) body.notes = notes;
    if (props.group) {
      for (const key of ['frame_type', 'calibration_state'] as const) {
        if (draft.value[key] !== props.record[key]) body[key] = draft.value[key];
      }
    }
    if (props.group || isMaster.value || props.record.asset_type === 'image_result') {
      for (const key of fields) {
        const next = draft.value[key] === '' ? null : numeric.has(key) ? Number(draft.value[key]) : draft.value[key];
        if (next !== (props.record[key] ?? null) || key === 'binning' && binningConfirmed.value) body[key] = next;
      }
    }
    if (isMaster.value) {
      if (draft.value.master_type !== props.record.master_type) body.master_type = draft.value.master_type;
      if (isCalibration.value && draft.value.bias_calibration_state !== (props.record.bias_calibration_state ?? 'unknown')) body.bias_calibration_state = draft.value.bias_calibration_state;
      for (const key of ['camera_id', 'source_collection_id'] as const) {
        if (key === 'camera_id' && trainId.value) continue;
        const next = draft.value[key] || null;
        if (next !== (props.record[key] || null)) body[key] = next;
      }
    }
    if (props.record.asset_type === 'image_result' && !trainId.value) {
      const next = draft.value.camera_id || null;
      if (next !== (props.record.camera_id || null)) body.camera_id = next;
    }
    if (trainId.value !== initialTrain) body.equipment_train_id = trainId.value || null;
    if (filter.value !== initialFilter) {
      body.filter_state = ['unknown', 'none'].includes(filter.value) ? filter.value : 'selected';
      body.filter_id = body.filter_state === 'selected' ? filter.value : null;
    }
    await requestJson('/astrophoto/v1/catalog/' + props.endpoint, 'PATCH', body);
    emit('saved', draft.value.name.trim());
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
</script>

<template>
  <form class="ap-asset-settings" @submit.prevent="save">
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.basicInformation') }}</h3>
      <div class="ap-asset-field">
        <label :for="nameInputId">{{ t('assetLibrary.name') }}</label>
        <div class="ap-asset-field-value">
          <Input :id="nameInputId" v-model="draft.name" class="ap-native-input" required :disabled="busy" :aria-invalid="nameConflict || undefined"
            :aria-describedby="nameConflict ? 'ap-edit-name-error' : 'ap-edit-name-hint'" />
          <small id="ap-edit-name-hint" class="ap-catalog-meta">{{ t('assetLibrary.uniqueAssetName') }}</small>
          <small v-if="nameConflict" id="ap-edit-name-error" class="ap-asset-field-error">{{ t('errors.ASSET_NAME_CONFLICT') }}</small>
        </div>
      </div>
      <template v-if="isMaster">
        <label :for="masterId">{{ t('assetLibrary.facet.master_type') }}<ComfySingleSelect :id="masterId" :label="t('assetLibrary.facet.master_type')" :value="draft.master_type" :options="['unknown','light','dark','flat','bias','dark_flat'].map(value => ({ value, label: value === 'light' ? t('assetLibrary.masterPurpose.light') : t('assetLibrary.values.' + value) }))" @change="draft.master_type = $event" /></label>
        <label v-if="isCalibration" :for="biasCalibrationId">{{ t('assetLibrary.biasCalibrationState') }}<ComfySingleSelect :id="biasCalibrationId" :label="t('assetLibrary.biasCalibrationState')" :value="draft.bias_calibration_state" :options="['unknown','uncalibrated','calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="draft.bias_calibration_state = $event" /></label>
        <template v-if="!trainId">
          <label :for="cameraId">{{ t('assetLibrary.catalogFields.camera_id') }}<ComfySingleSelect :id="cameraId" :label="t('assetLibrary.catalogFields.camera_id')" :value="draft.camera_id" :options="cameraOptions" @change="draft.camera_id = $event" /></label>
        </template>
        <label :for="sourceId">{{ t('assetLibrary.calibrationSource') }}<ComfySingleSelect :id="sourceId" :label="t('assetLibrary.calibrationSource')" :value="draft.source_collection_id" :options="sourceOptions" @change="draft.source_collection_id = $event" /></label>
      </template>
      <label v-if="record.asset_type === 'image_result' && !trainId" :for="cameraId">{{ t('assetLibrary.catalogFields.camera_id') }}<ComfySingleSelect :id="cameraId" :label="t('assetLibrary.catalogFields.camera_id')" :value="draft.camera_id" :options="cameraOptions" @change="draft.camera_id = $event" /></label>
      <template v-if="group">
        <label>{{ t('assetLibrary.catalogFields.frame_type') }}<ComfySingleSelect id="ap-edit-frame-type" :label="t('assetLibrary.catalogFields.frame_type')" :value="draft.frame_type" :options="['light','dark','flat','bias','dark_flat','unknown'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="draft.frame_type = $event" /></label>
        <label>{{ t('assetLibrary.fields.calibration_state') }}<ComfySingleSelect id="ap-edit-calibration-state" :label="t('assetLibrary.fields.calibration_state')" :value="draft.calibration_state" :options="['unknown','uncalibrated','calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="draft.calibration_state = $event" /></label>
      </template>
    </section>
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.equipmentAndFilter') }}</h3>
      <label :for="trainSelectId">{{ t('assetLibrary.catalogFields.equipment_train_id') }}<ComfySingleSelect :id="trainSelectId" :label="t('assetLibrary.catalogFields.equipment_train_id')" :value="trainId" :options="trainOptions" @change="trainId = $event" /></label>
      <dl v-if="equipmentSummary" class="ap-import-equipment">
        <template v-if="equipmentSummary.camera"><dt>{{ t('assetLibrary.catalogFields.camera_id') }}</dt><dd>{{ equipmentSummary.camera }}</dd></template>
        <template v-if="equipmentSummary.primary_optics"><dt>{{ t('assetLibrary.importCompact.primaryOptics') }}</dt><dd>{{ equipmentSummary.primary_optics }}</dd></template>
        <template v-for="item in equipmentSummary.accessories" :key="item"><dt>{{ t('assetLibrary.importCompact.accessory') }}</dt><dd>{{ item }}</dd></template>
        <template v-for="item in equipmentSummary.others" :key="item"><dt>{{ t('assetLibrary.importCompact.otherEquipment') }}</dt><dd>{{ item }}</dd></template>
      </dl>
      <label :for="filterSelectId">{{ t('assetLibrary.catalogFields.filter') }}<ComfySingleSelect :id="filterSelectId" :label="t('assetLibrary.catalogFields.filter')" :value="filter" :disabled="!trainId" :options="[{ value: 'unknown', label: t('assetLibrary.values.unknown') }, { value: 'none', label: t('assetLibrary.noFilter') }, ...(filter === record.filter_id && !train?.filter_ids.includes(filter) ? [{ value: filter, label: record.filter_snapshot?.name || filter }] : []), ...(train?.filter_ids ?? []).map((id, index) => ({ value: id, label: train?.components?.find(item => item.id === id)?.name ?? train?.summary.filters[index] ?? id }))]" @change="filter = $event" /></label>
    </section>
    <CaptureFields v-if="group || isMaster || record.asset_type === 'image_result'" v-model="draft" @binning-confirmed="binningConfirmed = true">
      <CameraPresetSelect :camera-id="trainId ? (train?.camera_id || null) : (draft.camera_id || null)" :values="draft" @binning-confirmed="binningConfirmed = true" />
    </CaptureFields>
    <section class="ap-asset-section ap-asset-fields">
      <label>{{ t('assetLibrary.fields.notes') }}<Textarea v-model="draft.notes" class="ap-native-input" :rows="2" /></label>
    </section>
    <LibraryError v-if="error" :error="error" />
    <div class="ap-assets-toolbar ap-asset-settings-actions"><Button type="button" class="ap-native-button" variant="textonly" size="md" :disabled="busy" @click="discard">{{ t('storage.cancel') }}</Button><Button type="submit" class="ap-native-button" variant="primary" size="md" :disabled="busy || !dirty || !draft.name.trim()">{{ t('assetLibrary.save') }}</Button></div>
  </form>
</template>
