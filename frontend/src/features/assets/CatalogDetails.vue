<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Menu from '@comfyorg/design-system/menu/Menu';
import { ApiError, getJson, isRecord } from '../../api/client';
import { deleteAsset } from './deleteAsset';
import type { Asset } from '../../api/assets';
import { fetchStorage } from '../../api/storage';
import { useResource } from '../../shared/useResource';
import { subscribeLibraryChanges } from '../../host/libraryChanges';
import { DetailAccordion } from '../library/components/DetailAccordion';
import CatalogCalibration from './CatalogCalibration.vue';
import CatalogEditor from './CatalogEditor.vue';
import LibraryError from './LibraryError.vue';

type DetailAsset = Pick<Asset, 'id' | 'catalog_resource' | 'import_group_id'> &
  Partial<Pick<Asset, 'attributes' | 'available' | 'size_bytes'>>;
const props = defineProps<{ groupId?: string; asset?: DetailAsset }>();
const emit = defineEmits<{ group: [id: string]; changed: [name: string]; removed: [cleanupPending: boolean]; source: [] }>();
const { t } = useI18n();
const editing = ref(false);
const editedMaster = ref(false);
const actionMenu = ref(false);
const editor = ref<InstanceType<typeof CatalogEditor>>();
const error = shallowRef<unknown>();
const busy = ref(false);
type Location = { id: string; file_name?: string | null; external_path?: string | null; relative_path?: string | null; workspace_id?: string | null };
type EquipmentSnapshot = { id: string; name: string; equipment_type: string; product_name?: string | null };
type RecordData = Location & { name: string; asset_type: 'subframe_collection' | 'video' | 'master_frame' | 'image_result'; revision?: number; equipment_train_id?: string | null; filter_id?: string | null; notes?: string | null; frame_type?: string; calibration_state?: string;
  filter_state?: string; filter_snapshot?: { name?: string; product_name?: string | null } | null;
  equipment_snapshot?: { name?: string; components?: EquipmentSnapshot[] } | null;
  count?: number; [key: string]: unknown };
const endpoint = computed(() => {
  if (props.groupId || props.asset?.import_group_id) return 'subframe_collection/' + encodeURIComponent(props.groupId || props.asset!.import_group_id!);
  const kind = props.asset?.catalog_resource === 'video' ? 'video' : props.asset?.catalog_resource === 'calibration_master' && !editedMaster.value ? 'calibration_master' : 'image_result';
  return kind + '/' + encodeURIComponent(props.asset!.id);
});
const { resource, refresh } = useResource(computed(() => {
  const endpointPath = endpoint.value;
  const url = '/astrophoto/v1/catalog/' + endpointPath;
  const kind = endpointPath.split('/')[0];
  const member = props.asset?.import_group_id ? props.asset.id : undefined;
  const group = !!(props.groupId || member);
  const expectedId = props.groupId || props.asset?.import_group_id || props.asset!.id;
  return async (signal: AbortSignal) => {
    const [raw, storage, rawFrame] = await Promise.all([
      getJson(url + (group ? '?summary=1&bindings=1' : ''), signal),
      fetchStorage(signal),
      member ? getJson(url + '/files/' + encodeURIComponent(member), signal) : undefined,
    ]);
    if (!isRecord(raw) || raw.id !== expectedId || typeof raw.name !== 'string' || !raw.name ||
      typeof raw.revision !== 'number' || !Number.isSafeInteger(raw.revision) || raw.revision < 1 ||
      (member && (!isRecord(rawFrame) || rawFrame.id !== member)) ||
      (kind === 'subframe_collection' ? raw.asset_type !== 'subframe_collection'
      : kind === 'video' ? raw.asset_type !== 'video'
      : kind === 'calibration_master' ? raw.asset_type !== 'master_frame'
      : typeof raw.asset_type !== 'string' || !['image_result', 'master_frame'].includes(raw.asset_type)) || (raw.asset_type === 'master_frame' &&
      (typeof raw.master_type !== 'string' || !['unknown', 'light', 'dark', 'flat', 'bias', 'dark_flat'].includes(raw.master_type)))) {
      throw new ApiError('schema');
    }
    return { data: raw as RecordData, storage, frame: rawFrame as Location | undefined };
  };
}));
let refreshPending = false;
const stopLibraryChanges = subscribeLibraryChanges(() => {
  if (editing.value) refreshPending = true;
  else refresh();
});
onScopeDispose(stopLibraryChanges);
watch(editing, active => {
  if (!active && refreshPending) {
    refreshPending = false;
    refresh();
  }
});
const capture = ['exposure_seconds', 'iso', 'gain', 'offset', 'binning', 'readout_mode', 'temperature_c'];
const empty = computed(() => t('assetLibrary.values.unspecified'));
function value(input: unknown) { return input == null || input === '' ? empty.value : String(input); }
function equipment(snapshot: RecordData['equipment_snapshot']) {
  const order = ['camera', 'primary_optics', 'optical_accessory', 'other'];
  return [...(snapshot?.components || [])].filter(item => item.equipment_type !== 'filter')
    .sort((a, b) => order.indexOf(a.equipment_type) - order.indexOf(b.equipment_type));
}
function fileSize(size: number) {
  if (size < 1024) return size + ' B';
  if (size < 1024 ** 2) return (size / 1024).toFixed(1) + ' KiB';
  if (size < 1024 ** 3) return (size / 1024 ** 2).toFixed(1) + ' MiB';
  return (size / 1024 ** 3).toFixed(2) + ' GiB';
}
function filePath(location: Location, workspaces: { id: string; root_path: string }[]) {
  if (location.external_path) return location.external_path;
  const root = workspaces.find(row => row.id === location.workspace_id)?.root_path;
  if (!root || !location.relative_path) return empty.value;
  const separator = root.includes('\\') ? '\\' : '/';
  return root.replace(/[\\/]+$/, '') + separator + location.relative_path.replace(/\//g, separator);
}
async function requestClose() { return !editing.value || await editor.value?.discard() === true; }
defineExpose({ requestClose, editing });
function saved(name: string) { editing.value = false; if (props.asset?.catalog_resource === 'calibration_master') editedMaster.value = true; refresh(); emit('changed', name); }
async function remove(record: RecordData) {
  actionMenu.value = false;
  const url = '/astrophoto/v1/catalog/' + endpoint.value;
  if (busy.value) return;
  busy.value = true; error.value = undefined;
  try {
    const result = await deleteAsset(url, t, record.revision);
    if (result) emit('removed', result.cleanupPending);
  } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
function removeCurrent() {
  if (resource.value.state === 'ready') void remove(resource.value.data.data);
}
</script>

<template>
  <p v-if="resource.state === 'loading'" role="status">{{ t('states.loading') }}</p>
  <LibraryError v-else-if="resource.state === 'error'" :error="resource.error" :retry="refresh" />
  <template v-else>
    <CatalogEditor v-if="editing" ref="editor" :endpoint="endpoint" :record="resource.data.data" :group="!!groupId" @saved="saved" @cancel="editing = false" />
    <template v-else>
    <div v-if="groupId || (asset && !asset.import_group_id)" class="ap-catalog-heading">
      <h2 class="ap-catalog-title" :title="resource.data.data.name">{{ resource.data.data.name }}</h2>
      <Button type="button" class="ap-native-button" variant="textonly" size="md" @click="editing = true">{{ t('assetLibrary.edit') }}</Button>
      <Menu v-model:open="actionMenu" align="end" :items="[
        { label: t('assetLibrary.createSource'), disabled: asset?.available === false, command: () => emit('source') },
        { label: t('assetLibrary.deleteMaterial'), disabled: busy, variant: 'destructive', command: removeCurrent },
      ]">
        <template #trigger><Button type="button" class="ap-native-button" variant="muted-textonly" size="icon"
          icon="icon-[lucide--ellipsis]" :aria-label="t('assetLibrary.more')" /></template>
      </Menu>
    </div>
    <p v-if="groupId || (asset && !asset.import_group_id)" class="ap-catalog-meta ap-catalog-subtitle">{{ t('assetLibrary.importTypes.' + resource.data.data.asset_type) }}<template v-if="groupId"> · {{ t('assetLibrary.values.' + resource.data.data.frame_type, value(resource.data.data.frame_type)) }} · {{ t('assetLibrary.frameCount', { count: resource.data.data.count ?? 0 }) }} · {{ t('assetLibrary.values.' + resource.data.data.calibration_state, value(resource.data.data.calibration_state)) }}</template></p>
    <template v-if="groupId">
      <DetailAccordion :title="t('assetLibrary.equipmentAndFilter')"><dl class="ap-catalog-facts">
        <div><dt>{{ t('assetLibrary.catalogFields.equipment_train_id') }}</dt><dd>{{ value(resource.data.data.equipment_snapshot?.name) }}</dd></div>
        <div v-for="item in equipment(resource.data.data.equipment_snapshot)" :key="item.id">
          <dt>{{ t('equipment.values.' + item.equipment_type, item.equipment_type) }}</dt>
          <dd>{{ item.name }}<small v-if="item.product_name && item.product_name !== item.name" class="ap-catalog-product">{{ item.product_name }}</small></dd>
        </div>
        <div><dt>{{ t('assetLibrary.catalogFields.filter') }}</dt><dd>
          {{ resource.data.data.filter_snapshot?.name || (resource.data.data.filter_state === 'selected' ? value(null) : t('assetLibrary.values.' + (resource.data.data.filter_state || 'unknown'))) }}
          <small v-if="resource.data.data.filter_snapshot?.product_name && resource.data.data.filter_snapshot.product_name !== resource.data.data.filter_snapshot.name" class="ap-catalog-product">{{ resource.data.data.filter_snapshot.product_name }}</small>
        </dd></div>
      </dl></DetailAccordion>
      <DetailAccordion :title="t('assetLibrary.captureParameters')">
        <dl class="ap-catalog-facts"><div v-for="key in capture" :key="key"><dt>{{ t('assetLibrary.catalogFields.' + key) }}</dt><dd>{{ value(resource.data.data[key]) }}</dd></div></dl>
      </DetailAccordion>
      <CatalogCalibration v-if="['light', 'flat'].includes(resource.data.data.frame_type || '')" :id="groupId" />
      <p v-else-if="resource.data.data.frame_type === 'unknown'" class="ap-catalog-meta">{{ t('assetLibrary.chooseFrameFirst') }}</p>
      <dl class="ap-catalog-facts"><div><dt>{{ t('assetLibrary.fields.notes') }}</dt><dd>{{ value(resource.data.data.notes) }}</dd></div></dl>
    </template>
    <template v-else-if="asset"><h3>{{ t('assetLibrary.basicInformation') }}</h3><dl class="ap-catalog-facts">
      <div v-if="resource.data.data.master_type"><dt>{{ t('assetLibrary.facet.master_type') }}</dt><dd>{{ (resource.data.data.master_type) === 'light' ? t('assetLibrary.masterPurpose.light') : t('assetLibrary.values.' + (resource.data.data.master_type)) }}</dd></div>
      <div v-if="resource.data.data.camera_snapshot"><dt>{{ t('assetLibrary.catalogFields.camera_id') }}</dt><dd>{{ value((resource.data.data.camera_snapshot as {name?: string}).name) }}</dd></div>
      <div v-if="resource.data.data.source_collection_name"><dt>{{ t('assetLibrary.calibrationSource') }}</dt><dd>{{ value(resource.data.data.source_collection_name) }}</dd></div>
      <div v-if="asset.import_group_id"><dt>{{ t('assetLibrary.importGroups') }}</dt><dd><Button type="button" class="ap-native-button ap-catalog-group-link" variant="link" size="link" @click="emit('group', asset.import_group_id!)">{{ resource.data.data.name }}</Button></dd></div>
      <div v-if="resource.data.data.file_name"><dt>{{ t('assetLibrary.originalFileName') }}</dt><dd>{{ resource.data.data.file_name }}</dd></div>
      <div><dt>{{ t('assetLibrary.filePath') }}</dt><dd>{{ filePath(resource.data.frame ?? resource.data.data, resource.data.storage.workspaces) }}</dd></div>
      <div v-if="asset.size_bytes !== undefined"><dt>{{ t('assetLibrary.fileSize') }}</dt><dd>{{ fileSize(asset.size_bytes) }}</dd></div>
      <div><dt>{{ t('assetLibrary.availability') }}</dt><dd>{{ t('assetLibrary.values.' + (asset.available ? 'online' : 'offline')) }}</dd></div>
    </dl>
    <template v-if="!asset.import_group_id"><DetailAccordion v-if="resource.data.data.asset_type === 'master_frame'" :title="t('assetLibrary.captureParameters')"><dl class="ap-catalog-facts"><div v-for="key in capture" :key="key"><dt>{{ t('assetLibrary.catalogFields.' + key) }}</dt><dd>{{ value(resource.data.data[key]) }}</dd></div></dl></DetailAccordion><DetailAccordion :initially-open="resource.data.data.asset_type === 'image_result' && !!resource.data.data.equipment_train_id" :title="t('assetLibrary.equipmentAndFilter')"><dl class="ap-catalog-facts">
        <div><dt>{{ t('assetLibrary.catalogFields.equipment_train_id') }}</dt><dd>{{ value(resource.data.data.equipment_snapshot?.name) }}</dd></div>
        <div v-for="item in equipment(resource.data.data.equipment_snapshot)" :key="item.id"><dt>{{ t('equipment.values.' + item.equipment_type, item.equipment_type) }}</dt><dd>{{ item.name }}<small v-if="item.product_name && item.product_name !== item.name" class="ap-catalog-product">{{ item.product_name }}</small></dd></div>
        <div><dt>{{ t('assetLibrary.catalogFields.filter') }}</dt><dd>{{ resource.data.data.filter_snapshot?.name || (resource.data.data.filter_state === 'selected' ? value(null) : t('assetLibrary.values.' + (resource.data.data.filter_state || 'unknown'))) }}</dd></div>
    </dl></DetailAccordion><dl class="ap-catalog-facts"><div><dt>{{ t('assetLibrary.fields.notes') }}</dt><dd>{{ value(resource.data.data.notes) }}</dd></div></dl></template>
    </template>
    <LibraryError v-if="error" :error="error" />
    </template>
  </template>
</template>
