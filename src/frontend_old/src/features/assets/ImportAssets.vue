<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { fetchStorage } from '../../api/storage';
import { DisclosureChevron } from '../../shared/DisclosureChevron';
import { confirmAction } from '../../host/dialog';
import { formatBytes } from '../storage/format';
import { errorText } from '../../i18n/errorText';
import { ApiError, displayError } from '../../api/client';
import { useResource } from '../../shared/useResource';
import ImportForm from './ImportForm.vue';
import { catalogFromForm, emptyForm, type ImportForm as ImportFormState } from './importForm';
import LibraryError from './LibraryError.vue';
import { IssueNotice } from '../../shared/IssueNotice';
import { previewDirectImport, type DirectPreview, type ImportTicket } from './imports/api';
import DirectImportProgress from './DirectImportProgress.vue';
import { savedTicket, saveTicket } from './directTransfer';
import { taskReceipts } from '../tasks/taskState';

const props = defineProps<{ active: boolean; resumeTaskId?: string }>();
const emit = defineEmits<{ changed: []; close: []; completed: [] }>();
const { t } = useI18n();
const { resource: storage, refresh } = useResource(fetchStorage, true);
const form = ref<ImportFormState>(emptyForm());
const importForm = ref<{ pending: boolean }>();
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
const sourceFirst = ref(false);
const grouped = computed(() => form.value.kind === 'subframe_collection');
const calibrationPending = computed(() => importForm.value?.pending ?? false);
const error = shallowRef<unknown>();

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
watch(form, () => { if (!busy.value) invalidate(); }, { deep: true });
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
  if (!previous.length || !grouped.value) form.value.name = grouped.value ? entries[0].name.split('/')[0] : entries[0].name;
  page.value = 0;
  invalidate();
}
function selectFileList(event: Event) {
  const input = event.target as HTMLInputElement;
  if (input.files?.length) {
    if (sourceFirst.value) form.value.kind = input.files.length > 1 || input === directoryPicker.value ? 'subframe_collection' : 'image_result';
    appendFiles(input.files);
    sourceFirst.value = false;
  }
  input.value = '';
}
function removeEntry(id: string) {
  if (busy.value || submissionStarted.value) return;
  selected.value = selected.value.filter(entry => entry.id !== id);
  page.value = Math.min(page.value, Math.max(0, Math.ceil(selected.value.length / pageSize) - 1));
  invalidate();
}
function pick() {
  if (grouped.value) directoryPicker.value?.click();
  else filePicker.value?.click();
}
function chooseKind(kind: Selection) {
  if (selected.value.length) {
    selectionError.value = kind !== 'subframe_collection' && selected.value.length !== 1;
    if (!selectionError.value) form.value.kind = kind;
    return;
  }
  sourceFirst.value = false;
  form.value = emptyForm(kind);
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
  if (busy.value || !policy.value || !canImport.value || !selected.value.length || !form.value.name.trim() ||
      selectionError.value || form.value.parameters.binning === 'custom') return;
  if (submissionStarted.value) { submitAccepted(); return; }
  if (calibrationPending.value) return;
  const current = policy.value;
  invalidate();
  void run(async signal => {
    const config = catalogFromForm(form.value);
    const payload: Record<string, unknown> = {
      settings_revision: current.settings_revision, catalog: config,
      files: directFiles.value.map(file => ({ name: file.name, size_bytes: file.size, last_modified_ms: file.lastModified })),
    };
    if (form.value.projectId) payload.project = { project_id: form.value.projectId, parent_path: '/' };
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
      <Button type="button" variant="secondary" size="md" @click="refresh">{{ t('actions.retry') }}</Button>
    </div>
    <p v-else-if="!policy" role="status">{{ t('states.loading') }}</p>
    <template v-else>
      <IssueNotice v-if="!canImport" kind="warning" :title="t('assetLibrary.storageUnavailable')" evidence-key="assets-storage-unavailable" />
    </template>

    <DirectImportProgress v-if="directTicket" ref="directProgress" :ticket="directTicket" :files="directFiles"
      @changed="emit('changed')" @close="emit('close')" @completed="emit('completed')" @restart="restartDirect" />
    <template v-else>
      <div v-if="!selected.length && recoverable.length" class="ap-assets-toolbar">
        <Button v-for="item in recoverable" :key="item.operation_id" type="button" variant="secondary" size="md" :disabled="busy" @click="resumeDirect(item.operation_id)">
          {{ t('assetLibrary.resumeDirect', { id: item.operation_id.slice(0, 8), copied: item.receipt.copied || 0, total: item.receipt.total }) }}
        </Button>
      </div>
      <div v-if="!selected.length" class="ap-assets-form">
        <div class="ap-assets-toolbar">
          <Button type="button" variant="secondary" size="md" :disabled="busy || !canImport" @click="sourceFirst = true; copyFilesPicker?.click()">{{ t('assetLibrary.pickFile') }}</Button>
          <Button type="button" variant="secondary" size="md" :disabled="busy || !canImport" @click="sourceFirst = true; directoryPicker?.click()">{{ t('assetLibrary.pickDirectory') }}</Button>
        </div>
        <Button v-for="kind in types" :key="kind" class="ap-import-kind" variant="secondary" size="md"
          type="button" :disabled="busy || !canImport" @click="chooseKind(kind)">
          <span class="ap-import-kind-text">
            <span>{{ t('assetLibrary.importTypes.' + kind) }}</span>
            <small class="ap-import-kind-description">{{ t('assetLibrary.importTypeDescriptions.' + kind) }}</small>
          </span>
        </Button>
      </div>
      <section v-if="selected.length || grouped || selectionError" class="ap-asset-section">
        <div v-if="selected.length" class="ap-assets-toolbar">
          <Button v-for="kind in types" :key="kind" type="button" :variant="form.kind === kind ? 'primary' : 'secondary'"
            size="md" :disabled="busy || submissionStarted" :aria-pressed="form.kind === kind" @click="chooseKind(kind)">{{ t('assetLibrary.importTypes.' + kind) }}</Button>
        </div>
        <div class="ap-assets-toolbar">
          <Button v-if="selected.length" type="button" variant="secondary" size="md" :disabled="busy || submissionStarted || !canImport" @click="pick">
            {{ t(grouped ? 'assetLibrary.pickDirectory' : 'assetLibrary.pickFile') }}
          </Button>
          <Button v-if="grouped" type="button" variant="secondary" size="md" :disabled="busy || submissionStarted || !canImport" @click="copyFilesPicker?.click()">
            {{ t('assetLibrary.pickFile') }}
          </Button>
        </div>
        <p v-if="selectionError" role="alert">{{ t('assetLibrary.singleFileOnly') }}</p>
        <p v-if="selected.length && !grouped" class="ap-import-file">{{ selected[0].name }}</p>

        <div v-if="selected.length && grouped">
          <button type="button" class="ap-row ap-detail-toggle ap-tree-folder ap-frame-list-toggle" :aria-expanded="listExpanded" @click="listExpanded = !listExpanded">
            <DisclosureChevron />
            {{ t('assetLibrary.frameCount', { count: selected.length }) }}
          </button>
          <template v-if="listExpanded">
            <ul class="ap-assets-list">
              <li v-for="entry in visible" :key="entry.id" class="ap-frame-list-item">
                <span>{{ entry.name }}</span>
                <Button type="button" variant="textonly" size="icon" :disabled="busy || submissionStarted"
                  :aria-label="t('assetLibrary.removeEntry', { name: entry.name })" @click="removeEntry(entry.id)">
                  <i class="icon-[lucide--x] size-4" aria-hidden="true" />
                </Button>
              </li>
            </ul>
            <div v-if="selected.length > pageSize" class="ap-assets-toolbar">
              <Button type="button" variant="secondary" size="md" :disabled="page === 0" @click="page--">{{ t('assetLibrary.previous') }}</Button>
              <Button type="button" variant="secondary" size="md" :disabled="(page + 1) * pageSize >= selected.length" @click="page++">{{ t('assetLibrary.next') }}</Button>
            </div>
          </template>
        </div>
      </section>
      <fieldset v-if="selected.length" class="ap-assets-form ap-asset-form-body" :disabled="busy || submissionStarted">
        <ImportForm ref="importForm" :form="form" :disabled="busy || submissionStarted" :name-error="nameConflict" />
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
        <Button v-if="selected.length" type="button" variant="primary" size="md"
          :disabled="busy || !canImport || selectionError || !form.name.trim() || form.parameters.binning === 'custom' || (!submissionStarted && calibrationPending)"
          @click="importSelected">{{ t(submissionStarted ? 'actions.retry' : 'assetLibrary.importNow') }}</Button>
        <Button v-if="busy" type="button" variant="textonly" size="md" @click="action?.abort()">{{ t('storage.cancel') }}</Button>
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
  text-align: start;
  white-space: normal;
}
.ap-import-kind-text { display: grid; gap: 4px; }
.ap-import-kind-description {
  color: var(--ap-muted);
  font-size: 12px;
  line-height: 16px;
}
.ap-import-actions { position: sticky; bottom: 0; z-index: 1; justify-content: flex-end; padding-block: 8px; background: var(--background, var(--ap-bg)); }
.ap-import-file { margin: 0; overflow-wrap: anywhere; color: var(--ap-muted); font-size: 12px; }
</style>
