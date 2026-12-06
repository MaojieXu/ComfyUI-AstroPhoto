<script setup lang="ts">
import { ref, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import Checkbox from '@comfyorg/design-system/checkbox/Checkbox';
import { ApiError, isRecord, requestJson } from '../../api/client';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { confirmAction, showDetails } from '../../host/dialog';
import { notifyHost } from '../../host/notify';
import LibraryError from './LibraryError.vue';
import { allCatalogRows } from './api';
import { fetchEquipmentList, fetchOpticalTrains, type Device, type Train } from '../equipment/api';
import { captureKeys, listCameraPresets, type CameraPreset } from '../equipment/presets';

type Target = { kind: string; id: string; name: string; member_id?: string };
type Item = { kind: string; id: string; member_id?: string | null; name?: string | null; status: 'succeeded' | 'failed'; note?: string; result?: Record<string, unknown> | null; error?: { code: string } | null };
const props = defineProps<{ items: Target[] }>();
const emit = defineEmits<{ changed: []; clear: [] }>();
const { t } = useI18n();
const mode = ref(false), busy = ref(false);
const selectedFields = ref<string[]>([]), values = ref<Record<string, string | number>>({});
const error = shallowRef<unknown>();
const results = ref<Item[]>([]);
const calibration = ref(false), masterId = ref('');
const masters = ref<{ id: string; name: string; master_type: string }[]>([]);
const presetMode = ref(false), cameraId = ref(''), presetId = ref('');
const cameras = ref<Device[]>([]), presets = ref<CameraPreset[]>([]);
const trains = ref<Train[]>([]), filters = ref<Device[]>([]);
const numeric = new Set(['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c']);
function report(items: Item[]) {
  const succeeded = items.filter(item => item.status === 'succeeded').length;
  const failed = items.length - succeeded;
  const title = t('assetLibrary.batchReceipt', { succeeded, failed });
  const details = items.filter(item => item.status === 'failed').map(item =>
    (item.name || props.items.find(row => row.id === item.id)?.name || item.id) + ' · ' +
    t('assetLibrary.errors.' + item.error?.code, item.error?.code || t('errors.unknown')));
  notifyHost(failed ? 'warning' : 'success', title, failed ? {
    duration: Infinity,
    action: { label: t('storageLifecycle.diagnostics'), onClick: () => showDetails(title, details) },
  } : undefined);
}
const fields = ['notes', 'equipment_train_id', 'filter_id', 'frame_type', 'calibration_state', 'exposure_seconds', 'iso', 'gain', 'offset', 'binning', 'readout_mode', 'temperature_c'];
function fieldLabel(key: string) {
  return key === 'notes' ? t('assetLibrary.fields.notes') : key === 'filter_id' ? t('assetLibrary.catalogFields.filter') : t('assetLibrary.catalogFields.' + key);
}
function setField(key: string, checked: boolean | 'indeterminate') {
  selectedFields.value = checked === true ? [...selectedFields.value.filter(item => item !== key), key]
    : selectedFields.value.filter(item => item !== key);
  if (checked === true && ['frame_type', 'calibration_state'].includes(key) && values.value[key] === undefined) values.value[key] = 'unknown';
}
function fieldOptions(key: string) {
  if (key === 'equipment_train_id') return [{ value: '', label: t('assetLibrary.values.unspecified') }, ...trains.value.map(item => ({ value: item.id, label: item.name }))];
  if (key === 'filter_id') return [{ value: '', label: t('assetLibrary.values.unknown') }, { value: '__none__', label: t('assetLibrary.noFilter') }, ...filters.value.map(item => ({ value: item.id, label: item.name }))];
  const choices = key === 'frame_type' ? ['light', 'dark', 'flat', 'bias', 'dark_flat', 'unknown'] : ['calibrated', 'uncalibrated', 'unknown'];
  return choices.map(value => ({ value, label: t('assetLibrary.values.' + value) }));
}
async function openEdit() {
  mode.value = !mode.value;
  if (!mode.value || trains.value.length || filters.value.length) return;
  busy.value = true; error.value = undefined;
  try {
    let after: string | undefined; const cursors = new Set<string>();
    do { const page = await fetchOpticalTrains({ after }, new AbortController().signal); trains.value.push(...page.items); after = page.next || undefined;
      if (after && cursors.has(after)) throw new ApiError('schema'); if (after) cursors.add(after); } while (after);
    after = undefined;
    cursors.clear();
    do { const page = await fetchEquipmentList({ type: 'filter', after }, new AbortController().signal); filters.value.push(...page.items); after = page.next || undefined;
      if (after && cursors.has(after)) throw new ApiError('schema'); if (after) cursors.add(after); } while (after);
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
const targets = () => props.items.map(({ kind, id, member_id }) => ({ kind, id, ...(member_id ? { member_id } : {}) }));
async function batch(path: string, body: Record<string, unknown>): Promise<Item[]> {
  const response = await requestJson('/astrophoto/v1/library/' + path, 'POST', body);
  if (!isRecord(response) || !Array.isArray(response.items) || !response.items.every(row => isRecord(row) &&
    ['succeeded', 'failed'].includes(String(row.status)))) throw new ApiError('schema');
  return response.items as Item[];
}
async function edit() {
  busy.value = true; error.value = undefined;
  try {
    const patch: Record<string, string | number | null> = {};
    for (const key of selectedFields.value) {
      const text = String(values.value[key] ?? '').trim();
      if (['frame_type', 'calibration_state'].includes(key) && !text) throw new ApiError('INVALID_REQUEST');
      const parsed = text === '' ? null : numeric.has(key) ? Number(text) : text;
      if (typeof parsed === 'number' && !Number.isFinite(parsed)) throw new ApiError('INVALID_REQUEST');
      patch[key] = key === 'filter_id' && parsed === '__none__' ? null : parsed;
      if (key === 'filter_id') patch.filter_state = parsed === '__none__' ? 'none' : parsed ? 'selected' : 'unknown';
    }
    results.value = await batch('batch-edit', { items: targets(), patch });
    mode.value = false; report(results.value); emit('changed');
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
async function remove() {
  busy.value = true; error.value = undefined;
  try {
    const preview = await batch('batch-deletion-impact', { items: targets() });
    results.value = preview.filter(item => item.status === 'failed');
    const valid = preview.filter(item => item.status === 'succeeded' && typeof item.result?.impact_revision === 'string');
    if (!valid.length) return;
    const details = valid.map(item => {
      const impact = item.result || {};
      const name = props.items.find(target => target.id === item.id && (target.member_id || null) === (item.member_id || null))?.name;
      return `${name || item.name || item.id}: ${t('assetLibrary.batch.impact', { projects: Array.isArray(impact.projects) ? impact.projects.length : 0, calibration: Array.isArray(impact.calibration_bindings) ? impact.calibration_bindings.length : 0 })}`;
    });
    if (!await confirmAction(t('assetLibrary.batch.deleteTitle'), t('assetLibrary.batch.deleteMessage', { count: valid.length }), details, 'delete')) return;
    const deleted = await batch('batch-delete', { items: valid.map(item => ({ kind: item.kind, id: item.id, ...(item.member_id ? { member_id: item.member_id } : {}), impact_revision: item.result!.impact_revision })) });
    results.value = [...results.value, ...deleted]; report(results.value); emit('changed');
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
async function openCalibration() {
  calibration.value = !calibration.value;
  if (!calibration.value || masters.value.length) return;
  busy.value = true; error.value = undefined;
  try { masters.value = await allCatalogRows('/astrophoto/v1/catalog/calibration_master', new AbortController().signal,
    row => typeof row.master_type === 'string'); }
  catch (cause) { error.value = cause; } finally { busy.value = false; }
}
async function updateCalibration(action: 'bind' | 'unbind') {
  if (!masterId.value) return;
  busy.value = true; error.value = undefined;
  try {
    const body = { collection_ids: props.items.map(item => item.id), master_id: masterId.value, action };
    const raw = await requestJson('/astrophoto/v1/catalog/calibration-bindings/batch', 'POST', { ...body, preview: true });
    if (!isRecord(raw) || !Array.isArray(raw.items)) throw new ApiError('schema');
    const preview = raw.items.filter(isRecord);
    const eligible = preview.filter(item => typeof item.confirmation_token === 'string' && (action !== 'unbind' || item.bound === true));
    if (!eligible.length) {
      results.value = preview.map(item => ({ kind: 'subframe_collection', id: String(item.collection_id),
        name: props.items.find(target => target.id === item.collection_id)?.name,
        status: typeof item.error === 'string' ? 'failed' : 'succeeded',
        note: typeof item.error === 'string' ? undefined : t('assetLibrary.batchNotBound'),
        error: typeof item.error === 'string' ? { code: item.error } : null }));
      report(results.value);
      return;
    }
    const details = preview.map(item => {
      const name = props.items.find(target => target.id === item.collection_id)?.name || String(item.collection_id);
      if (typeof item.error === 'string') return `${name}: ${item.error}`;
      if (action === 'unbind') return `${name}: ${t(item.bound === true ? 'assetLibrary.batchWillUnbind' : 'assetLibrary.batchNotBound')}`;
      const comparison = isRecord(item.comparison) && isRecord(item.comparison.fields) ? item.comparison.fields : {};
      const differences = Object.entries(comparison).filter(([, field]) => isRecord(field) && field.status !== 'match')
        .map(([key, field]) => `${t('assetLibrary.catalogFields.' + key, key)}: ${t('assetLibrary.comparison.' + (field as { status: string }).status)}`);
      const prior = isRecord(item.comparison) && typeof item.comparison.previous_master_name === 'string'
        ? t('assetLibrary.replaceCalibrationMessage', { name: item.comparison.previous_master_name }) : '';
      const warnings = isRecord(item.comparison) && Array.isArray(item.comparison.warnings)
        ? item.comparison.warnings.map(warning => t('assetLibrary.calibrationWarnings.' + warning)).join(' ') : '';
      return `${name}: ${differences.join(', ') || t('assetLibrary.comparison.match')} ${prior} ${warnings}`.trim();
    });
    if (!await confirmAction(t('assetLibrary.batch.calibration'), t('assetLibrary.batch.calibrationConfirm', { count: eligible.length }), details)) return;
    const confirmation_tokens = Object.fromEntries(eligible.map(item => [String(item.collection_id), item.confirmation_token]));
    const response = await requestJson('/astrophoto/v1/catalog/calibration-bindings/batch', 'POST', { ...body,
      collection_ids: eligible.map(item => String(item.collection_id)), preview: false, confirmation_tokens });
    if (!isRecord(response) || !Array.isArray(response.items)) throw new ApiError('schema');
    results.value = [...preview.filter(item => typeof item.error === 'string' || action === 'unbind' && item.bound === false), ...response.items.filter(isRecord)].map(item => ({ kind: 'subframe_collection', id: String(item.collection_id),
      name: props.items.find(target => target.id === item.collection_id)?.name,
      status: typeof item.error === 'string' ? 'failed' : 'succeeded', note: item.bound === false ? t('assetLibrary.batchNotBound') : undefined,
      error: typeof item.error === 'string' ? { code: item.error } : null }));
    report(results.value); emit('changed');
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
async function openPresets() {
  presetMode.value = !presetMode.value;
  if (!presetMode.value || cameras.value.length) return;
  busy.value = true; error.value = undefined;
  try {
    let after: string | undefined; const cursors = new Set<string>();
    do {
      const page = await fetchEquipmentList({ type: 'camera', after }, new AbortController().signal);
      cameras.value.push(...page.items); after = page.next || undefined;
      if (after && cursors.has(after)) throw new ApiError('schema');
      if (after) cursors.add(after);
    } while (after);
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
async function chooseCamera(id: string) {
  cameraId.value = id; presetId.value = ''; presets.value = []; if (!id) return;
  busy.value = true; error.value = undefined;
  try { presets.value = await listCameraPresets(id); }
  catch (cause) { error.value = cause; } finally { busy.value = false; }
}
async function applyPreset() {
  if (!presetId.value) return;
  busy.value = true; error.value = undefined;
  try { results.value = await batch('batch-apply-preset', { items: targets(), preset_id: presetId.value }); report(results.value); emit('changed'); }
  catch (cause) { error.value = cause; } finally { busy.value = false; }
}
</script>

<template>
  <section v-if="items.length" class="ap-batch-panel" :aria-busy="busy">
    <div class="ap-assets-toolbar ap-batch-toolbar">
    <strong>{{ t('assetLibrary.batch.selected', { count: items.length }) }}</strong>
    <small v-if="items.length >= 100">{{ t('assetLibrary.batchLimit') }}</small>
    <Button v-if="items.every(item => !item.member_id)" type="button" variant="secondary" size="md" :disabled="busy" @click="openEdit">{{ t('assetLibrary.batch.edit') }}</Button>
    <Button type="button" variant="destructive-textonly" size="md" :disabled="busy" @click="remove">{{ t('assetLibrary.batch.remove') }}</Button>
    <Button v-if="items.every(item => item.kind === 'subframe_collection' && !item.member_id)" type="button" variant="secondary" size="md" :disabled="busy" @click="openCalibration">{{ t('assetLibrary.batch.calibration') }}</Button>
    <Button v-if="items.every(item => !item.member_id && item.kind !== 'video')" type="button" variant="secondary" size="md" :disabled="busy" @click="openPresets">{{ t('assetLibrary.presets.title') }}</Button>
    <Button type="button" variant="textonly" size="md" :disabled="busy" @click="emit('clear')">{{ t('assetLibrary.batch.clear') }}</Button>
    </div>
    <div v-if="mode" class="ap-assets-form">
      <div v-for="key in fields" :key="key">
        <label><Checkbox :model-value="selectedFields.includes(key)" @update:model-value="setField(key, $event)" /> {{ fieldLabel(key) }}</label>
        <ComfySingleSelect v-if="selectedFields.includes(key) && ['equipment_train_id','filter_id','frame_type','calibration_state'].includes(key)" :id="'ap-batch-' + key" :label="fieldLabel(key)" :value="String(values[key] ?? (key === 'frame_type' || key === 'calibration_state' ? 'unknown' : ''))" :options="fieldOptions(key)" @change="values[key] = $event" />
        <Input v-else-if="selectedFields.includes(key)" v-model="values[key]" class="ap-native-input" :type="numeric.has(key) ? 'number' : 'text'" :aria-label="fieldLabel(key)" />
      </div>
      <small>{{ t('assetLibrary.batch.emptyClears') }}</small>
      <Button type="button" variant="primary" size="md" :disabled="busy || !selectedFields.length" @click="edit">{{ t('assetLibrary.save') }}</Button>
    </div>
    <div v-if="calibration" class="ap-assets-form">
      <ComfySingleSelect id="ap-batch-master" :label="t('assetLibrary.master')" :value="masterId" :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...masters.map(master => ({ value: master.id, label: master.name + ' · ' + t('assetLibrary.values.' + master.master_type) }))]" @change="masterId = $event" />
      <Button type="button" variant="primary" size="md" :disabled="busy || !masterId" @click="updateCalibration('bind')">{{ t('assetLibrary.bindCalibration') }}</Button>
      <Button type="button" variant="secondary" size="md" :disabled="busy || !masterId" @click="updateCalibration('unbind')">{{ t('assetLibrary.remove') }}</Button>
    </div>
    <div v-if="presetMode" class="ap-assets-form">
      <ComfySingleSelect id="ap-batch-camera" :label="t('assetLibrary.catalogFields.camera_id')" :value="cameraId" :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...cameras.map(camera => ({ value: camera.id, label: camera.name }))]" @change="chooseCamera" />
      <ComfySingleSelect v-if="cameraId" id="ap-batch-preset" :label="t('assetLibrary.presets.title')" :value="presetId" :options="[{ value: '', label: t('assetLibrary.presets.select') }, ...presets.map(preset => ({ value: preset.id, label: captureKeys.filter(key => preset[key] != null).map(key => t('assetLibrary.catalogFields.' + key) + ': ' + preset[key]).join(' · ') }))]" @change="presetId = $event" />
      <Button type="button" variant="primary" size="md" :disabled="busy || !presetId" @click="applyPreset">{{ t('assetLibrary.presets.apply') }}</Button>
    </div>
    <LibraryError v-if="error" :error="error" />
    <ul v-if="results.length"><li v-for="item in results" :key="item.member_id || item.id">{{ items.find(target => target.id === item.id && (target.member_id || null) === (item.member_id || null))?.name || item.name || item.id }} · {{ item.note || (item.status === 'succeeded' ? t('assetLibrary.batch.success') : t('assetLibrary.batch.failed') + ' · ' + (item.error?.code || '')) }}</li></ul>
  </section>
</template>
