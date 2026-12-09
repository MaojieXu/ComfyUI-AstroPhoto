<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { requestJson } from '../../api/client';
import { fetchOpticalTrains, fetchTrain, type Train } from '../equipment/api';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import LibraryError from './LibraryError.vue';

type Binding = { revision?: number; equipment_train_id?: string | null; filter_state?: string;
  filter_id?: string | null; equipment_snapshot?: { name?: string } | null };
const props = defineProps<{ endpoint: string; record: Binding }>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const trainSelectId = useId();
const filterSelectId = useId();
const editing = ref(false);
const busy = ref(false);
const trainId = ref('');
const filter = ref('unknown');
const train = shallowRef<Train>();
const trainLoading = ref(false);
const error = shallowRef<unknown>();
const { resource: trains, refresh: refreshTrains } = useResource(async signal => {
  const rows: Train[] = [];
  let after: string | null = null;
  do {
    const page = await fetchOpticalTrains({ after: after ?? undefined }, signal);
    rows.push(...page.items.filter(row => row.status !== 'archived' && row.status !== 'deleted'));
    after = page.next;
  } while (after);
  return rows;
});
const dirty = computed(() => trainId.value !== (props.record.equipment_train_id || '') ||
  filter.value !== (props.record.filter_state === 'selected' ? props.record.filter_id : props.record.filter_state || 'unknown'));
const trainOptions = computed(() => {
  const rows = trains.value.state === 'ready' ? trains.value.data : [];
  const options: { value: string; label: string; disabled?: boolean }[] =
    [{ value: '', label: t('assetLibrary.values.unspecified') }];
  if (trainId.value && !rows.some(item => item.id === trainId.value))
    options.push({ value: trainId.value, label: props.record.equipment_snapshot?.name || trainId.value, disabled: true });
  return [...options, ...rows.map(item => ({ value: item.id, label: item.name }))];
});
const filterOptions = computed(() => [
  { value: 'unknown', label: t('assetLibrary.values.unknown') },
  { value: 'none', label: t('assetLibrary.noFilter') },
  ...(train.value?.filter_ids ?? []).map((id, index) => ({
    value: id,
    label: train.value?.components?.find(item => item.id === id)?.name ?? train.value?.summary.filters[index] ?? id,
  })),
]);
watch(trainId, (id, _old, cleanup) => {
  filter.value = 'unknown';
  train.value = undefined;
  trainLoading.value = !!id;
  if (!id) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  void fetchTrain(id, controller.signal).then(row => { train.value = row; }).catch(cause => {
    if (!controller.signal.aborted) error.value = cause;
  }).finally(() => { if (!controller.signal.aborted) trainLoading.value = false; });
}, { flush: 'sync' });
function begin() {
  error.value = undefined;
  trainId.value = props.record.equipment_train_id || '';
  filter.value = props.record.filter_state === 'selected' ? props.record.filter_id || 'unknown' : props.record.filter_state || 'unknown';
  editing.value = true;
}
async function save() {
  if (busy.value || !dirty.value || trainLoading.value || !props.record.revision) return;
  busy.value = true;
  error.value = undefined;
  try {
    await requestJson('/astrophoto/v1/catalog/' + props.endpoint, 'PATCH', {
      revision: props.record.revision, equipment_train_id: trainId.value || null,
      filter_state: ['unknown', 'none'].includes(filter.value) ? filter.value : 'selected',
      filter_id: ['unknown', 'none'].includes(filter.value) ? null : filter.value,
    });
    editing.value = false;
    emit('changed');
  } catch (cause) { error.value = cause; }
  finally { busy.value = false; }
}
</script>

<template>
  <Button v-if="!editing" type="button" variant="secondary" size="md" @click="begin">{{ t('assetLibrary.editEquipmentBinding') }}</Button>
  <form v-else class="ap-assets-form" @submit.prevent="save">
    <label :for="trainSelectId">{{ t('assetLibrary.catalogFields.equipment_train_id') }}
      <ComfySingleSelect :id="trainSelectId" :label="t('assetLibrary.catalogFields.equipment_train_id')" :value="trainId"
        :options="trainOptions" :disabled="busy || trains.state !== 'ready'" @change="trainId = $event" />
    </label>
    <LibraryError v-if="trains.state === 'error'" :error="trains.error" :retry="refreshTrains" />
    <label :for="filterSelectId">{{ t('assetLibrary.catalogFields.filter') }}
      <ComfySingleSelect :id="filterSelectId" :label="t('assetLibrary.catalogFields.filter')" :value="filter"
        :options="filterOptions" :disabled="busy || trainLoading" @change="filter = $event" />
    </label>
    <LibraryError v-if="error" :error="error" />
    <div class="ap-assets-toolbar">
      <Button type="button" variant="textonly" size="md" :disabled="busy" @click="editing = false">{{ t('equipment.cancel') }}</Button>
      <Button type="submit" variant="primary" size="md" :disabled="busy || !dirty || trainLoading || trains.state !== 'ready'">{{ t('assetLibrary.save') }}</Button>
    </div>
  </form>
</template>
