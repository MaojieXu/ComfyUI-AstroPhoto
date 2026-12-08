<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import Button from '@comfyorg/design-system/button/Button';
import { ApiError, displayError, getJson, isRecord, requestJson } from '../../api/client';
import { fetchEquipmentList, fetchOpticalTrains, fetchTrain, type Device, type Train } from '../equipment/api';
import { fetchStorage } from '../../api/storage';
import { useResource } from '../../shared/useResource';
import { DisclosureChevron } from '../../shared/DisclosureChevron';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { calibrationTypes } from './calibrationTypes';
import { confirmAction } from '../../host/dialog';
import { formatBytes } from '../storage/format';
import { errorText } from '../../i18n/errorText';
import LibraryError from './LibraryError.vue';
import { IssueNotice } from '../../shared/IssueNotice';
import CaptureFields from './CaptureFields.vue';
import CameraPresetSelect from './CameraPresetSelect.vue';
import { listProjects } from './projects/api';
import { previewDirectImport, type DirectPreview, type ImportTicket } from './imports/api';
import DirectImportProgress from './DirectImportProgress.vue';
import { savedTicket, saveTicket } from './directTransfer';
import { taskReceipts } from '../tasks/taskState';

const props = defineProps<{ active: boolean; resumeTaskId?: string }>();
const emit = defineEmits<{ changed: []; close: [] }>();
const { t } = useI18n();
const frameTypeId = useId(), masterTypeId = useId(), sourceId = useId(), cameraIdControl = useId(), trainSelectId = useId(), filterSelectId = useId(), stateId = useId();
const { resource: storage, refresh } = useResource(fetchStorage);
const { resource: projects } = useResource(listProjects);
const projectId = ref('');
const projectSelectId = useId();
const nameInputId = useId();
const masterSelectId = useId();
type PendingEntry = { id: string; name: string; file: File };
const selected = shallowRef<PendingEntry[]>([]);
const listExpanded = ref(false);
const filePicker = ref<HTMLInputElement>();
const copyFilesPicker = ref<HTMLInputElement>();
const directoryPicker = ref<HTMLInputElement>();
const page = ref(0);
const pageSize = 30;
const types = ['subframe_collection', 'video', 'master_frame', 'image_result'] as const;
type Selection = typeof types[number];
const selectionKind = ref<Selection | ''>('');
const grouped = computed(() => selectionKind.value === 'subframe_collection');
const capture = computed(() => grouped.value || selectionKind.value === 'master_frame' || selectionKind.value === 'image_result');
const frameTypes = ['light', 'dark', 'flat', 'bias', 'dark_flat', 'unknown'];
const name = ref('');
const notes = ref('');
const frameType = ref('unknown');
const masterType = ref('unknown');
const sourceCollection = ref('');
const cameraId = ref('');
const state = ref('unknown');
const biasCalibrationState = ref('unknown');
const biasCalibrationId = useId();
const parameters = ref<Record<string, string | number>>({ binning: '1' });
const binningConfirmed = ref(false);
const numeric = ['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c'];
const trainId = ref('');
const filter = ref('unknown');
const train = shallowRef<Train>();
const masterIds = ref<string[]>([]);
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
type Master = { id: string; name: string; master_type: string; status: 'match' | 'difference' | 'unknown';
  comparison: Record<string, { status: 'match' | 'difference' | 'unknown'; actual: unknown; expected: unknown }>; warnings?: string[] };
const candidateRequest = computed(() => {
  const body: Record<string, unknown> = { frame_type: frameType.value, equipment_train_id: trainId.value || null,
    filter_state: ['unknown', 'none'].includes(filter.value) ? filter.value : 'selected',
    filter_id: ['unknown', 'none'].includes(filter.value) ? null : filter.value, selected_master_ids: masterIds.value };
  for (const key of [...numeric, 'binning', 'readout_mode']) {
    const value = parameters.value[key];
    if (value != null && String(value).trim() !== '') body[key] = numeric.includes(key) ? Number(value) : String(value).trim();
  }
  return body;
});
const { resource: masters, refresh: refreshMasters } = useResource(computed(() => {
  const body = candidateRequest.value;
  const enabled = grouped.value && calibrationTypes(frameType.value).length > 0;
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
const calibrationPending = computed(() => masterIds.value.length > 0 && masters.value.state !== 'ready');
const calibrationRows = computed(() => calibrationTypes(frameType.value).map(type => {
  const candidates = lastCandidates.value.filter(master => master.master_type === type);
  return {
    type,
    selected: candidates.find(master => masterIds.value.includes(master.id)),
    options: [
      { value: '', label: t('assetLibrary.selectCalibration') },
      ...candidates.map(master => ({ value: master.id, label: master.name })),
    ],
  };
}));
watch(masters, result => {
  if (result.state !== 'ready') return;
  lastCandidates.value = result.data;
  const valid = masterIds.value.filter(id => result.data.some(row => row.id === id));
  if (valid.length !== masterIds.value.length) masterIds.value = valid;
});
function selectMaster(type: string, id: string) {
  if (masters.value.state !== 'ready') return;
  const sameType = new Set(lastCandidates.value.filter(item => item.master_type === type).map(item => item.id));
  const otherTypes = masterIds.value.filter(item => !sameType.has(item));
  masterIds.value = id ? [...otherTypes, id] : otherTypes;
}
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
watch(frameType, () => { masterIds.value = []; lastCandidates.value = []; });
watch(masterType, () => { sourceCollection.value = ''; });
watch(sourceCollection, (id, _old, cleanup) => {
  if (!id) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  void getJson('/astrophoto/v1/catalog/subframe_collection/' + encodeURIComponent(id) + '?summary=1', controller.signal)
    .then(raw => {
      const row = raw as Record<string, unknown>;
      for (const key of [...numeric, 'binning', 'readout_mode']) {
        if (row[key] != null && (parameters.value[key] == null || parameters.value[key] === '' || key === 'binning' && parameters.value[key] === '1')) parameters.value[key] = row[key] as string | number;
      }
      if (!trainId.value && row.equipment_train_id && trains.value.state === 'ready' && trains.value.data.some(item => item.id === row.equipment_train_id)) {
        trainId.value = String(row.equipment_train_id);
        filter.value = row.filter_state === 'selected' ? String(row.filter_id) : String(row.filter_state || 'unknown');
      }
    }).catch(cause => { if (!controller.signal.aborted) error.value = cause; });
});
watch(trainId, (id, _old, cleanup) => {
  filter.value = 'unknown';
  train.value = undefined;
  if (!id) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  void fetchTrain(id, controller.signal).then(row => { train.value = row; }).catch(cause => {
    if (!controller.signal.aborted) error.value = cause;
  });
}, { flush: 'sync' });
const directTicket = shallowRef<ImportTicket | undefined>(props.resumeTaskId
  ? { preview_id: props.resumeTaskId, idempotency_key: '' } : savedTicket());
if (props.resumeTaskId && directTicket.value) saveTicket(directTicket.value);
const directProgress = ref<InstanceType<typeof DirectImportProgress>>();
const directFiles = computed(() => selected.value.map(entry => entry.file));
const recoverable = computed(() => taskReceipts.value.filter(row => row.kind === 'import' &&
  (row.phase === 'importing' || row.phase === 'paused') && row.receipt.direct_import === true));
function resumeDirect(id: string) {
  if (selected.value.length || busy.value) return;
  directTicket.value = { preview_id: id, idempotency_key: '' };
  saveTicket(directTicket.value);
}
const results = shallowRef<DirectPreview>();
const previewRevision = ref<number>();
const accepted = shallowRef<Record<string, unknown>>();
const error = shallowRef<unknown>();
const nameConflict = computed(() => error.value instanceof ApiError && error.value.code === 'ASSET_NAME_CONFLICT');
const busy = ref(false);
const selectionError = ref(false);
let action: AbortController | undefined;
let submitKey = crypto.randomUUID();
const submissionStarted = ref(false);
onScopeDispose(() => action?.abort());

const policy = computed(() => storage.value.state === 'ready' ? storage.value.data : undefined);
const canImport = computed(() => policy.value?.capabilities.import && policy.value?.workspaces.some(row => row.status === 'online'));
const visible = computed(() => selected.value.slice(page.value * pageSize, (page.value + 1) * pageSize));

function invalidate() {
  results.value = undefined;
  previewRevision.value = undefined;
  accepted.value = undefined;
  if (!submissionStarted.value) submitKey = crypto.randomUUID();
}
watch([name, notes, frameType, masterType, sourceCollection, cameraId, state, parameters, trainId, filter, masterIds],
  () => { if (!busy.value) invalidate(); }, { deep: true });
watch(() => props.active, (active, previous) => {
  if (active && previous === false) refresh();
});
watch(() => policy.value?.settings_revision, revision => {
  if (!submissionStarted.value && previewRevision.value !== undefined && revision !== undefined && revision !== previewRevision.value) invalidate();
});

function restartDirect() {
  directTicket.value = undefined;
  submissionStarted.value = false;
  saveTicket();
  invalidate();
}
function appendFiles(files: FileList | File[]) {
  if (busy.value || submissionStarted.value) return;
  const entries = Array.from(files, file => ({ id: crypto.randomUUID(), name: file.webkitRelativePath || file.name, file }));
  if (!grouped.value && entries.length > 1) {
    selectionError.value = true;
    invalidate();
    return;
  }
  if (!entries.length) return;
  selectionError.value = false;
  const previous = selected.value;
  selected.value = grouped.value ? [...previous, ...entries] : entries;
  if (!previous.length || !grouped.value) name.value = grouped.value ? entries[0].name.split('/')[0] : entries[0].name;
  page.value = 0;
  invalidate();
}
function selectFileList(event: Event) {
  const input = event.target as HTMLInputElement;
  if (input.files) appendFiles(input.files);
  input.value = '';
}
function removeEntry(id: string) {
  if (busy.value || submissionStarted.value) return;
  selected.value = selected.value.filter(entry => entry.id !== id);
  page.value = Math.min(page.value, Math.max(0, Math.ceil(selected.value.length / pageSize) - 1));
  invalidate();
}
function clear() {
  selected.value = [];
  listExpanded.value = false;
  selectionError.value = false;
  page.value = 0;
  invalidate();
}
function pick() {
  if (grouped.value) directoryPicker.value?.click();
  else filePicker.value?.click();
}
function chooseKind(kind: Selection) {
  clear();
  parameters.value = { binning: '1' };
  binningConfirmed.value = false;
  selectionKind.value = kind;
  pick();
}

async function run(work: (signal: AbortSignal) => Promise<void>) {
  if (busy.value) return;
  action = new AbortController();
  const { signal } = action;
  busy.value = true;
  error.value = undefined;
  try {
    await work(signal);
  } catch (cause) {
    if (!signal.aborted) error.value = cause;
  } finally {
    action = undefined;
    busy.value = false;
  }
}

function importSelected() {
  if (busy.value || !policy.value || !canImport.value || !selected.value.length || !name.value.trim() ||
      selectionError.value || parameters.value.binning === 'custom') return;
  if (submissionStarted.value) { submitAccepted(); return; }
  if (calibrationPending.value) return;
  const current = policy.value;
  invalidate();
  void run(async signal => {
    const config: Record<string, unknown> = {
      kind: selectionKind.value === 'master_frame' ? 'image_result' : selectionKind.value,
      name: name.value.trim(), notes: notes.value.trim() || null,
    };
    if (selectionKind.value === 'master_frame' || selectionKind.value === 'image_result') config.asset_type = selectionKind.value;
    if (selectionKind.value === 'master_frame') config.master_type = masterType.value;
    if (!sourceCollection.value || trainId.value || filter.value !== 'unknown') Object.assign(config, {
      equipment_train_id: trainId.value || null,
      filter_state: ['unknown', 'none'].includes(filter.value) ? filter.value : 'selected',
      filter_id: ['unknown', 'none'].includes(filter.value) ? null : filter.value,
    });
    if (capture.value)
      for (const key of [...numeric, 'binning', 'readout_mode']) {
        if (key === 'binning' && !binningConfirmed.value && parameters.value.binning === '1') continue;
        const value = parameters.value[key];
        config[key] = value == null || String(value).trim() === '' ? null : numeric.includes(key) ? Number(value) : String(value).trim();
      }
    if (grouped.value) Object.assign(config, { frame_type: frameType.value, calibration_state: state.value, master_ids: masterIds.value });
    if (selectionKind.value === 'master_frame') {
      if (sourceCollection.value) config.source_collection_id = sourceCollection.value;
      if (!trainId.value && cameraId.value) config.camera_id = cameraId.value;
      if (['dark', 'flat', 'dark_flat', 'bias'].includes(masterType.value)) config.bias_calibration_state = biasCalibrationState.value;
    }
    if (selectionKind.value === 'image_result' && !trainId.value && cameraId.value) config.camera_id = cameraId.value;
    const payload: Record<string, unknown> = {
      settings_revision: current.settings_revision, catalog: config,
      files: directFiles.value.map(file => ({ name: file.name, size_bytes: file.size, last_modified_ms: file.lastModified })),
    };
    if (projectId.value) payload.project = { project_id: projectId.value, parent_path: '/' };
    const checked = await previewDirectImport(payload, signal);
    signal.throwIfAborted();
    results.value = checked;
    if (checked.file_count <= checked.failed) return;
    if (checked.failed) {
      const message = t('assetLibrary.preflightFailures', { failed: checked.failed });
      if (!await confirmAction(t('assetLibrary.reviewImport'), message)) return;
      signal.throwIfAborted();
    }
    accepted.value = { ...payload, preview_id: checked.preview_id };
    previewRevision.value = current.settings_revision;
    await submit(signal);
  });
}

function submitAccepted() {
  void run(submit);
}

async function submit(signal: AbortSignal) {
  const payload = accepted.value;
  if (!payload || !results.value || results.value.file_count <= results.value.failed) return;
  try {
    if (!submissionStarted.value) {
      const current = await fetchStorage(signal);
      if (current.settings_revision !== payload.settings_revision) throw new ApiError('SETTINGS_CHANGED');
    }
    submissionStarted.value = true;
    directTicket.value = { preview_id: results.value.preview_id, idempotency_key: submitKey };
    saveTicket(directTicket.value);
  } catch (cause) {
    if (cause instanceof ApiError && ['SETTINGS_CHANGED', 'REVISION_CONFLICT'].includes(cause.code)) {
      submissionStarted.value = false;
      invalidate();
      refresh();
    } else if (cause instanceof ApiError && cause.status && cause.status < 500) {
      submissionStarted.value = false;
    }
    throw cause;
  }
}

async function discardDraft() {
  if (directTicket.value) { directProgress.value?.leave(); return; }
  if (busy.value) return;
  if (!selected.value.length ||
      await confirmAction(t('assetLibrary.discard'), t('assetLibrary.discardConfirm'))) emit('close');
}
defineExpose({ discardDraft, hasTask: (id: string) => directTicket.value?.preview_id === id,
});
</script>

<template>
  <section class="ap-assets-dialog-content ap-asset-settings">
    <input ref="filePicker" type="file" hidden @change="selectFileList">
    <input ref="copyFilesPicker" type="file" multiple hidden @change="selectFileList">
    <input ref="directoryPicker" type="file" multiple webkitdirectory hidden @change="selectFileList">
    <LibraryError v-if="storage.state === 'error'" :error="storage.error" :retry="refresh" />
    <div v-if="storage.state === 'error'" class="ap-assets-form" role="alert">
      <p>{{ errorText(t, displayError(storage.error)) }}</p>
      <Button type="button" class="ap-native-button" variant="secondary" size="md" @click="refresh">{{ t('actions.retry') }}</Button>
    </div>
    <p v-else-if="!policy" role="status">{{ t('states.loading') }}</p>
    <template v-else>
      <IssueNotice v-if="!canImport" kind="warning" :title="t('assetLibrary.storageUnavailable')" />
    </template>

    <DirectImportProgress v-if="directTicket" ref="directProgress" :ticket="directTicket" :files="directFiles"
      :workspaces="policy?.workspaces || []" @changed="emit('changed')" @close="emit('close')" @restart="restartDirect" />
    <template v-else>
      <div v-if="!selected.length && recoverable.length" class="ap-assets-toolbar">
        <Button v-for="item in recoverable" :key="item.operation_id" type="button" class="ap-native-button" variant="secondary" size="md" :disabled="busy" @click="resumeDirect(item.operation_id)">
          {{ t('assetLibrary.resumeDirect', { id: item.operation_id.slice(0, 8), copied: item.receipt.copied || 0, total: item.receipt.total }) }}
        </Button>
      </div>
      <div v-if="!selected.length" class="ap-assets-form">
        <Button v-for="kind in types" :key="kind" class="ap-native-button ap-import-kind" variant="secondary" size="md"
          type="button" :disabled="busy || !canImport" @click="chooseKind(kind)">
          <span class="ap-import-kind-text">
            <span>{{ t('assetLibrary.importTypes.' + kind) }}</span>
            <small class="ap-import-kind-description">{{ t('assetLibrary.importTypeDescriptions.' + kind) }}</small>
          </span>
        </Button>
      </div>
      <section v-if="selected.length || grouped || selectionError" class="ap-asset-section">
        <h3 v-if="selected.length">{{ t('assetLibrary.importTypes.' + selectionKind) }}</h3>
        <div class="ap-assets-toolbar">
          <Button v-if="selected.length" type="button" class="ap-native-button" variant="secondary" size="md" :disabled="busy || submissionStarted || !canImport" @click="pick">
            {{ t(grouped ? 'assetLibrary.pickDirectory' : 'assetLibrary.pickFile') }}
          </Button>
          <Button v-if="grouped" type="button" class="ap-native-button" variant="secondary" size="md" :disabled="busy || submissionStarted || !canImport" @click="copyFilesPicker?.click()">
            {{ t('assetLibrary.pickFile') }}
          </Button>
        </div>
        <p v-if="selectionError" role="alert">{{ t('assetLibrary.singleFileOnly') }}</p>
        <p v-if="selected.length && !grouped" class="ap-import-file">{{ selected[0].name }}</p>

        <div v-if="selected.length && grouped">
          <button type="button" class="ap-detail-toggle ap-tree-row ap-tree-folder ap-frame-list-toggle" :aria-expanded="listExpanded" @click="listExpanded = !listExpanded">
            <DisclosureChevron />
            {{ t('assetLibrary.frameCount', { count: selected.length }) }}
          </button>
          <template v-if="listExpanded">
            <ul class="ap-assets-list">
              <li v-for="entry in visible" :key="entry.id" class="ap-frame-list-item">
                <span>{{ entry.name }}</span>
                <Button type="button" class="ap-native-button" variant="textonly" size="icon" :disabled="busy || submissionStarted"
                  :aria-label="t('assetLibrary.removeEntry', { name: entry.name })" @click="removeEntry(entry.id)">
                  <i class="icon-[lucide--x] size-4" aria-hidden="true" />
                </Button>
              </li>
            </ul>
            <div v-if="selected.length > pageSize" class="ap-assets-toolbar">
              <Button type="button" class="ap-native-button" variant="secondary" size="md" :disabled="page === 0" @click="page--">{{ t('assetLibrary.previous') }}</Button>
              <Button type="button" class="ap-native-button" variant="secondary" size="md" :disabled="(page + 1) * pageSize >= selected.length" @click="page++">{{ t('assetLibrary.next') }}</Button>
            </div>
          </template>
        </div>
      </section>
      <fieldset v-if="selected.length" class="ap-assets-form ap-asset-form-body" :disabled="busy || submissionStarted">
        <section class="ap-asset-section ap-asset-fields">
          <h3>{{ t('assetLibrary.basicInformation') }}</h3>
          <div class="ap-asset-field">
            <label :for="nameInputId">{{ t('assetLibrary.fields.name') }}</label>
            <div class="ap-asset-field-value">
              <Input :id="nameInputId" v-model="name" class="ap-native-input" maxlength="120" required :aria-invalid="nameConflict || undefined"
                :aria-describedby="nameConflict ? 'ap-import-name-error' : 'ap-import-name-hint'" />
              <small id="ap-import-name-hint" class="ap-catalog-meta">{{ t('assetLibrary.uniqueAssetName') }}</small>
              <small v-if="nameConflict" id="ap-import-name-error" class="ap-asset-field-error">{{ t('errors.ASSET_NAME_CONFLICT') }}</small>
            </div>
          </div>
          <label v-if="projects.state === 'ready'" :for="projectSelectId">{{ t('assetLibrary.importProject') }}
            <ComfySingleSelect :id="projectSelectId" :label="t('assetLibrary.importProject')" :value="projectId"
              :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...projects.data.map(item => ({ value: item.id, label: item.name }))]" @change="projectId = $event" />
          </label>
          <LibraryError v-else-if="projects.state === 'error'" :error="projects.error" />
          <label v-if="grouped" :for="frameTypeId">{{ t('assetLibrary.catalogFields.frame_type') }}
            <ComfySingleSelect :id="frameTypeId" :label="t('assetLibrary.catalogFields.frame_type')" :value="frameType" :options="frameTypes.map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="frameType = $event" />
          </label>
          <label v-if="selectionKind === 'master_frame'" :for="masterTypeId">{{ t('assetLibrary.facet.master_type') }}
            <ComfySingleSelect :id="masterTypeId" :label="t('assetLibrary.facet.master_type')" :value="masterType" :options="['unknown', 'light', 'dark', 'bias', 'dark_flat', 'flat'].map(value => ({ value, label: value === 'light' ? t('assetLibrary.masterPurpose.light') : t('assetLibrary.values.' + value) }))" @change="masterType = $event" />
          </label>
          <label v-if="selectionKind === 'master_frame' && ['dark', 'flat', 'dark_flat', 'bias'].includes(masterType)" :for="biasCalibrationId">
            {{ t('assetLibrary.biasCalibrationState') }}
            <ComfySingleSelect :id="biasCalibrationId" :label="t('assetLibrary.biasCalibrationState')" :value="biasCalibrationState" :options="['unknown', 'uncalibrated', 'calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="biasCalibrationState = $event" />
          </label>
          <label v-if="selectionKind === 'master_frame' && calibrationSources.state === 'ready'" :for="sourceId">
            {{ t('assetLibrary.calibrationSource') }}
            <ComfySingleSelect :id="sourceId" :label="t('assetLibrary.calibrationSource')" :value="sourceCollection" :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...calibrationSources.data.filter(item => masterType === 'unknown' || item.frame_type === masterType).map(row => ({ value: row.id, label: row.name }))]" @change="sourceCollection = $event" />
          </label>
          <label v-if="(selectionKind === 'master_frame' || selectionKind === 'image_result') && !trainId && cameras.state === 'ready'" :for="cameraIdControl">
            {{ t('assetLibrary.catalogFields.camera_id') }}
            <ComfySingleSelect :id="cameraIdControl" :label="t('assetLibrary.catalogFields.camera_id')" :value="cameraId" :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...cameras.data.map(row => ({ value: row.id, label: row.name }))]" @change="cameraId = $event" />
          </label>
          <label v-if="grouped" :for="stateId">{{ t('assetLibrary.fields.calibration_state') }}
            <ComfySingleSelect :id="stateId" :label="t('assetLibrary.fields.calibration_state')" :value="state" :options="['unknown', 'uncalibrated', 'calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="state = $event" />
          </label>
        </section>
        <section class="ap-asset-section ap-asset-fields">
          <h3>{{ t('assetLibrary.equipmentAndFilter') }}</h3>
          <label :for="trainSelectId">{{ t('assetLibrary.catalogFields.equipment_train_id') }}
            <ComfySingleSelect :id="trainSelectId" :label="t('assetLibrary.catalogFields.equipment_train_id')" :value="trainId" :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...(trains.state === 'ready' ? trains.data : []).map(item => ({ value: item.id, label: item.name }))]" @change="trainId = $event" />
          </label>
          <LibraryError v-if="trains.state === 'error'" :error="trains.error" />
          <dl v-if="train" class="ap-import-equipment">
            <template v-if="train.summary.camera"><dt>{{ t('assetLibrary.catalogFields.camera_id') }}</dt><dd>{{ train.summary.camera }}</dd></template>
            <template v-if="train.summary.primary_optics"><dt>{{ t('assetLibrary.importCompact.primaryOptics') }}</dt><dd>{{ train.summary.primary_optics }}</dd></template>
            <template v-for="item in train.summary.accessories" :key="item"><dt>{{ t('assetLibrary.importCompact.accessory') }}</dt><dd>{{ item }}</dd></template>
            <template v-for="item in train.summary.others" :key="item"><dt>{{ t('assetLibrary.importCompact.otherEquipment') }}</dt><dd>{{ item }}</dd></template>
          </dl>
          <label :for="filterSelectId">{{ t('assetLibrary.fields.filter') }}
            <ComfySingleSelect :id="filterSelectId" :label="t('assetLibrary.fields.filter')" :value="filter" :disabled="!trainId" :options="[{ value: 'unknown', label: t('assetLibrary.values.unknown') }, { value: 'none', label: t('assetLibrary.noFilter') }, ...(train?.filter_ids ?? []).map((id, index) => ({ value: id, label: train?.components?.find(item => item.id === id)?.name ?? train?.summary.filters[index] ?? id }))]" @change="filter = $event" />
          </label>
        </section>
        <CaptureFields v-if="capture" v-model="parameters" @binning-confirmed="binningConfirmed = true">
          <CameraPresetSelect :camera-id="trainId ? (train?.camera_id || null) : (cameraId || null)" :values="parameters" @binning-confirmed="binningConfirmed = true" />
        </CaptureFields>
        <section v-if="grouped && calibrationRows.length" class="ap-asset-section ap-asset-fields">
          <h3>{{ t('assetLibrary.calibration') }}</h3>
          <template v-if="masters.state === 'error'">
            <LibraryError :error="masters.error" />
            <p v-if="calibrationPending" role="status" class="ap-catalog-meta">{{ t('assetLibrary.calibrationRefreshRequired') }}</p>
            <div class="ap-assets-toolbar">
              <Button class="ap-native-button" type="button" variant="secondary" size="md" @click="refreshMasters">{{ t('actions.retry') }}</Button>
            </div>
          </template>
          <div v-for="row in calibrationRows" :key="row.type" class="ap-asset-field">
            <label :for="masterSelectId + '-' + row.type">{{ t('assetLibrary.values.' + row.type) }}</label>
            <div class="ap-asset-field-value">
              <ComfySingleSelect :id="masterSelectId + '-' + row.type" :label="t('assetLibrary.values.' + row.type)"
                :value="row.selected?.id ?? ''" :options="row.options"
                :disabled="busy || submissionStarted || masters.state !== 'ready' || row.options.length === 1"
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
        <section class="ap-asset-section ap-asset-fields">
          <label>{{ t('assetLibrary.fields.notes') }}<Textarea v-model="notes" class="ap-native-input" maxlength="4000" :rows="2" /></label>
        </section>
      </fieldset>

      <p v-if="busy" role="status">{{ t('states.loading') }}</p>
      <div v-if="results" role="status">
        <p>{{ t('assetLibrary.previewResult', { passed: results.file_count - results.failed - (results.skipped || 0), failed: results.failed,
          skipped: results.skipped || 0, size: formatBytes(results.size_bytes) }) }}</p>
        <p v-if="results.workspace_id">{{ t('assetLibrary.actualLocation', { name: policy?.workspaces.find(row => row.id === results?.workspace_id)?.name || results.workspace_id }) }}</p>
        <ul class="ap-assets-list">
          <li v-for="row in results.workspaces" :key="row.workspace_id">
            {{ policy?.workspaces.find(ws => ws.id === row.workspace_id)?.name || row.workspace_id }} ·
            {{ t('assetLibrary.plannedFiles', { count: row.file_count, size: formatBytes(row.size_bytes) }) }}
          </li>
        </ul>
        <ul v-if="results.errors?.length">
          <li v-for="row in results.errors" :key="row.entry">{{ row.entry }} · {{ errorText(t, row.code) }}</li>
        </ul>
      </div>
      <LibraryError v-if="error" :error="error" />
      <div class="ap-assets-toolbar ap-import-actions">
        <Button v-if="selected.length" type="button" class="ap-native-button" variant="primary" size="md"
          :disabled="busy || !canImport || selectionError || !name.trim() || parameters.binning === 'custom' || (!submissionStarted && calibrationPending)"
          @click="importSelected">{{ t(submissionStarted ? 'actions.retry' : 'assetLibrary.importNow') }}</Button>
        <Button v-if="busy" type="button" class="ap-native-button" variant="textonly" size="md" @click="action?.abort()">{{ t('storage.cancel') }}</Button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.ap-import-kind {
  justify-content: flex-start;
  min-height: 44px;
  height: auto;
  padding-block: 8px;
  text-align: left;
  white-space: normal;
}
.ap-import-kind-text { display: grid; gap: 3px; }
.ap-import-kind-description {
  color: var(--ap-text-muted, #999);
  font-size: 0.85em;
  line-height: 1.4;
}
.ap-import-actions { position: sticky; bottom: 0; z-index: 1; justify-content: flex-end; padding-block: 6px; background: var(--background, var(--ap-bg)); }
.ap-import-file { margin: 0; overflow-wrap: anywhere; color: var(--ap-text-muted, #999); font-size: 12px; }
</style>
