<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { subscribeLibraryChanges } from '../../host/libraryChanges';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { fetchEquipmentList, fetchOpticalTrains, fetchTrain, type Device, type Kind, type Train } from '../equipment/api';
import { EquipmentForm, emptyDevice } from '../equipment/pages/EquipmentForm';
import { OpticalTrainEditor, emptyDraft, withNewDevice, type TrainEdit } from '../equipment/pages/OpticalTrainEditor';
import LibraryError from './LibraryError.vue';

const props = defineProps<{
  selection: { trainId: string; cameraId: string; filter: string };
  purpose: string; disabled?: boolean; quick?: boolean;
  history?: { equipment_train_id?: string | null; equipment_snapshot?: { name?: string } | null;
    camera_id?: string | null; camera_snapshot?: { name?: string } | null;
    filter_id?: string | null; filter_snapshot?: { name?: string } | null };
}>();
const { t } = useI18n();
const field = useId(), filterSelectId = useId();
const requiresTrain = computed(() => ['light', 'flat', 'optional'].includes(props.purpose));
const adding = ref<Kind>();
const input = shallowRef(emptyDevice);
const draft = shallowRef<TrainEdit>();
defineExpose({ pending: computed(() => !!adding.value || !!draft.value) });
const { resource: trains, refresh: reloadTrains } = useResource(async signal => {
  const rows: Train[] = [];
  let after: string | null = null;
  do {
    const page = await fetchOpticalTrains({ after: after ?? undefined }, signal);
    rows.push(...page.items);
    after = page.next;
  } while (after);
  return rows;
});
const { resource: cameras, refresh: reloadCameras } = useResource(async signal => {
  const rows: Device[] = [];
  let after: string | null = null;
  do {
    const page = await fetchEquipmentList({ type: 'camera', after: after ?? undefined }, signal);
    rows.push(...page.items);
    after = page.next;
  } while (after);
  return rows;
});

function reload() {
  reloadTrains();
  reloadCameras();
}
onScopeDispose(subscribeLibraryChanges(() => { reload(); refresh(); }, 'equipment'));
const selected = computed(() => props.selection);
const { resource: detail, refresh } = useResource(computed(() => {
  const id = selected.value.trainId;
  return async (signal: AbortSignal) => id ? fetchTrain(id, signal) : undefined;
}));
const train = computed(() => detail.value.state === 'ready' ? detail.value.data : undefined);
const choices = computed(() => {
  const rows = requiresTrain.value
    ? trains.value.state === 'ready' ? trains.value.data.filter(row => row.camera_id || props.purpose === 'optional') : []
    : cameras.value.state === 'ready' ? cameras.value.data : [];
  const options = rows.map(row => ({ value: row.id, label: row.name, disabled: false }));
  const old = props.history;
  const id = requiresTrain.value ? old?.equipment_train_id : old?.camera_id;
  const name = requiresTrain.value ? old?.equipment_snapshot?.name : old?.camera_snapshot?.name;
  if (id && name && !options.some(item => item.value === id)) options.push({ value: id, label: name, disabled: true });
  return [{ value: '', label: t('assetLibrary.values.unspecified') }, ...options];
});
function select(id: string) {
  const state = selected.value;
  if (requiresTrain.value) {
    const group = trains.value.state === 'ready' && trains.value.data.find(row => row.id === id);
    if (!group || !group.filter_ids.includes(state.filter)) state.filter = 'unknown';
    state.trainId = id;
    state.cameraId = group && group.camera_id || '';
  } else {
    state.trainId = '';
    state.cameraId = id;
    state.filter = 'unknown';
  }
}
watch(requiresTrain, needs => {
  if (!needs) select(train.value?.camera_id || selected.value.cameraId);
  else selected.value.cameraId = '';
});
function add(kind: Kind) {
  input.value = emptyDevice;
  adding.value = kind;
}
function created(device: Device) {
  adding.value = undefined;
  if (draft.value) draft.value = withNewDevice(draft.value, device);
  else select(device.id);
  reloadCameras();
}
function createdTrain(id: string) {
  draft.value = undefined;
  reloadTrains();
  select(id);
}
const label = computed(() => t(requiresTrain.value ? 'assetLibrary.catalogFields.equipment_train_id' : 'assetLibrary.catalogFields.camera_id'));
</script>

<template>
  <section class="ap-asset-section ap-asset-fields">
    <h3>{{ t('assetLibrary.equipmentAndFilter') }}</h3>
    <EquipmentForm v-if="adding" :kind="adding" :original="null" :input="input" :change="value => input = value"
      :saved="created" :back="() => adding = undefined" :reload="reload" />
    <OpticalTrainEditor v-else-if="draft" :edit="draft" :change="value => draft = value" :add-device="add"
      :cancel="() => draft = undefined" :saved="createdTrain" />
    <template v-else>
      <LibraryError v-if="trains.state === 'error'" :error="trains.error" :retry="reloadTrains" />
      <LibraryError v-if="cameras.state === 'error'" :error="cameras.error" :retry="reloadCameras" />
      <label :for="field">{{ label }}
        <ComfySingleSelect :id="field" :label="label" :value="requiresTrain ? selection.trainId : selection.cameraId"
          :disabled="disabled" :options="choices" @change="select" />
      </label>
      <div v-if="quick" class="ap-assets-toolbar">
        <Button v-if="requiresTrain" type="button" variant="secondary" size="md" :disabled="disabled"
          @click="draft = { id: null, data: { ...emptyDraft, camera_id: selection.cameraId || null }, saved: null }">{{ t('equipment.addTrain') }}</Button>
        <Button v-else type="button" variant="secondary" size="md" :disabled="disabled"
          @click="add('camera')">{{ t('equipment.quickAdd', { type: t('equipment.values.camera') }) }}</Button>
      </div>
      <LibraryError v-if="detail.state === 'error'" :error="detail.error" :retry="refresh" />
    </template>
    <template v-if="requiresTrain && !adding && !draft">
      <dl v-if="train" class="ap-import-equipment">
        <template v-if="train.summary.camera"><dt>{{ t('assetLibrary.catalogFields.camera_id') }}</dt><dd>{{ train.summary.camera }}</dd></template>
        <template v-if="train.summary.primary_optics"><dt>{{ t('assetLibrary.importCompact.primaryOptics') }}</dt><dd>{{ train.summary.primary_optics }}</dd></template>
        <template v-for="item in train.summary.accessories" :key="item"><dt>{{ t('assetLibrary.importCompact.accessory') }}</dt><dd>{{ item }}</dd></template>
        <template v-for="item in train.summary.others" :key="item"><dt>{{ t('assetLibrary.importCompact.otherEquipment') }}</dt><dd>{{ item }}</dd></template>
      </dl>
      <label :for="filterSelectId">{{ t('assetLibrary.fields.filter') }}
        <ComfySingleSelect :id="filterSelectId" :label="t('assetLibrary.fields.filter')" :value="selection.filter" :disabled="disabled || !selection.trainId"
          :options="[{ value: 'unknown', label: t('assetLibrary.values.unknown') }, { value: 'none', label: t('assetLibrary.noFilter') }, ...(selection.filter === history?.filter_id && !train?.filter_ids.includes(selection.filter) ? [{ value: selection.filter, label: history.filter_snapshot?.name || selection.filter }] : []), ...(train?.filter_ids ?? []).map((id, index) => ({ value: id, label: train?.components?.find(item => item.id === id)?.name ?? train?.summary.filters[index] ?? id }))]"
          @change="selected.filter = $event" />
      </label>

    </template>
  </section>
</template>
