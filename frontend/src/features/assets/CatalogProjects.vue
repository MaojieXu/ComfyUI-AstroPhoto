<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import SearchInput from '@comfyorg/design-system/search-input/SearchInput';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import Checkbox from '@comfyorg/design-system/checkbox/Checkbox';
import Menu from '@comfyorg/design-system/menu/Menu';
import { usePointMenu } from '@comfyorg/design-system/lib/menu/usePointMenu';
import type { MenuItem } from '@comfyorg/design-system/lib/menu/types';
import { ApiError, getJson, isRecord, requestJson } from '../../api/client';
import { useResource } from '../../shared/useResource';
import { SearchField } from '../../shared/SearchField';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { BackButton } from '../../shared/BackButton';
import { DisclosureChevron } from '../../shared/DisclosureChevron';
import { fetchStorage } from '../../api/storage';
import { subscribeLibraryChanges } from '../../host/libraryChanges';
import AssetFilterPopover from './AssetFilterPopover.vue';
import { facetGroups, matchesFacet, validFacetRecord, type FacetFilters, type FacetRecord } from './assetFacets';
import CatalogDetails from './CatalogDetails.vue';
import ProjectSubframes from './ProjectSubframes.vue';
import LibraryError from './LibraryError.vue';
import { allCatalogRows, readDocument, type Asset } from '../../api/assets';

const { t } = useI18n();
const emit = defineEmits<{ source: [value: { asset: Asset } | { collectionId: string }]; sourceDrag: [event: DragEvent, id: string, group: boolean]; sourceDragEnd: []; notice: [message: string] }>();
const base = '/astrophoto/v1/catalog';
type RecordInfo = { id: string; name: string; revision: number; notes?: string | null };
type Node = RecordInfo & { parent_id: string | null } & (
  { kind: 'folder'; resource_id: null } |
  { kind: 'subframe_collection'; resource_id: string; resource_name: string; asset_type: 'subframe_collection' } |
  { kind: 'video'; resource_id: string; resource_name: string; asset_type: 'video' } |
  { kind: 'image_result'; resource_id: string; resource_name: string; asset_type: 'image_result' | 'master_frame' }
);
type ProjectData = { project: RecordInfo; items: Node[] };
type Selection = { projectId: string; nodeId: string | null };
type TreeItem = { row: Node; path: string; depth: number };
const query = ref('');
const pickerQuery = ref('');
const pickerText = ref('');
const pickerFilters = ref<FacetFilters>({});
const pickerTarget = ref<{ projectId: string; projectName: string; parentId: string | null; parentPath: string } | null>(null);
const selected = ref<Selection | null>(null);
const expandedProjects = ref<string[]>([]);
const expandedFolders = ref<string[]>([]);
const expandedCollections = ref(new Set<string>());
const frameCounts = ref<Record<string, number>>({});
const projectData = ref<Record<string, ProjectData>>({});
const projectLoads = new Map<string, AbortController>();
const mode = ref('');
const name = ref('');
const notes = ref('');
const checked = ref<string[]>([]);
const target = shallowRef<Node>();
const detail = shallowRef<Node>();
const moveParent = ref('');
const menu = ref('');
const { open: pointOpen, menuProps, show: showPointMenu, hide: hidePointMenu } = usePointMenu();
const busy = ref(false);
const error = shallowRef<unknown>();
const root = ref<HTMLElement | null>(null);
const edit = ref<{ type: 'create-project' | 'create-folder' | 'rename-project' | 'rename-node'; projectId?: string; nodeId?: string; parentId?: string | null } | null>(null);
const editName = ref('');
const editError = shallowRef<unknown>();
const message = ref('');
const dragging = ref<{ projectId: string; nodeId: string } | null>(null);
const dropTarget = ref<string | null>(null);
let expandTimer: ReturnType<typeof setTimeout> | undefined;

const { resource: projects, refresh: refreshProjects } = useResource(signal => allCatalogRows<RecordInfo>(base + '/projects', signal,
  row => typeof row.revision === 'number' && Number.isSafeInteger(row.revision) && row.revision >= 1));
const { resource: choices, refresh: refreshChoices } = useResource(computed(() => {
  const open = mode.value === 'assets';
  return (signal: AbortSignal) => open ? allCatalogRows<FacetRecord>(base + '/assets', signal, validFacetRecord) : Promise.resolve([]);
}), true);
const { resource: storage } = useResource(fetchStorage);
const pickerRows = computed(() => choices.value.state === 'ready' ? choices.value.data : []);
const pickerWorkspaces = computed(() => storage.value.state === 'ready' ? storage.value.data.workspaces : []);
const pickerGroups = computed(() => facetGroups(pickerRows.value, pickerQuery.value, pickerFilters.value, t, pickerWorkspaces.value));
const pickerResults = computed(() => pickerRows.value.filter(row => matchesFacet(row, pickerQuery.value, pickerFilters.value, t, pickerWorkspaces.value)).sort((a, b) => a.name.localeCompare(b.name)));
function changePickerFilter(key: string, value: string) {
  const current = pickerFilters.value[key] || [];
  pickerFilters.value = { ...pickerFilters.value, [key]: current.includes(value) ? current.filter(item => item !== value) : [...current, value] };
}
const projectId = computed(() => selected.value?.projectId || '');
const current = computed(() => projectData.value[projectId.value]);
const selectedNode = computed(() => current.value?.items.find(row => row.id === selected.value?.nodeId));
const destination = computed(() => selectedNode.value?.kind === 'folder' ? selectedNode.value.id : selectedNode.value?.parent_id ?? null);
const alreadyAdded = computed(() => new Set((projectData.value[pickerTarget.value?.projectId || '']?.items || []).filter(row => row.kind !== 'folder').map(row => row.resource_id)));
function setPickerChecked(id: string, selected: boolean | 'indeterminate') {
  checked.value = selected === true ? [...checked.value, id] : checked.value.filter(value => value !== id);
}
const detailAsset = computed(() => {
  const row = detail.value;
  if (!row?.resource_id) return undefined;
  const catalogKind = row.kind === 'video' ? 'video' : 'image_result';
  return { id: row.resource_id, catalog_resource: catalogKind, attributes: {
    role: row.asset_type === 'master_frame' ? 'master_frame' : row.asset_type === 'image_result' ? 'processed' : null,
  } };
});
function addDetailSource() {
  const id = detailAsset.value?.id;
  if (id) void run(async () => {
    const asset = await readDocument('assets', id, new AbortController().signal);
    emit('source', { asset });
  });
}
const projectRows = computed(() => projects.value.state === 'ready' ? projects.value.data : []);
function endpoint(id: string) { return base + '/projects/' + encodeURIComponent(id); }
function parseProjectData(value: unknown, id: string): ProjectData {
  if (!isRecord(value) || !isRecord(value.project) || value.project.id !== id ||
      typeof value.project.name !== 'string' || !value.project.name ||
      typeof value.project.revision !== 'number' || !Number.isSafeInteger(value.project.revision) || value.project.revision < 1 || !Array.isArray(value.items)) throw new ApiError('schema');
  const ids = new Set<string>();
  for (const item of value.items) {
    if (!isRecord(item) || typeof item.id !== 'string' || !item.id || ids.has(item.id) ||
        typeof item.name !== 'string' || !item.name || typeof item.revision !== 'number' || !Number.isSafeInteger(item.revision) || item.revision < 1 ||
        !(item.parent_id === null || typeof item.parent_id === 'string' && !!item.parent_id)) throw new ApiError('schema');
    ids.add(item.id);
    if (item.kind === 'folder') {
      if (item.resource_id !== null) throw new ApiError('schema');
    } else if (typeof item.kind !== 'string' || !['subframe_collection', 'video', 'image_result'].includes(item.kind) ||
        typeof item.resource_id !== 'string' || !item.resource_id || typeof item.resource_name !== 'string' || !item.resource_name ||
        (item.kind === 'image_result' ? typeof item.asset_type !== 'string' || !['image_result', 'master_frame'].includes(item.asset_type) : item.asset_type !== item.kind)) {
      throw new ApiError('schema');
    }
  }
  return value as ProjectData;
}
async function loadProject(id: string) {
  projectLoads.get(id)?.abort();
  const controller = new AbortController();
  projectLoads.set(id, controller);
  try {
    const data = parseProjectData(await getJson(endpoint(id), controller.signal), id);
    if (controller.signal.aborted) return false;
    projectData.value = { ...projectData.value, [id]: data };
    return true;
  } catch (cause) {
    if (!controller.signal.aborted) throw cause;
    return false;
  } finally {
    if (projectLoads.get(id) === controller) projectLoads.delete(id);
  }
}
async function run(action: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true; error.value = undefined;
  try { await action(); } catch (cause) { error.value = cause; } finally { busy.value = false; }
}
function tree(id: string): TreeItem[] {
  const result: TreeItem[] = [];
  const children = new Map<string | null, Node[]>();
  for (const row of projectData.value[id]?.items || []) children.set(row.parent_id, [...(children.get(row.parent_id) || []), row]);
  function walk(parent: string | null, path: string, depth: number) {
    for (const row of children.get(parent) || []) {
      const next = path + '/' + row.name;
      result.push({ row, path: next, depth });
      if (row.kind === 'folder') walk(row.id, next, depth + 1);
    }
  }
  walk(null, '', 0);
  return result;
}
function visibleTree(id: string): TreeItem[] {
  const items = tree(id);
  const q = query.value.trim().toLocaleLowerCase();
  if (q) {
    const matches = items.filter(item => item.row.name.toLocaleLowerCase().includes(q) ||
      (item.row.kind !== 'folder' && item.row.resource_name.toLocaleLowerCase().includes(q)));
    const included = new Set(matches.map(item => item.row.id));
    for (const match of matches) {
      let parent = match.row.parent_id;
      while (parent) { included.add(parent); parent = items.find(item => item.row.id === parent)?.row.parent_id ?? null; }
    }
    return items.filter(item => included.has(item.row.id));
  }
  return items.filter(item => {
    let parent = item.row.parent_id;
    while (parent) {
      if (!expandedFolders.value.includes(parent)) return false;
      parent = items.find(candidate => candidate.row.id === parent)?.row.parent_id ?? null;
    }
    return true;
  });
}
function projectVisible(row: RecordInfo) {
  const q = query.value.trim().toLocaleLowerCase();
  return !q || row.name.toLocaleLowerCase().includes(q) || visibleTree(row.id).length > 0;
}
watch([query, projectRows], ([value, rows]) => {
  if (value.trim()) for (const row of rows) if (!projectData.value[row.id]) void loadProject(row.id).catch(cause => { error.value = cause; });
});
function select(id: string, nodeId: string | null = null) { selected.value = { projectId: id, nodeId }; menu.value = ''; }
let clickTimer: ReturnType<typeof setTimeout> | undefined;
watch(menu, value => { if (!value) hidePointMenu(); });
watch(pointOpen, value => { if (!value) menu.value = ''; });
const stopLibraryChanges = subscribeLibraryChanges(() => {
  refreshChoices();
  for (const id of Object.keys(projectData.value)) void loadProject(id).catch(cause => { error.value = cause; });
});
onUnmounted(() => {
  stopLibraryChanges(); clearTimeout(clickTimer); clearTimeout(expandTimer);
  for (const controller of projectLoads.values()) controller.abort();
  projectLoads.clear();
});
function clickRow(id: string, row?: Node) {
  clearTimeout(clickTimer);
  clickTimer = setTimeout(() => {
    select(id, row?.id ?? null);
    if (!row) void toggleProject(id);
    else if (row.kind === 'folder') toggleFolder(row.id);
    else if (isCollection(row)) toggleCollection(row.id);
  }, 220);
}
function doubleClickProject(row: RecordInfo) { clearTimeout(clickTimer); renameProject(row); }
function doubleClickNode(id: string, row: Node) { clearTimeout(clickTimer); renameNode(id, row); }
function isCollection(row?: Node): row is Node & { resource_id: string } {
  return row?.kind === 'subframe_collection';
}
function toggleCollection(id: string) {
  if (expandedCollections.value.has(id)) expandedCollections.value.delete(id);
  else expandedCollections.value.add(id);
}
function rowExpanded(row: Node) {
  if (isCollection(row)) return expandedCollections.value.has(row.id);
  if (row.kind === 'folder') return expandedFolders.value.includes(row.id) || !!query.value.trim();
}
async function toggleProject(id: string) {
  if (expandedProjects.value.includes(id)) { expandedProjects.value = expandedProjects.value.filter(value => value !== id); return; }
  await run(async () => { if (await loadProject(id)) expandedProjects.value = [...expandedProjects.value, id]; });
}
function toggleFolder(id: string) { expandedFolders.value = expandedFolders.value.includes(id) ? expandedFolders.value.filter(value => value !== id) : [...expandedFolders.value, id]; }
async function startEdit(value: NonNullable<typeof edit.value>, initial = '') {
  clearTimeout(clickTimer);
  mode.value = ''; menu.value = ''; message.value = ''; editError.value = undefined; editName.value = initial; edit.value = value;
  await nextTick();
  const input = root.value?.querySelector<HTMLInputElement>('.ap-project-inline input, .ap-project-inline-form input');
  input?.focus(); input?.select();
}
async function newItem() {
  if (busy.value) return;
  query.value = '';
  const selection = selected.value;
  if (!selection) { await startEdit({ type: 'create-project' }); return; }
  const id = selection.projectId;
  if (!projectData.value[id]) {
    try { if (!await loadProject(id)) return; } catch (cause) { error.value = cause; return; }
  }
  if (selected.value !== selection) return;
  if (!expandedProjects.value.includes(id)) expandedProjects.value.push(id);
  const parent = destination.value;
  if (parent && !expandedFolders.value.includes(parent)) expandedFolders.value.push(parent);
  await startEdit({ type: 'create-folder', projectId: id, parentId: parent });
}
function renameProject(row: RecordInfo) { select(row.id); void startEdit({ type: 'rename-project', projectId: row.id }, row.name); }
function renameNode(project: string, row: Node) { select(project, row.id); void startEdit({ type: 'rename-node', projectId: project, nodeId: row.id }, row.name); }
function cancelEdit() { if (!busy.value) { edit.value = null; editError.value = undefined; } }
function blurEdit() {
  void saveInline();
}
function guardComposition(event: KeyboardEvent) { if (event.isComposing || event.keyCode === 229) event.preventDefault(); }
function nameKey(value: string) { return value.trim().normalize('NFC').toLocaleLowerCase(); }
function nameError(value: string, editing: NonNullable<typeof edit.value>) {
  if (!value) return '';
  if ([...value].length > 120 || value === '.' || value === '..' || /[/\\]/.test(value) || [...value].some(char => char.charCodeAt(0) < 32)) return t('assetLibrary.projectUi.invalidName');
  const key = nameKey(value);
  if (editing.type === 'create-project' || editing.type === 'rename-project') {
    return projectRows.value.some(row => row.id !== editing.projectId && nameKey(row.name) === key) ? t('assetLibrary.projectUi.nameConflict') : '';
  }
  const rows = projectData.value[editing.projectId || '']?.items || [];
  const parent = editing.type === 'rename-node' ? rows.find(row => row.id === editing.nodeId)?.parent_id : editing.parentId;
  return rows.some(row => row.id !== editing.nodeId && row.parent_id === (parent ?? null) && nameKey(row.name) === key) ? t('assetLibrary.projectUi.nameConflict') : '';
}
async function saveInline() {
  const editing = edit.value;
  const value = editName.value.trim();
  if (!editing || busy.value) return;
  if (!value) { cancelEdit(); return; }
  const previous = editing.type === 'rename-project' ? (projectData.value[editing.projectId || '']?.project || projectRows.value.find(row => row.id === editing.projectId))?.name
    : editing.type === 'rename-node' ? projectData.value[editing.projectId || '']?.items.find(row => row.id === editing.nodeId)?.name : undefined;
  if (previous === value) { cancelEdit(); return; }
  const validation = nameError(value, editing);
  if (validation) { edit.value = null; message.value = validation; return; }
  busy.value = true; editError.value = undefined;
  try {
    if (editing.type === 'create-project') {
      const created = await requestJson(base + '/projects', 'POST', { name: value }) as RecordInfo;
      refreshProjects(); selected.value = { projectId: created.id, nodeId: null };
    } else if (editing.projectId) {
      const id = editing.projectId;
      if (editing.type === 'create-folder') {
        const parent = tree(id).find(item => item.row.id === editing.parentId);
        const result = await requestJson(endpoint(id) + '/folders', 'POST', { paths: [(parent?.path || '') + '/' + value] }) as { items: Node[] };
        if (!result.items.length) throw new ApiError('REVISION_CONFLICT');
      } else if (editing.type === 'rename-project') {
        const row = projectData.value[id]?.project || projectRows.value.find(item => item.id === id);
        if (!row) throw new Error('Project unavailable');
        await requestJson(endpoint(id), 'PATCH', { name: value, revision: row.revision });
        refreshProjects();
      } else {
        const row = projectData.value[id]?.items.find(item => item.id === editing.nodeId);
        if (!row) throw new Error('Node unavailable');
        await requestJson(endpoint(id) + '/nodes/' + encodeURIComponent(row.id), 'PATCH', { name: value, revision: row.revision });
      }
      edit.value = null;
      await loadProject(id);
    }
    edit.value = null;
  } catch (cause) {
    if (!edit.value) {
      error.value = cause;
    } else if (cause instanceof ApiError && (cause.code === 'INVALID_REQUEST' || (cause.code === 'REVISION_CONFLICT' && (cause.details?.name || cause.details?.path || cause.details?.existing_path)))) {
      edit.value = null;
      message.value = t(cause.code === 'INVALID_REQUEST' ? 'assetLibrary.projectUi.invalidName' : 'assetLibrary.projectUi.nameConflict');
    } else if (cause instanceof ApiError && cause.code === 'REVISION_CONFLICT') {
      editError.value = cause;
      message.value = t('assetLibrary.projectChangedRetry');
      if (editing.projectId) await loadProject(editing.projectId).catch(refreshError => { error.value = refreshError; });
    } else {
      editError.value = cause;
      await nextTick(); root.value?.querySelector<HTMLInputElement>('.ap-project-inline input, .ap-project-inline-form input')?.focus();
    }
  }
  finally { busy.value = false; }
}
async function openAssets() {
  const selection = selected.value;
  if (!selection) return;
  try { if (!await loadProject(selection.projectId)) return; } catch (cause) { error.value = cause; return; }
  if (selected.value !== selection) return;
  const id = selection.projectId;
  const parent = destination.value;
  const parentPath = parent ? tree(id).find(item => item.row.id === parent)?.path : '/';
  if (!parentPath) { error.value = new ApiError('REVISION_CONFLICT'); return; }
  pickerTarget.value = { projectId: id, projectName: projectData.value[id].project.name, parentId: parent,
    parentPath };
  mode.value = 'assets'; edit.value = null; checked.value = []; pickerText.value = ''; pickerQuery.value = ''; pickerFilters.value = {}; menu.value = '';
}
function addAssets() { void run(async () => {
  const target = pickerTarget.value;
  if (!target || !checked.value.length || checked.value.length > 100) return;
  const id = target.projectId;
  const parent = target.parentId;
  const assets = checked.value.map(key => {
    const item = pickerRows.value.find(row => row.id === key);
    if (!item) throw new ApiError('REVISION_CONFLICT');
    return { kind: item.asset_type === 'master_frame' ? 'image_result' : item.asset_type, resource_id: item.id };
  });
  await requestJson(endpoint(id) + '/references', 'POST', { parent_path: target.parentPath, assets });
  checked.value = [];
  mode.value = '';
  if (!await loadProject(id)) return;
  if (!expandedProjects.value.includes(id)) expandedProjects.value.push(id);
  if (parent && !expandedFolders.value.includes(parent)) expandedFolders.value.push(parent);
}); }
async function openProjectEdit(row: RecordInfo) {
  const selection = selected.value;
  try { if (!await loadProject(row.id)) return; } catch (cause) { error.value = cause; return; }
  if (selected.value !== selection) return;
  select(row.id); name.value = row.name; notes.value = row.notes || ''; mode.value = 'project'; menu.value = '';
}
function saveProject() { void run(async () => {
  const row = current.value?.project;
  if (!row) return;
  await requestJson(endpoint(projectId.value), 'PATCH', { name: name.value, notes: notes.value || null, revision: row.revision });
  mode.value = ''; refreshProjects(); await loadProject(projectId.value);
}); }
function openMove(project: string, row: Node) { select(project, row.id); target.value = row; moveParent.value = row.parent_id || ''; mode.value = 'move'; menu.value = ''; }
function validMoveTarget(item: TreeItem) {
  if (item.row.kind !== 'folder' || !target.value) return false;
  let id: string | null = item.row.id;
  const rows = projectData.value[projectId.value]?.items || [];
  while (id) {
    if (id === target.value.id) return false;
    id = rows.find(row => row.id === id)?.parent_id ?? null;
  }
  return true;
}
function saveMove() { void run(async () => {
  if (!target.value) return;
  await requestJson(endpoint(projectId.value) + '/nodes/' + target.value.id, 'PATCH', { parent_id: moveParent.value || null, revision: target.value.revision });
  mode.value = ''; await loadProject(projectId.value);
}); }
function remove(id: string, row?: Node, _path?: string) { void run(async () => {
  await requestJson(row ? endpoint(id) + '/nodes/' + row.id : endpoint(id), 'DELETE', {});
  menu.value = ''; mode.value = ''; selected.value = null;
  if (row) await loadProject(id); else {
    projectLoads.get(id)?.abort();
    projectLoads.delete(id);
    delete projectData.value[id];
    refreshProjects();
  }
}); }
function openDetail(row: Node) { detail.value = row; menu.value = ''; }
function canDrop(project: string, parentId: string | null) {
  const drag = dragging.value;
  if (!drag || drag.projectId !== project) return false;
  const rows = projectData.value[project]?.items || [];
  const source = rows.find(row => row.id === drag.nodeId);
  if (!source || source.parent_id === parentId) return false;
  let current = parentId;
  while (current) {
    if (current === source.id) return false;
    const parent = rows.find(row => row.id === current);
    if (!parent || parent.kind !== 'folder') return false;
    current = parent.parent_id;
  }
  return true;
}
function startDrag(event: DragEvent, project: string, row: Node) {
  if (busy.value || edit.value) { event.preventDefault(); return; }
  dragging.value = { projectId: project, nodeId: row.id };
  if (event.dataTransfer) {
    if (row.kind !== 'folder') emit('sourceDrag', event, row.resource_id, row.kind === 'subframe_collection');
    event.dataTransfer.effectAllowed = 'copyMove';
    event.dataTransfer.setData('text/plain', row.name);
  }
}
function endDrag() { clearTimeout(expandTimer); dragging.value = null; dropTarget.value = null; emit('sourceDragEnd'); }
function dragOver(event: DragEvent, project: string, parent: string | null) {
  if (!canDrop(project, parent)) return;
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
  const key = project + ':' + (parent || 'root');
  if (dropTarget.value !== key) {
    clearTimeout(expandTimer); dropTarget.value = key;
    if (parent && !expandedFolders.value.includes(parent)) expandTimer = setTimeout(() => expandedFolders.value.push(parent), 700);
  }
}
function dragLeave(event: DragEvent) {
  if (event.currentTarget instanceof Element && event.relatedTarget instanceof globalThis.Node && event.currentTarget.contains(event.relatedTarget)) return;
  clearTimeout(expandTimer); dropTarget.value = null;
}
function drop(event: DragEvent, project: string, parent: string | null) {
  if (!canDrop(project, parent) || !dragging.value) { endDrag(); return; }
  event.preventDefault();
  const row = projectData.value[project]?.items.find(item => item.id === dragging.value?.nodeId);
  endDrag();
  if (!row) return;
  void run(async () => {
    await requestJson(endpoint(project) + '/nodes/' + row.id, 'PATCH', { parent_id: parent, revision: row.revision });
    if (!await loadProject(project)) return;
    select(project, row.id);
    if (!expandedProjects.value.includes(project)) expandedProjects.value.push(project);
    if (parent && !expandedFolders.value.includes(parent)) expandedFolders.value.push(parent);
  });
}
function showMenu(event: MouseEvent | KeyboardEvent, project: string, row?: Node) {
  clearTimeout(clickTimer);
  select(project, row?.id ?? null); menu.value = row?.id || project;
  if (event instanceof MouseEvent) showPointMenu(event);
  else {
    const rect = (event.target as HTMLElement).getBoundingClientRect();
    showPointMenu(new MouseEvent('contextmenu', { clientX: rect.left, clientY: rect.bottom }));
  }
}
function contextMenu(event: MouseEvent, project: string, row?: Node) {
  event.preventDefault(); event.stopPropagation(); clearTimeout(clickTimer); showMenu(event, project, row);
}
function showBackgroundMenu(x: number, y: number) {
  if (busy.value || edit.value || mode.value || detail.value) return;
  clearTimeout(clickTimer);
  selected.value = null;
  menu.value = 'background';
  showPointMenu(new MouseEvent('contextmenu', { clientX: x, clientY: y }));
}
function backgroundContextMenu(event: MouseEvent) {
  if (!(event.target instanceof Element) || event.target.closest('li, button, input, select, textarea, .ap-project-picker, .ap-project-editor')) return;
  event.preventDefault();
  showBackgroundMenu(event.clientX, event.clientY);
}
async function focusRow(project: string, nodeId: string | null) {
  select(project, nodeId);
  await nextTick();
  const buttons = root.value?.querySelectorAll<HTMLButtonElement>('[data-project-row]');
  for (const button of buttons || []) {
    if (button.dataset.projectRow === project && (button.dataset.nodeRow || null) === nodeId) { button.focus(); break; }
  }
}
function closePicker() {
  mode.value = '';
  if (selected.value) void focusRow(selected.value.projectId, selected.value.nodeId);
  else void nextTick(() => root.value?.focus());
}
function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape' && menu.value) { menu.value = ''; if (selected.value) void focusRow(selected.value.projectId, selected.value.nodeId); else root.value?.focus(); event.preventDefault(); return; }
  if (event.target === root.value && (event.key === 'ContextMenu' || (event.key === 'F10' && event.shiftKey))) {
    const rect = root.value?.getBoundingClientRect();
    if (rect) showBackgroundMenu(rect.left + 8, rect.top + 40);
    event.preventDefault(); return;
  }
  if (!(event.target instanceof HTMLElement)) return;
  const branch = event.target.closest<HTMLElement>('[data-project-frames]');
  if (branch && event.key === 'ArrowLeft') {
    branch.previousElementSibling?.querySelector<HTMLButtonElement>('[data-node-row]')?.focus();
    event.preventDefault();
    return;
  }
  if (!selected.value || edit.value || mode.value || !event.target.matches('[data-project-row]')) return;
  const project = projectRows.value.find(row => row.id === selected.value?.projectId);
  if (event.key === 'F2') {
    if (selectedNode.value) renameNode(selected.value.projectId, selectedNode.value);
    else if (project) renameProject(project);
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    const buttons = Array.from(root.value?.querySelectorAll<HTMLButtonElement>('[data-project-row]') || []);
    const index = buttons.indexOf(event.target as HTMLButtonElement);
    const next = buttons[index + (event.key === 'ArrowDown' ? 1 : -1)];
    if (next) void focusRow(next.dataset.projectRow!, next.dataset.nodeRow || null);
  } else if (event.key === 'ArrowRight') {
    if (isCollection(selectedNode.value)) {
      if (!expandedCollections.value.has(selectedNode.value.id)) toggleCollection(selectedNode.value.id);
      else {
        const childBranch = event.target.closest('li')?.nextElementSibling;
        if (childBranch?.matches('[data-project-frames]')) childBranch.querySelector<HTMLButtonElement>('button')?.focus();
      }
    } else if (!selectedNode.value && !expandedProjects.value.includes(projectId.value)) void toggleProject(projectId.value);
    else if (selectedNode.value?.kind === 'folder' && !expandedFolders.value.includes(selectedNode.value.id)) toggleFolder(selectedNode.value.id);
    else {
      const child = visibleTree(projectId.value).find(item => item.row.parent_id === (selectedNode.value?.id ?? null));
      if (child && (!selectedNode.value || selectedNode.value.kind === 'folder')) void focusRow(projectId.value, child.row.id);
    }
  } else if (event.key === 'ArrowLeft') {
    if (!selectedNode.value && expandedProjects.value.includes(projectId.value)) void toggleProject(projectId.value);
    else if (selectedNode.value?.kind === 'folder' && expandedFolders.value.includes(selectedNode.value.id)) toggleFolder(selectedNode.value.id);
    else if (isCollection(selectedNode.value) && expandedCollections.value.has(selectedNode.value.id)) toggleCollection(selectedNode.value.id);
    else if (selectedNode.value) void focusRow(projectId.value, selectedNode.value.parent_id);
  } else if (event.key === 'ContextMenu' || (event.key === 'F10' && event.shiftKey)) {
    showMenu(event, selected.value.projectId, selectedNode.value);
  } else if (event.key === 'Escape') { selected.value = null; menu.value = ''; }
  else return;
  event.preventDefault();
}
const pointItems = computed<MenuItem[]>(() => {
  if (menu.value === 'background') return [{ label: t('assetLibrary.projectUi.new'), command: () => { menu.value = ''; void newItem(); } }];
  const selection = selected.value;
  if (!selection) return [];
  const project = projectRows.value.find(row => row.id === selection.projectId);
  const row = selectedNode.value;
  if (!project) return [];
  const items: MenuItem[] = [
    { label: t('assetLibrary.newFolder'), command: () => { menu.value = ''; void newItem(); } },
    { label: t('assetLibrary.addExistingAssets'), command: () => { menu.value = ''; void openAssets(); } },
  ];
  if (row && row.kind !== 'folder') items.push({ label: t(isCollection(row) ? 'assetLibrary.projectGroupDetails' : 'assetLibrary.projectUi.details'), command: () => openDetail(row) });
  items.push({ label: t('assetLibrary.projectUi.rename'), command: () => row ? renameNode(project.id, row) : renameProject(project) });
  if (row) items.push({ label: t('assetLibrary.projectUi.moveTo'), command: () => openMove(project.id, row) });
  else items.push({ label: t('assetLibrary.editProject'), command: () => { void openProjectEdit(project); } });
  items.push({ label: t(row ? 'assetLibrary.remove' : 'assetLibrary.deleteCatalogProject'), command: () => remove(project.id, row), variant: 'destructive' });
  return items;
});
function dismissPointMenu() {
  hidePointMenu(); menu.value = '';
  if (selected.value) void focusRow(selected.value.projectId, selected.value.nodeId);
  else void nextTick(() => root.value?.focus());
}
</script>

<template>
  <section ref="root" class="ap-projects" tabindex="0" :aria-label="t('assetLibrary.projects')" @keydown="onKey" @contextmenu="backgroundContextMenu" @click.self="selected = null">
    <template v-if="detail">
      <div class="ap-detail-heading"><BackButton @back="detail = undefined" /><h2>{{ t('assetLibrary.projects') }}</h2></div>
      <CatalogDetails v-if="detail.kind === 'subframe_collection'" :group-id="detail.resource_id" @changed="projectId && loadProject(projectId)" @removed="detail = undefined; projectId && loadProject(projectId); if ($event) emit('notice', t('assetLibrary.deletionCleanupPending'))" @source="emit('source', { collectionId: detail!.resource_id! })" />
      <CatalogDetails v-else :asset="detailAsset" @changed="projectId && loadProject(projectId)" @removed="detail = undefined; projectId && loadProject(projectId); if ($event) emit('notice', t('assetLibrary.deletionCleanupPending'))" @source="addDetailSource" />
      <LibraryError v-if="error" :error="error" :notify="false" />
    </template>
    <template v-else>
      <div class="ap-project-toolbar">
        <SearchInput v-model="query" class="ap-native-search ap-project-tree-search"
          :accessible-label="t('assetLibrary.projectUi.searchTree')" :clear-label="t('browse.clear')"
          :placeholder="t('assetLibrary.projectUi.searchTree')" />
      </div>
      <Menu v-bind="menuProps" class="ap-project-context-menu" :items="pointItems" @escape-key-down.prevent="dismissPointMenu" @close-auto-focus.prevent>
        <template #trigger><span aria-hidden="true" style="display:none" /></template>
      </Menu>
      <form v-if="mode === 'project' || mode === 'move'" class="ap-project-editor" @submit.prevent="mode === 'project' ? saveProject() : saveMove()">
        <template v-if="mode === 'project'"><label>{{ t('assetLibrary.fields.name') }}<Input v-model="name" class="ap-native-input" maxlength="120" required /></label><label>{{ t('assetLibrary.fields.notes') }}<Input v-model="notes" class="ap-native-input" maxlength="4000" /></label></template>
        <label v-else for="ap-project-move-target">{{ t('assetLibrary.projectUi.moveTo') }}<ComfySingleSelect id="ap-project-move-target" :label="t('assetLibrary.projectUi.moveTo')" :value="moveParent" :options="[{ value: '', label: '/' }, ...tree(projectId).filter(validMoveTarget).map(item => ({ value: item.row.id, label: item.path }))]" @change="moveParent = $event" /></label>
        <div class="ap-project-actions"><Button type="button" class="ap-native-button" variant="textonly" size="md" @click="mode = ''">{{ t('storage.cancel') }}</Button><Button type="submit" class="ap-native-button" variant="primary" size="md" :disabled="busy || (mode === 'move' && moveParent === (target?.parent_id || ''))">{{ t('assetLibrary.save') }}</Button></div>
      </form>
      <div v-if="mode === 'assets'" class="ap-project-picker">
        <div class="ap-project-picker-head"><strong>{{ t('assetLibrary.addExistingAssets') }}</strong><Button type="button" class="ap-native-button" variant="muted-textonly" size="icon" icon="icon-[lucide--x]" :aria-label="t('storage.cancel')" @click="closePicker" /></div>
        <p v-if="pickerTarget" class="ap-project-picker-target">{{ t('assetLibrary.projectPickerDestination') }}: {{ pickerTarget.projectName }}{{ pickerTarget.parentPath === '/' ? ' /' : pickerTarget.parentPath.replaceAll('/', ' / ') }}</p>
        <div class="ap-assets-search-row ap-project-picker-search">
          <SearchField :label="t('assetLibrary.searchAssets')" :clear-label="t('browse.clear')" :value="pickerText" @value-change="pickerText = $event" @search="pickerQuery = $event" />
          <AssetFilterPopover :filters="pickerFilters" :groups="pickerGroups" :pending="choices.state === 'loading'" :error="choices.state === 'error' ? choices.error : undefined" @open="value => { if (value && choices.state === 'error') refreshChoices(); }" @change="changePickerFilter" @clear="pickerFilters = {}" />
        </div>
        <LibraryError v-if="choices.state === 'error'" :error="choices.error" :retry="refreshChoices" />
        <p v-if="choices.state === 'loading'" role="status">{{ t('states.loading') }}</p>
        <p v-else-if="choices.state === 'ready' && !pickerResults.length" class="ap-project-empty">{{ t('assetLibrary.noMatches') }}</p>
        <div class="ap-project-choices"><label v-for="row in pickerResults" :key="row.id" :title="row.name"><Checkbox class="ap-native-button" :model-value="checked.includes(row.id)" :disabled="alreadyAdded.has(row.id) || (checked.length >= 100 && !checked.includes(row.id))" @update:model-value="setPickerChecked(row.id, $event)" /><span>{{ row.name }}</span><small>{{ t('assetLibrary.importTypes.' + row.asset_type) }}</small><small v-if="alreadyAdded.has(row.id)">{{ t('assetLibrary.projectUi.added') }}</small></label></div>
        <p v-if="checked.length >= 100" class="ap-project-picker-target">{{ t('assetLibrary.projectPickerLimit') }}</p>
        <div class="ap-project-actions"><Button type="button" class="ap-native-button" variant="textonly" size="md" @click="closePicker">{{ t('storage.cancel') }}</Button><Button type="button" class="ap-native-button" variant="primary" size="md" :disabled="busy || choices.state !== 'ready' || !checked.length" @click="addAssets">{{ t('assetLibrary.projectUi.addSelected', { count: checked.length }) }}</Button></div>
      </div>
      <LibraryError v-if="projects.state === 'error'" :error="projects.error" :retry="refreshProjects" />
      <LibraryError v-if="error" :error="error" :notify="false" />
      <p v-if="message" class="ap-project-message" role="status">{{ message }}</p>
      <p v-if="projects.state === 'ready' && !projectRows.length && !edit" class="ap-project-empty">{{ t('assetLibrary.projectEmptyContext') }}</p>
      <p v-else-if="query.trim() && projectRows.length && !projectRows.some(projectVisible)" class="ap-project-empty">{{ t('assetLibrary.projectUi.noResults') }}</p>
      <ul class="ap-project-tree" @click.self="selected = null">
        <li v-if="edit?.type === 'create-project'" class="ap-project-inline"><form @submit.prevent="saveInline"><Input v-model="editName" class="ap-native-input h-8 px-2 py-1 text-xs" maxlength="120" :aria-label="t('assetLibrary.fields.name')" @blur="blurEdit" @contextmenu.stop @keydown.enter="guardComposition" @keydown.esc.prevent="cancelEdit" /></form></li>
        <template v-for="project in projectRows.filter(projectVisible)" :key="project.id">
          <li :class="{ selected: selected?.projectId === project.id && !selected.nodeId, 'drop-target': dropTarget === project.id + ':root' }" @contextmenu="contextMenu($event, project.id)" @dragover="dragOver($event, project.id, null)" @dragleave="dragLeave" @drop="drop($event, project.id, null)">
            <form v-if="edit?.type === 'rename-project' && edit.projectId === project.id" class="ap-project-inline-form" @submit.prevent="saveInline"><Input v-model="editName" class="ap-native-input h-8 px-2 py-1 text-xs" maxlength="120" :aria-label="t('assetLibrary.fields.name')" @blur="blurEdit" @contextmenu.stop @keydown.enter="guardComposition" @keydown.esc.prevent="cancelEdit" /></form>
            <button v-else type="button" class="ap-project-row-name" :data-project-row="project.id" :title="project.name" :aria-expanded="expandedProjects.includes(project.id) || !!query.trim()" @focus="select(project.id)" @click="clickRow(project.id)" @dblclick="doubleClickProject(project)">{{ project.name }}</button>
          </li>
          <template v-if="expandedProjects.includes(project.id) || query.trim()">
            <li v-if="edit?.type === 'create-folder' && edit.projectId === project.id && !edit.parentId" class="ap-project-inline" :style="{ paddingInlineStart: '14px' }"><form @submit.prevent="saveInline"><Input v-model="editName" class="ap-native-input h-8 px-2 py-1 text-xs" maxlength="120" :aria-label="t('assetLibrary.folderName')" @blur="blurEdit" @contextmenu.stop @keydown.enter="guardComposition" @keydown.esc.prevent="cancelEdit" /></form></li>
            <template v-for="item in visibleTree(project.id)" :key="item.row.id">
              <li :class="{ selected: selected?.projectId === project.id && selected.nodeId === item.row.id, 'drop-target': dropTarget === project.id + ':' + item.row.id }" :style="{ paddingInlineStart: Math.min(item.depth + 1, 7) * 14 + 'px' }" :draggable="!edit && !busy" @contextmenu="contextMenu($event, project.id, item.row)" @dragstart="startDrag($event, project.id, item.row)" @dragend="endDrag" @dragover="item.row.kind === 'folder' && dragOver($event, project.id, item.row.id)" @dragleave="dragLeave" @drop="item.row.kind === 'folder' && drop($event, project.id, item.row.id)">
                <form v-if="edit?.type === 'rename-node' && edit.nodeId === item.row.id" class="ap-project-inline-form" @submit.prevent="saveInline"><Input v-model="editName" class="ap-native-input h-8 px-2 py-1 text-xs" maxlength="120" :aria-label="t('assetLibrary.fields.name')" @blur="blurEdit" @contextmenu.stop @keydown.enter="guardComposition" @keydown.esc.prevent="cancelEdit" /></form>
                <button v-else type="button" class="ap-project-row-name" :class="{ 'ap-project-collection': isCollection(item.row) }" :data-project-row="project.id" :data-node-row="item.row.id" :title="item.path" :aria-expanded="rowExpanded(item.row)" @focus="select(project.id, item.row.id)" @click="clickRow(project.id, item.row)" @dblclick="doubleClickNode(project.id, item.row)">
                  <DisclosureChevron v-if="isCollection(item.row)" /><span>{{ item.row.name }}</span>
                </button>
                <span v-if="item.row.kind !== 'folder'" class="ap-project-kind">{{ t('assetLibrary.importTypes.' + item.row.asset_type) }}<template v-if="isCollection(item.row) && frameCounts[item.row.id] !== undefined"> · {{ t('assetLibrary.frameCount', { count: frameCounts[item.row.id] }) }}</template></span>
              </li>
              <li v-if="isCollection(item.row) && expandedCollections.has(item.row.id) && edit?.nodeId !== item.row.id"
                  class="ap-project-branch" data-project-frames :style="{ paddingInlineStart: Math.min(item.depth + 2, 8) * 14 + 'px' }">
                <ProjectSubframes :collection-id="item.row.resource_id" @count="frameCounts[item.row.id] = $event" />
              </li>
              <li v-if="edit?.type === 'create-folder' && edit.projectId === project.id && edit.parentId === item.row.id" class="ap-project-inline" :style="{ paddingInlineStart: Math.min(item.depth + 2, 7) * 14 + 'px' }"><form @submit.prevent="saveInline"><Input v-model="editName" class="ap-native-input h-8 px-2 py-1 text-xs" maxlength="120" :aria-label="t('assetLibrary.folderName')" @blur="blurEdit" @contextmenu.stop @keydown.enter="guardComposition" @keydown.esc.prevent="cancelEdit" /></form></li>
            </template>
          </template>
        </template>
      </ul>
      <LibraryError v-if="editError" :error="editError" :retry="saveInline" @mousedown.prevent />
    </template>
  </section>
</template>

<style scoped>
.ap-projects { min-width:0; min-height:100%; font-size:13px; }
.ap-project-toolbar,.ap-project-actions,.ap-project-picker-head { display:flex; align-items:center; gap:6px; }
.ap-project-toolbar { flex-wrap:wrap; }
.ap-project-toolbar :deep(.ap-project-tree-search) { flex:1 1 100%; min-width:0; width:100%; }
.ap-projects input:not([type=checkbox], .ap-native-input),.ap-projects select { box-sizing:border-box; height:30px; padding:3px 8px; font-size:13px; border:1px solid var(--border); border-radius:6px; background:var(--secondary); color:var(--foreground); }
.ap-projects button:not(.ap-native-button) { font-size:13px; cursor:pointer; }
.ap-project-tree li:hover { background:var(--accent); }
.ap-project-tree { list-style:none; margin:6px 0 0; padding:0; }
.ap-project-tree li { box-sizing:border-box; display:flex; align-items:center; min-width:0; min-height:28px; }
.ap-project-tree li.selected { background:var(--accent); border-radius:4px; }
.ap-project-tree li.drop-target { outline:1px solid var(--primary, #1689dc); outline-offset:-1px; border-radius:4px; }
.ap-project-row-name { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; text-align:left; border:0; background:transparent; color:inherit; padding:5px 2px; }
.ap-project-collection { display:flex; align-items:center; gap:3px; }
.ap-project-collection span { min-width:0; overflow:hidden; text-overflow:ellipsis; }
.ap-project-collection :deep(.ap-tree-chevron) { flex:none; width:12px; height:12px; }
.ap-project-collection[aria-expanded="false"] :deep(.ap-tree-chevron) { transform:rotate(-90deg); }
.ap-project-tree > .ap-project-branch:hover { background:transparent; }
.ap-project-kind { color:var(--muted-foreground); font-size:11px; white-space:nowrap; margin-left:5px; }
.ap-project-inline form,.ap-project-inline-form { flex:1; min-width:0; }
.ap-project-editor,.ap-project-picker { display:grid; gap:7px; max-width:310px; margin-top:8px; padding:8px; border:1px solid var(--border); border-radius:6px; }
.ap-project-editor label { display:grid; grid-template-columns:70px minmax(0,1fr); align-items:center; gap:6px; }
.ap-project-editor input,.ap-project-editor select,.ap-project-editor :deep(.ap-comfy-select) { width:100%; }
.ap-project-actions { justify-content:flex-end; margin-top:4px; }
.ap-project-picker-head { justify-content:space-between; }
.ap-project-picker-target { margin:0; color:var(--muted-foreground); font-size:12px; overflow-wrap:anywhere; }
.ap-project-picker-search { position:static; padding:0; margin:0; }
.ap-project-picker-search .ap-search-field { flex:1; min-width:0; }
.ap-project-picker > input,.ap-project-picker > select { width:100%; }
.ap-project-choices { max-height:180px; overflow:auto; }
.ap-project-choices label { display:flex; align-items:center; gap:6px; min-height:28px; }
.ap-project-choices label > span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; flex:1; }
.ap-project-choices small,.ap-project-empty { color:var(--muted-foreground); }
.ap-project-empty { margin:12px 4px; }
.ap-project-message { margin:6px 4px; color:var(--muted-foreground); }
</style>
