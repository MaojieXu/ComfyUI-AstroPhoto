<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import { ApiError, isRecord, requestJson } from '../../api/client';
import CalibrationPicker from './CalibrationPicker.vue';
import { emptyForm } from './importForm';
import CaptureEquipment from './CaptureEquipment.vue';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { confirmAction } from '../../host/dialog';
import LibraryError from './LibraryError.vue';
import CaptureFields from './CaptureFields.vue';

const fields = ['exposure_seconds', 'iso', 'gain', 'offset', 'binning', 'readout_mode', 'temperature_c'] as const;
type CaptureKey = typeof fields[number];
type CatalogRecord = Partial<Record<CaptureKey, string | number | null>> & {
  name: string;
  notes?: string | null;
  revision?: number;
  frame_type?: string;
  calibration_state?: string;
  master_type?: string;
  camera_id?: string | null;
  camera_snapshot?: { name?: string } | null;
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
const initialCamera = props.record.camera_id || '';

const numeric = new Set(['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c']);
const draft = ref({ name: props.record.name, notes: props.record.notes || '',
  frame_type: props.record.frame_type ?? 'unknown', calibration_state: props.record.calibration_state ?? 'unknown',
  master_type: props.record.asset_type === 'master_frame' ? props.record.master_type! : 'unknown',
  ...Object.fromEntries(fields.map(key => [key, props.record[key] ?? ''])) as Record<CaptureKey, string | number> });
const initial = { ...draft.value };
const binningConfirmed = ref(false);
const isMaster = computed(() => !props.group && props.record.asset_type === 'master_frame');
const initialTrain = props.record.equipment_train_id || '';
const initialFilter = props.record.filter_state === 'selected' ? props.record.filter_id || 'unknown' : props.record.filter_state || 'unknown';
const selection = ref({ trainId: initialTrain, cameraId: initialCamera, filter: initialFilter });
const picker = ref<InstanceType<typeof CalibrationPicker>>();
const replacements = ref(emptyForm('subframe_collection'));
const choosingMasters = computed(() => props.group && (selection.value.trainId !== initialTrain ||
  selection.value.cameraId !== initialCamera || draft.value.frame_type !== initial.frame_type));
watch([selection, () => draft.value.frame_type], () => {
  Object.assign(replacements.value, selection.value, { frameType: draft.value.frame_type,
    parameters: draft.value, binningConfirmed: true });
  if (!choosingMasters.value) replacements.value.masterIds = [];
}, { deep: true });
const purpose = computed(() => props.group ? draft.value.frame_type : isMaster.value ? draft.value.master_type : 'optional');
const busy = ref(false);
const error = shallowRef<unknown>();
const nameConflict = computed(() => error.value instanceof ApiError && error.value.code === 'ASSET_NAME_CONFLICT');
const dirty = computed(() => (Object.keys(initial) as (keyof typeof initial)[]).some(key => draft.value[key] !== initial[key])
  || replacements.value.masterIds.length > 0 || binningConfirmed.value || selection.value.trainId !== initialTrain || selection.value.filter !== initialFilter || selection.value.cameraId !== initialCamera);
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
    }
    const { trainId, cameraId, filter } = selection.value;
    if (replacements.value.masterIds.length) body.master_ids = replacements.value.masterIds;
    if (trainId !== initialTrain) body.equipment_train_id = trainId || null;
    if (!trainId && (props.group || isMaster.value) && (cameraId !== initialCamera || initialTrain)) body.camera_id = cameraId || null;
    if (filter !== initialFilter || trainId !== initialTrain) {
      body.filter_state = ['unknown', 'none'].includes(filter) ? filter : 'selected';
      body.filter_id = body.filter_state === 'selected' ? filter : null;
    }
    const url = '/astrophoto/v1/catalog/' + props.endpoint;
    if ('master_ids' in body || 'equipment_train_id' in body || 'camera_id' in body || 'frame_type' in body || 'master_type' in body) {
      const impact = await requestJson(url + '/edit-preview', 'POST', body);
      if (!isRecord(impact) || !Array.isArray(impact.detach) || !Array.isArray(impact.keep)) throw new ApiError('schema');
      if (impact.detach.length) {
        if (typeof impact.confirmation_token !== 'string') throw new ApiError('schema');
        const lines = [...impact.keep.map(item => t('assetLibrary.keepMaster', { name: item.name ?? item })),
          ...(Array.isArray(impact.attach) ? impact.attach : []).map((item: { name: string }) => t('assetLibrary.attachMaster', { name: item.name })),
          ...impact.detach.map(item => t('assetLibrary.detachMaster', { group: item.collection, name: item.name, reason: t('assetLibrary.editReasons.' + item.reason, item.reason) }))];
        if (!await confirmAction(t('assetLibrary.edit'), t('assetLibrary.confirmDetach', { count: impact.detach.length }), lines)) return;
        body.confirmation_token = impact.confirmation_token;
      }
    }
    await requestJson(url, 'PATCH', body);
    emit('saved', draft.value.name.trim());
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
</script>

<template>
  <form class="ap-asset-settings" :inert="busy" @submit.prevent="save">
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.basicInformation') }}</h3>
      <div class="ap-asset-field">
        <label :for="nameInputId">{{ t('assetLibrary.name') }}</label>
        <div class="ap-asset-field-value">
          <Input :id="nameInputId" v-model="draft.name" required :disabled="busy" :aria-invalid="nameConflict || undefined"
            :aria-describedby="nameConflict ? 'ap-edit-name-error' : 'ap-edit-name-hint'" />
          <small id="ap-edit-name-hint" class="ap-catalog-meta">{{ t('assetLibrary.uniqueAssetName') }}</small>
          <small v-if="nameConflict" id="ap-edit-name-error" class="ap-asset-field-error">{{ t('errors.ASSET_NAME_CONFLICT') }}</small>
        </div>
      </div>
      <template v-if="isMaster">
        <label :for="masterId">{{ t('assetLibrary.facet.master_type') }}<ComfySingleSelect :id="masterId" :label="t('assetLibrary.facet.master_type')" :value="draft.master_type" :options="['light','dark','flat','bias','dark_flat'].map(value => ({ value, label: value === 'light' ? t('assetLibrary.masterPurpose.light') : t('assetLibrary.values.' + value) }))" @change="draft.master_type = $event" /></label>
      </template>
      <template v-if="group">
        <label>{{ t('assetLibrary.catalogFields.frame_type') }}<ComfySingleSelect id="ap-edit-frame-type" :label="t('assetLibrary.catalogFields.frame_type')" :value="draft.frame_type" :options="['light','dark','flat','bias','dark_flat'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="draft.frame_type = $event" /></label>
        <label>{{ t('assetLibrary.fields.calibration_state') }}<ComfySingleSelect id="ap-edit-calibration-state" :label="t('assetLibrary.fields.calibration_state')" :value="draft.calibration_state" :options="['unknown','uncalibrated','calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="draft.calibration_state = $event" /></label>
      </template>
    </section>
    <CaptureEquipment :selection="selection" :history="record" :purpose="purpose" :disabled="busy" />
    <CaptureFields v-if="group || isMaster || record.asset_type === 'image_result'" v-model="draft" @binning-confirmed="binningConfirmed = true">
    </CaptureFields>
    <CalibrationPicker v-if="choosingMasters" ref="picker" :form="replacements" :disabled="busy" />
    <section class="ap-asset-section ap-asset-fields">
      <label>{{ t('assetLibrary.fields.notes') }}<Textarea v-model="draft.notes" :rows="2" /></label>
    </section>
    <LibraryError v-if="error" :error="error" />
    <div class="ap-assets-toolbar ap-asset-settings-actions"><Button type="button" variant="textonly" size="md" :disabled="busy" @click="discard">{{ t('storage.cancel') }}</Button><Button type="submit" variant="primary" size="md" :disabled="busy || picker?.pending || !dirty || !draft.name.trim()">{{ t('assetLibrary.save') }}</Button></div>
  </form>
</template>
