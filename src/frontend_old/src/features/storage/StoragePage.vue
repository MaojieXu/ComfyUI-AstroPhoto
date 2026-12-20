<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Input from '@comfyorg/design-system/input/Input';
import NumberField from '@comfyorg/design-system/number-field/NumberField';
import NumberFieldInput from '@comfyorg/design-system/number-field/NumberFieldInput';
import NumberFieldDecrement from '@comfyorg/design-system/number-field/NumberFieldDecrement';
import NumberFieldIncrement from '@comfyorg/design-system/number-field/NumberFieldIncrement';
import Slider from '@comfyorg/design-system/slider/Slider';
import Button from '@comfyorg/design-system/button/Button';
import Badge from '@comfyorg/design-system/badge/Badge';
import PopoverContent from '@comfyorg/design-system/popover/PopoverContent';
import Dialog from '@comfyorg/design-system/dialog/Dialog';
import DialogContent from '@comfyorg/design-system/dialog/DialogContent';
import DialogDescription from '@comfyorg/design-system/dialog/DialogDescription';
import DialogHeader from '@comfyorg/design-system/dialog/DialogHeader';
import DialogOverlay from '@comfyorg/design-system/dialog/DialogOverlay';
import DialogPortal from '@comfyorg/design-system/dialog/DialogPortal';
import DialogTitle from '@comfyorg/design-system/dialog/DialogTitle';
import { PopoverRoot, PopoverTrigger, TooltipProvider } from 'reka-ui';
import { ApiError, displayError } from '../../api/client';
import { nativePicker } from './nativePicker';
import { browseDirectory, mutate, removalPreview, type Storage, type Workspace } from '../../api/storage';
import type { Resource } from '../../shared/useResource';
import StorageError from './StorageError.vue';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { canvasPreview, canvasPreviewBounds, defaultPreviewFactor, getPreviewSettings, isDisplayFactor, previewFactors, previewFactorLabels,
  setCanvasPreview, setDefaultPreviewFactor } from '@/node_components/preview/settings';
import { formatBytes } from './format';
import { useStorageAction } from './useStorageAction';
import './storage.css';

const props = defineProps<{ resource: Resource<Storage>; refresh: () => void }>();
const { t } = useI18n();
const name = ref('');
const path = ref('');
const adding = ref(false);
const browsing = ref(false);
const removalOpen = ref(false);
const removalSource = ref<Workspace>();
const removalImpact = ref<{ impact_revision: string; path: string; offline: boolean;
  files: string[]; projects: string[]; calibrations: string[] }>();
const directoryPath = ref<string | null>(null);
const directoryParent = ref<string | null>(null);
const directories = ref<{ name: string; path: string }[]>([]);
const creatingDirectory = ref(false);
const directoryName = ref('');
const dragging = ref<string | null>(null);
const dragTarget = ref<string | null>(null);
const addId = useId();
const { pending, error, details, run } = useStorageAction();
const storage = computed(() => props.resource.state === 'ready' ? props.resource.data : undefined);
const disabled = computed(() => pending.value || !storage.value?.capabilities.write);
const previewOptions = computed(() => previewFactors.map(value => ({ value: String(value), label: t(previewFactorLabels[value]) })));
watch(() => !!storage.value, (ready, _, cleanup) => {
  if (!ready) return;
  const controller = new AbortController();
  cleanup(() => controller.abort());
  void getPreviewSettings(controller.signal).catch(error => {
    if (!controller.signal.aborted) console.warn('AstroPhoto preview settings are unavailable; the canvas keeps its defaults',
      displayError(error).code);
  });
}, { immediate: true });

function savePreviewFactor(value: string) {
  const factor = Number(value);
  if (disabled.value || !isDisplayFactor(factor) || factor === defaultPreviewFactor.value) return;
  void run(async signal => {
    await setDefaultPreviewFactor(factor, signal);
    if (!signal.aborted) props.refresh();
  });
}
const previewDraft = ref({ width: '480', max_height: '320' });
watch(canvasPreview, value => { previewDraft.value = { width: String(value.width), max_height: String(value.max_height) }; }, { immediate: true });
function savePreviewDimension(axis: 'width' | 'max_height') {
  const value = Number(previewDraft.value[axis]);
  if (disabled.value || !Number.isInteger(value) || value < canvasPreviewBounds.value.min || value > canvasPreviewBounds.value.max) {
    previewDraft.value[axis] = String(canvasPreview.value[axis]);
    return;
  }
  if (value === canvasPreview.value[axis]) return;
  void run(async signal => { await setCanvasPreview(axis, value, signal); if (!signal.aborted) props.refresh(); });
}
const cacheLimit = ref('');
const cacheLimitTouched = ref(false);
const cacheLimitValue = computed(() => Number(cacheLimit.value));
const cacheLimitValid = computed(() => cacheLimitValue.value > 0 && cacheLimitValue.value <= 100000);
const cacheSliderMax = 200;
const cacheSliderValue = computed(() => [
  Math.min(cacheSliderMax, Math.max(1, Math.round(cacheLimitValue.value || 1))),
]);
watch(() => storage.value?.cache.max_size_gb, limit => { cacheLimit.value = limit?.toString() ?? ''; }, { immediate: true });
const configuredVolumes = computed(() => storage.value?.volumes?.filter(volume => volume.quota_bytes !== null) ?? []);
const breadcrumbs = computed(() => {
  const current = directoryPath.value;
  if (!current) return [];
  const windows = /^[A-Za-z]:[\\/]/.test(current);
  const separator = windows ? '\\' : '/';
  const parts = current.split(/[\\/]+/).filter(Boolean);
  let accumulated = windows ? parts.shift() + separator : separator;
  const result = [{ name: accumulated, path: accumulated }];
  for (const part of parts) {
    accumulated = accumulated.endsWith(separator) ? accumulated + part : accumulated + separator + part;
    result.push({ name: part, path: accumulated });
  }
  return result;
});

function add() {
  const input = { path: path.value.trim(), name: name.value.trim() };
  if (disabled.value || !adding.value || !input.name || !input.path) return;
  void run(async signal => {
    await mutate('/storage/locations', input, signal);
    if (signal.aborted) return;
    name.value = '';
    path.value = '';
    adding.value = false;
    props.refresh();
  });
}

function saveCacheLimit() {
  cacheLimitTouched.value = true;
  const current = storage.value;
  if (!current || disabled.value || !cacheLimitValid.value || cacheLimitValue.value === current.cache.max_size_gb) return;
  void run(async signal => {
    await mutate('/storage/settings', {
      expected_revision: current.settings_revision, cache: { max_size_gb: cacheLimitValue.value },
    }, signal, 'PATCH');
    if (!signal.aborted) props.refresh();
  });
}

function updateCacheLimit(value: number) {
  cacheLimit.value = String(value);
}

function commitCacheSlider(values: number[]) {
  updateCacheLimit(values[0]);
  saveCacheLimit();
}

function browseDirectories(target: string | null = null) {
  browsing.value = true;
  void run(async signal => {
    const data = await browseDirectory(target, false, signal);
    if (signal.aborted) return;
    directoryPath.value = data.path;
    directoryParent.value = data.parent;
    directories.value = data.directories;
  });
}

function pickNativeDirectory() {
  void run(async signal => {
    const result = await nativePicker('folder', signal);
    if (result.status === 'selected' && result.path) path.value = result.path;
    else if (result.status === 'unavailable') browseAfterNative.value = true;
    else if (result.status === 'busy') throw new ApiError('STORAGE_BUSY');
  }).then(() => {
    if (browseAfterNative.value) { browseAfterNative.value = false; browseDirectories(); }
  });
}
const browseAfterNative = ref(false);

function chooseDirectory() {
  if (directoryPath.value === null) return;
  path.value = directoryPath.value;
  browsing.value = false;
}

function createDirectory() {
  const parent = directoryPath.value;
  const folderName = directoryName.value.trim();
  if (!parent || !folderName) return;
  void run(async signal => {
    const result = await mutate('/storage/directories', { parent, name: folderName }, signal);
    if (signal.aborted) return;
    if (typeof result.path !== 'string') throw new ApiError('schema');
    const listing = await browseDirectory(result.path, false, signal);
    if (signal.aborted) return;
    directoryPath.value = listing.path;
    directoryParent.value = listing.parent;
    directories.value = listing.directories;
    creatingDirectory.value = false;
    directoryName.value = '';
  });
}

const editing = ref<Workspace>();
const locationOpen = ref(false);
const locationLimits = ref<Record<string, string>>({});
const locationLimitError = ref('');
watch(() => storage.value?.settings_revision, () => { locationLimits.value = {}; });

function locationLimit(row: Workspace) {
  return locationLimits.value[row.id] ?? (row.quota_bytes == null ? '' : String(row.quota_bytes / 1073741824));
}

function locationSliderMax(row: Workspace) {
  return Math.max(1, Math.ceil(((row.free_bytes ?? 0) + (row.used_bytes ?? 0) + (row.reserved_bytes ?? 0)) / 1073741824), Math.ceil((row.quota_bytes ?? 0) / 1073741824));
}

function updateLocationLimit(row: Workspace, value: string) {
  locationLimits.value[row.id] = value;
}

function saveLocationLimit(row: Workspace) {
  const draft = locationLimit(row).trim();
  const quota = draft ? Number(draft) * 1073741824 : null;
  if (quota !== null && (!Number.isSafeInteger(quota) || quota < 0)) {
    locationLimitError.value = 'storage.invalidLimit';
    return;
  }
  locationLimitError.value = '';
  if (quota === (row.quota_bytes ?? null)) return;
  void updatePolicy(storage.value?.workspaces ?? [], { ...currentQuotas(), [row.id]: quota }, { kind: 'quota', location_id: row.id });
}

function setLocationOpen(open: boolean, workspace: Workspace) {
  if (pending.value) return;
  if (open) {
    editing.value = { ...workspace };
    error.value = '';
  }
  locationOpen.value = open;
}

function previewRemoval(workspace: Workspace) {
  if (disabled.value || (storage.value?.workspaces.length ?? 0) < 2) return;
  setLocationOpen(false, workspace);
  removalSource.value = workspace;
  removalImpact.value = undefined;
  removalOpen.value = true;
  void run(async signal => {
    const data = await removalPreview(workspace.id, workspace.revision, signal);
    if (!signal.aborted) removalImpact.value = data;
  });
}

function confirmRemoval() {
  const source = removalSource.value;
  const impact = removalImpact.value;
  if (disabled.value || !source || !impact) return;
  removalImpact.value = undefined;
  void run(async signal => {
    await mutate('/storage/locations/' + encodeURIComponent(source.id), {
      expected_revision: source.revision, impact_revision: impact.impact_revision,
    }, signal, 'DELETE', null);
    if (!signal.aborted) {
      removalOpen.value = false;
      props.refresh();
    }
  });
}

async function updatePolicy(order: Workspace[], quotas: Record<string, number | null>, intent: { kind: 'reorder' } | { kind: 'quota'; location_id: string }) {
  const current = storage.value;
  if (!current || disabled.value) return;
  await run(async signal => {
    await mutate('/storage/location-policy', {
      expected_revision: current.settings_revision, order: order.map(row => row.id), quotas, intent,
    }, signal, 'PUT');
    if (!signal.aborted) props.refresh();
  });
}

function currentQuotas() {
  return Object.fromEntries((storage.value?.workspaces ?? []).map(row => [row.id, row.quota_bytes ?? null]));
}

function move(index: number, direction: number) {
  const rows = [...(storage.value?.workspaces ?? [])];
  const target = index + direction;
  if (target < 0 || target >= rows.length) return;
  [rows[index], rows[target]] = [rows[target], rows[index]];
  void updatePolicy(rows, currentQuotas(), { kind: 'reorder' });
}

function startDrag(event: DragEvent, workspace: Workspace) {
  if (disabled.value || !event.dataTransfer || (storage.value?.workspaces.length ?? 0) < 2) {
    event.preventDefault();
    return;
  }
  dragging.value = workspace.id;
  event.dataTransfer.effectAllowed = 'move';
  event.dataTransfer.setData('text/plain', workspace.id);
}

function endDrag() {
  dragging.value = null;
  dragTarget.value = null;
}

function dragOver(event: DragEvent, workspace: Workspace) {
  if (!dragging.value || dragging.value === workspace.id || disabled.value) return;
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
  dragTarget.value = workspace.id;
}

function drop(event: DragEvent, target: Workspace) {
  if (!dragging.value || disabled.value) return;
  event.preventDefault();
  const rows = [...(storage.value?.workspaces ?? [])];
  const from = rows.findIndex(row => row.id === dragging.value);
  const to = rows.findIndex(row => row.id === target.id);
  endDrag();
  if (from < 0 || to < 0 || from === to) return;
  const [item] = rows.splice(from, 1);
  rows.splice(to, 0, item);
  void updatePolicy(rows, currentQuotas(), { kind: 'reorder' });
}

</script>

<template>
  <template v-if="resource.state === 'error'">
    <StorageError :code="resource.error.code" :retry="refresh" log-only />
    <Button type="button" variant="secondary" size="md" @click="refresh()">{{ t('actions.refresh') }}</Button>
  </template>
  <p v-else-if="!storage" role="status">{{ t('states.loading') }}</p>
  <div v-else class="ap-storage">
    <p v-if="storage.pending_deletion_cleanup" role="status">{{ t('storage.pendingDeletionCleanup', { count: storage.pending_deletion_cleanup }) }}</p>
    <p v-if="locationLimitError" role="alert">{{ t(locationLimitError) }}</p>
    <StorageError v-if="!storage.capabilities.write" code="UNAUTHORIZED_STORAGE_OPERATION" log-only />
    <StorageError v-if="error && !removalOpen" :code="error" :notify="typeof details?.operation_id !== 'string'" log-only />
    <Button v-if="error === 'REVISION_CONFLICT'" type="button" variant="secondary" size="md" @click="refresh()">
      {{ t('actions.refresh') }}
    </Button>
    <section class="ap-storage-group ap-storage-first-group">
      <div class="ap-storage-group-heading">
        <h3>{{ t('storage.workspaces') }}</h3>
        <Button type="button" class="ap-workspace-add" variant="secondary" size="md" :aria-expanded="adding" :aria-controls="addId"
          :disabled="disabled" @click="adding = !adding">
          <i :class="adding ? 'icon-[lucide--minus]' : 'icon-[lucide--plus]'" class="size-4" aria-hidden="true" /> {{ t('storage.add') }}
        </Button>
      </div>
      <form :id="addId" :hidden="!adding" @submit.prevent="add">
        <fieldset class="ap-storage-fields ap-location-form-fields" :disabled="disabled">
          <label>{{ t('storage.name') }}<Input v-model="name" required /></label>
          <label>{{ t('storage.path') }}<Input v-model="path" required /></label>
          <div class="ap-storage-actions ap-location-form-actions">
            <Button type="button" variant="secondary" size="md" @click="pickNativeDirectory">{{ t('storage.browseDirectories') }}</Button>
            <Button type="submit" variant="primary" size="md" :disabled="!name.trim() || !path.trim()">
              {{ t('storage.save') }}
            </Button>
          </div>
        </fieldset>
      </form>
      <Dialog v-model:open="browsing">
        <DialogPortal><DialogOverlay />
          <DialogContent size="sm" :aria-describedby="undefined">
            <div class="astrophoto-ui ap-dialog-scope">
            <DialogHeader>
              <DialogTitle>{{ t('storage.browseDirectories') }}</DialogTitle>
              <Button type="button" variant="muted-textonly" size="icon" icon="icon-[lucide--x]" :aria-label="t('storage.closeDirectory')" @click="browsing = false" />
            </DialogHeader>
            <div class="ap-directory-dialog-body">
          <nav class="ap-directory-breadcrumbs" :aria-label="t('storage.currentPath')">
            <Button type="button" class="ap-directory-crumb" variant="textonly" size="sm" :disabled="pending" @click="browseDirectories()">{{ t('storage.directoryRoots') }}</Button>
            <template v-for="crumb in breadcrumbs" :key="crumb.path">
              <span aria-hidden="true">/</span>
              <Button type="button" class="ap-directory-crumb" variant="textonly" size="sm" :disabled="pending" @click="browseDirectories(crumb.path)">{{ crumb.name }}</Button>
            </template>
          </nav>
          <StorageError v-if="error" :code="error" log-only />
          <Button v-if="directoryPath !== null" type="button" variant="textonly" size="md"
            :disabled="pending" @click="browseDirectories(directoryParent)">{{ t('storage.directoryUp') }}</Button>
          <p v-if="pending" role="status">{{ t('states.loading') }}</p>
          <ul v-else class="ap-directory-list">
            <li v-for="directory in directories" :key="directory.path">
              <Button type="button" class="ap-directory-entry" variant="textonly" size="md" @click="browseDirectories(directory.path)"><i class="icon-[lucide--folder] size-4" aria-hidden="true" />{{ directory.name }}</Button>
            </li>
          </ul>
          <p v-if="directoryPath" class="ap-storage-path">{{ directoryPath }}</p>
          <div v-if="directoryPath !== null" class="ap-storage-actions">
            <Button v-if="!creatingDirectory" type="button" variant="secondary" size="md" :disabled="pending" @click="creatingDirectory = true">{{ t('storage.newFolder') }}</Button>
            <template v-else>
              <label>{{ t('storage.folderName') }} <Input v-model="directoryName" :disabled="pending" /></label>
              <Button type="button" variant="secondary" size="md" :disabled="pending" @click="creatingDirectory = false">{{ t('storage.cancelDirectory') }}</Button>
              <Button type="button" variant="primary" size="md" :disabled="pending || !directoryName.trim()" @click="createDirectory">{{ t('storage.createFolder') }}</Button>
            </template>
          </div>
          <div class="ap-storage-actions">
            <Button type="button" variant="textonly" size="md" @click="browsing = false">{{ t('storage.cancelDirectory') }}</Button>
            <Button type="button" variant="primary" size="md" :disabled="pending || directoryPath === null"
              @click="chooseDirectory">{{ t('storage.chooseDirectory') }}</Button>
          </div>
            </div>
            </div>
          </DialogContent>
        </DialogPortal>
      </Dialog>
      <Dialog v-model:open="removalOpen">
        <DialogPortal>
          <DialogOverlay />
          <DialogContent v-if="removalSource" size="sm">
            <div class="astrophoto-ui ap-dialog-scope">
            <DialogHeader><DialogTitle>{{ t('storage.removeLocationTitle') }}</DialogTitle></DialogHeader>
            <div class="ap-directory-dialog-body ap-storage-fields">
          <DialogDescription>{{ t('storage.removeHelp', { name: removalSource.name }) }}</DialogDescription>
          <StorageError v-if="error" :code="error" :notify="false" />
          <p v-if="pending" role="status">{{ t('states.loading') }}</p>
          <template v-if="removalImpact">
            <p class="ap-storage-path">{{ removalImpact.path }}</p>
            <p>{{ t(removalImpact.offline ? 'storage.removeOffline' : 'storage.removeOnline') }}</p>
            <details v-for="part in (['files', 'projects', 'calibrations'] as const)" :key="part" v-show="removalImpact[part].length">
              <summary>{{ t('storage.removalImpact.' + part, { count: removalImpact[part].length }) }}</summary>
              <ul class="ap-directory-list">
                <li v-for="entry in removalImpact[part]" :key="entry">{{ entry }}</li>
              </ul>
            </details>
          </template>
          <div class="ap-storage-actions">
            <Button type="button" variant="textonly" size="md" @click="removalOpen = false">{{ t('storage.cancelDirectory') }}</Button>
            <Button type="button" variant="primary" size="md"
              :disabled="disabled || !removalImpact" @click="confirmRemoval">
              {{ t('storage.confirmRemove') }}
            </Button>
          </div>
            </div>
            </div>
          </DialogContent>
        </DialogPortal>
      </Dialog>
            <ul class="ap-workspace-list">
        <li v-for="(workspace, index) in storage.workspaces" :key="workspace.id" class="ap-workspace-row"
          :class="{ 'ap-location-drop-target': dragTarget === workspace.id }"
          @dragover="dragOver($event, workspace)" @drop="drop($event, workspace)" @dragend="endDrag">
          <div class="ap-storage-meta">
            <Button class="ap-location-drag" variant="muted-textonly" size="icon-sm" as-child>
            <button type="button" :draggable="!disabled && storage.workspaces.length > 1"
              :aria-label="t('storage.dragLocation', { name: workspace.name })"
              :title="t('storage.dragLocation', { name: workspace.name })"
              @dragstart="startDrag($event, workspace)" @dragend="endDrag" @keydown.up.prevent="move(index, -1)" @keydown.down.prevent="move(index, 1)"><i class="icon-[lucide--grip-vertical]" aria-hidden="true" /></button>
            </Button>
            <strong>{{ workspace.name }}</strong>
            <Badge v-if="index === 0" variant="square" severity="secondary">{{ t('storage.preferred') }}</Badge>
            <TooltipProvider :delay-duration="0" :disable-hoverable-content="true">
              <Button type="button" variant="muted-textonly" size="icon-sm"
                icon="icon-[lucide--info]" :aria-label="t('storage.path')" :tooltip="workspace.root_path" />
            </TooltipProvider>
            <PopoverRoot :open="locationOpen && editing?.id === workspace.id" @update:open="setLocationOpen($event, workspace)">
              <PopoverTrigger as-child><Button type="button" class="ap-location-trigger" variant="muted-textonly" size="icon" icon="icon-[lucide--ellipsis]" :aria-label="t('storage.workspaceActions', { name: workspace.name })" /></PopoverTrigger>
              <PopoverContent class="ap-location-popover" align="end" :side-offset="4" @interact-outside="pending && $event.preventDefault()" @escape-key-down="pending && $event.preventDefault()">
              <div class="astrophoto-ui ap-dialog-scope ap-location-popover-scope">
                  <Button type="button" variant="textonly" size="sm" :disabled="disabled || storage.workspaces.length <= 1" :title="storage.workspaces.length <= 1 ? t('storage.lastLocation') : undefined" @click="previewRemoval(workspace)">{{ t('storage.remove') }}</Button>
              </div>
              </PopoverContent>
            </PopoverRoot>
          </div>
          <p class="ap-storage-meta">
            <Badge variant="square" severity="secondary" :data-state="workspace.status">
              <template v-if="['online', 'offline'].includes(workspace.status)" #icon><span class="ap-storage-status-dot" :data-state="workspace.status" aria-hidden="true" /></template>
              {{ t('storage.states.' + workspace.status) }}
            </Badge>
            <small :class="{ 'ap-capacity-warning': workspace.status !== 'offline' && workspace.underlying_status !== 'offline' && workspace.free_bytes != null && workspace.free_bytes <= 1073741824 }">{{ workspace.status === 'offline' || workspace.underlying_status === 'offline' || workspace.free_bytes == null ? t('storage.spaceUnavailable') : t('storage.free') + ' ' + formatBytes(workspace.free_bytes) }}</small>
            <small v-if="workspace.quota_bytes != null" :class="{ 'ap-capacity-warning': workspace.used_bytes != null && workspace.used_bytes >= workspace.quota_bytes * 0.9 }">{{ t('storage.locationUsage', { used: workspace.used_bytes == null ? t('storage.spaceUnavailable') : formatBytes(workspace.used_bytes), limit: formatBytes(workspace.quota_bytes) }) }}</small>
            <small v-if="workspace.missing_count">{{ t('storage.missingFiles', { count: workspace.missing_count }) }}</small>
          </p>
          <div class="ap-cache-row">
            <label :for="'location-limit-' + workspace.id">{{ t('storage.locationLimitUnit') }}</label>
            <Slider class="ap-cache-slider" :min="0" :max="locationSliderMax(workspace)" :step="1"
              :disabled="disabled || workspace.free_bytes == null || workspace.status === 'offline'"
              :aria-label="t('storage.locationLimit')"
              :model-value="[Math.min(locationSliderMax(workspace), Number(locationLimit(workspace) || ((workspace.free_bytes ?? 0) / 1073741824)))]"
              @update:model-value="values => values?.length && updateLocationLimit(workspace, String(values[0]))"
              @value-commit="values => { updateLocationLimit(workspace, String(values[0])); saveLocationLimit(workspace); }" />
            <NumberField :id="'location-limit-' + workspace.id" class="ap-cache-number"
              :model-value="locationLimit(workspace) ? Number(locationLimit(workspace)) : undefined"
              :min="0" :step="1" :allow-invalid="true" :focus-on-change="false" :disabled="disabled"
              @update:model-value="value => updateLocationLimit(workspace, String(value))">
              <NumberFieldDecrement :aria-label="t('storage.decrement')" @click="saveLocationLimit(workspace)" />
              <NumberFieldInput :aria-label="t('storage.locationLimit')"
                :placeholder="workspace.free_bytes == null ? '—' : (workspace.free_bytes / 1073741824).toFixed(2)"
                @input="updateLocationLimit(workspace, ($event.target as HTMLInputElement).value)"
                @blur="saveLocationLimit(workspace)" @keydown.enter.prevent="saveLocationLimit(workspace)" />
              <NumberFieldIncrement :aria-label="t('storage.increment')" @click="saveLocationLimit(workspace)" />
            </NumberField>
          </div>
        </li>
      </ul>
    </section>
    <section v-if="configuredVolumes.length" class="ap-storage-group">
      <h3>{{ t('storage.volumeQuota') }}</h3>
      <div v-for="volume in configuredVolumes" :key="volume.id" class="ap-storage-fields">
        <p>{{ storage.workspaces.filter(workspace => volume.workspace_ids.includes(workspace.id)).map(workspace => workspace.name).join(' · ') }}</p>
        <p>{{ t('storage.quotaBalance', {
          quota: formatBytes(volume.quota_bytes), remaining: formatBytes(volume.remaining_quota_bytes),
        }) }}</p>
      </div>
    </section>
    <section class="ap-storage-group ap-cache-group">
      <h3>{{ t('storage.cacheSettings') }}</h3>
      <div>
        <div class="ap-cache-row">
          <div class="ap-cache-label">
            <label :id="`${addId}-cache-label`" :for="`${addId}-cache`">{{ t('storage.limit') }}</label>
            <TooltipProvider :delay-duration="0" :disable-hoverable-content="true">
              <Button type="button" variant="muted-textonly" size="icon-sm"
                icon="icon-[lucide--info]" :aria-label="t('storage.cacheLimitHelpTitle')"
                :tooltip="t('storage.cacheLimitHelp')" />
            </TooltipProvider>
          </div>
          <Slider class="ap-cache-slider" :model-value="cacheSliderValue" :min="1" :max="cacheSliderMax" :step="1"
            :disabled="disabled" :aria-labelledby="`${addId}-cache-label`"
            @update:model-value="values => values?.length && updateCacheLimit(values[0])"
            @value-commit="commitCacheSlider" />
          <NumberField :id="`${addId}-cache`" class="ap-cache-number" :model-value="cacheLimitValue"
            :disabled="disabled" :step="1" :allow-invalid="true" :focus-on-change="false" @update:model-value="updateCacheLimit">
            <NumberFieldDecrement :aria-label="t('storage.decrement')" @click="saveCacheLimit" />
            <NumberFieldInput :aria-invalid="cacheLimitTouched && !cacheLimitValid"
              @input="cacheLimit = ($event.target as HTMLInputElement).value"
              @blur="saveCacheLimit" @keydown.enter.prevent="saveCacheLimit" />
            <NumberFieldIncrement :aria-label="t('storage.increment')" @click="saveCacheLimit" />
          </NumberField>
        </div>
        <p v-if="cacheLimitTouched && !cacheLimitValid" role="alert">{{ t('storage.invalidCacheLimit') }}</p>
      </div>
    </section>
    <section class="ap-storage-group ap-cache-group">
      <h3>{{ t('storage.previewSettings') }}</h3>
      <div class="ap-cache-row">
        <div class="ap-cache-label">
          <label :for="`${addId}-preview-factor`">{{ t('storage.defaultPreviewResolution') }}</label>
          <TooltipProvider :delay-duration="0" :disable-hoverable-content="true">
            <Button type="button" variant="muted-textonly" size="icon-sm" icon="icon-[lucide--info]"
              :aria-label="t('storage.previewResolutionHelpTitle')" :tooltip="t('storage.previewResolutionHelp')" />
          </TooltipProvider>
        </div>
        <ComfySingleSelect :id="`${addId}-preview-factor`" :label="t('storage.defaultPreviewResolution')"
          :value="String(defaultPreviewFactor)" :options="previewOptions" :disabled="disabled" @change="savePreviewFactor" />
      </div>
      <div v-for="axis in (['width', 'max_height'] as const)" :key="axis" class="ap-cache-row">
        <div class="ap-cache-label">
          <label :for="`${addId}-preview-${axis}`">{{ t(axis === 'width' ? 'storage.previewMaxWidth' : 'storage.previewMaxHeight') }}</label>
          <TooltipProvider :delay-duration="0" :disable-hoverable-content="true">
            <Button type="button" variant="muted-textonly" size="icon-sm" icon="icon-[lucide--info]"
              :aria-label="t('storage.previewSizeHelpTitle')" :tooltip="t('storage.previewSizeHelp')" />
          </TooltipProvider>
        </div>
        <NumberField :id="`${addId}-preview-${axis}`" class="ap-cache-number" :model-value="Number(previewDraft[axis])"
          :min="canvasPreviewBounds.min" :max="canvasPreviewBounds.max" :step="1" :disabled="disabled" :allow-invalid="true" :focus-on-change="false"
          @update:model-value="value => { previewDraft[axis] = String(value); }">
          <NumberFieldDecrement :aria-label="t('storage.decrement')" @click="savePreviewDimension(axis)" />
          <NumberFieldInput :aria-label="t(axis === 'width' ? 'storage.previewMaxWidth' : 'storage.previewMaxHeight')"
            @input="previewDraft[axis] = ($event.target as HTMLInputElement).value"
            @blur="savePreviewDimension(axis)" @keydown.enter.prevent="savePreviewDimension(axis)" />
          <NumberFieldIncrement :aria-label="t('storage.increment')" @click="savePreviewDimension(axis)" />
        </NumberField>
      </div>
    </section>
  </div>
</template>
