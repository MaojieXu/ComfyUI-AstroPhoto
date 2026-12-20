import { bindTaskTracking } from '../../src/features/tasks/taskState';
import { effectScope as pageScope, ref as pageRef } from 'vue';
import { mount } from '@vue/test-utils';
import { reactive } from 'vue';
import { afterEach, expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import AssetEditor from '../../src/features/assets/AssetEditor.vue';
import AssetAttributes from '../../src/features/assets/AssetAttributes.vue';
import CatalogDetails from '../../src/features/assets/CatalogDetails.vue';
import CatalogCalibration from '../../src/features/assets/CatalogCalibration.vue';
import CatalogEditor from '../../src/features/assets/CatalogEditor.vue';
import CaptureFields from '../../src/features/assets/CaptureFields.vue';
import CatalogOpticalBinding from '../../src/features/assets/CatalogOpticalBinding.vue';
import CatalogProjects from '../../src/features/assets/CatalogProjects.vue';
import { Sidebar } from '../../src/features/sidebar/Sidebar';
import { createFrontendI18n } from '../../src/i18n';
import type { Storage } from '../../src/api/storage';
import type { Asset } from '../../src/features/assets/api';
import type { Project } from '../../src/features/assets/projects/api';
import '../../src/styles/theme.css';
import { app } from '../host';
import { startWorkflowCache, workflowCache } from '../../src/host/workflowCache';
import { status } from '../host/fixtures';

const prefix = '/astrophoto/v1';
const captureCamera = { id: '77777777-7777-4777-8777-777777777777', equipment_type: 'camera',
  name: 'Import test camera', product_name: 'Fixture', row_version: 1, notes: null };
const captureTrain = { id: '88888888-8888-4888-8888-888888888888', name: 'Import test group',
  notes: null, row_version: 1, camera_id: captureCamera.id, primary_optics_id: null,
  accessory_id: null, filter_ids: [], other_ids: [], components: [captureCamera],
  summary: { camera: captureCamera.name, primary_optics: null, accessories: [], filters: [], others: [] } };
const asset: Asset = {
  id: '11111111-1111-4111-8111-111111111111', revision: 1, name: 'Andromeda.fit', size_bytes: 55,
  workspace_id: '33333333-3333-4333-8333-333333333333', available: true,
  attributes: { target: 'M31', usage: 'light', calibration_state: 'uncalibrated', role: 'master_frame' },
};
const project: Project = { id: '22222222-2222-4222-8222-222222222222', revision: 1, name: 'Andromeda project' };
const workspace = {
  id: '33333333-3333-4333-8333-333333333333', revision: 1, is_default: true, enabled: true,
  name: 'Default', root_path: 'C:/test/workspace', status: 'online', free_bytes: 10000,
};
function storage(revision: number): Storage {
  return {
    status: 'ready', data_root: { path: 'C:/test', source: 'env' }, database: { assets: 'ready' },
    settings_revision: revision, default_workspace_id: workspace.id, workspaces: [workspace],
    cache: { path: 'C:/test/cache', status: 'online', max_size_gb: 5, used_bytes: 0 },
    capabilities: { write: true, import: true }, operations: [], pending_deletion_cleanup: 0,
  };
}
type Handler = (route: string, request: RequestInit) => Response | undefined;
const empty = () => Response.json({ items: [], next: null });
function facet(row: { id: string; name: string; asset_type: string; [key: string]: unknown }) {
  return { equipment_train_id: null, equipment_snapshot: null, filter_state: 'unknown', filter_id: null,
    filter_snapshot: null, extensions: [], workspace_ids: [workspace.id],
    ...(row.asset_type === 'subframe_collection' ? { frame_type: 'unknown', calibration_state: 'unknown' } : {}),
    ...(row.asset_type === 'master_frame' ? { master_type: 'unknown' } : {}), ...row };
}
function serve(override?: Handler) {
  startWorkflowCache(app);
  workflowCache(app)!.setStorageReady(true);
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit = {}) => {
    const response = override?.(path, request);
    if (response) return response;
    if (path === prefix + '/status') return Response.json(status);
    if (path.includes('/equipment?')) return Response.json({ items: [captureCamera], next: null });
    if (path.includes('/optical-trains?')) return Response.json({ items: [captureTrain], next: null });
    if (path === prefix + '/optical-trains/' + captureTrain.id) return Response.json(captureTrain);
    if (path.includes('/catalog/calibration-candidates?')) return empty();
    if (path === prefix + '/storage/lifecycle') return Response.json({ status: 'ready', lifecycle_status: 'ready',
      step: null, error: null, data_root: { path: 'C:/test' }, notices: [] });
    if (path === prefix + '/storage/native-picker') {
      const kind = JSON.parse(String(request.body)).kind;
      return Response.json(kind === 'files' ? { status: 'cancelled', paths: [] } : { status: 'cancelled', path: null });
    }
    if (path === prefix + '/library/assets/' + asset.id) return Response.json(asset);
    if (path.startsWith(prefix + '/library/assets?')) return Response.json({ items: [asset], next: null });
    if (path.startsWith(prefix + '/catalog/assets?')) return Response.json({ items: [facet({ id: asset.id, name: asset.name, asset_type: 'master_frame', master_type: 'unknown', extensions: ['fit'] })], next: null });
    if (path.startsWith(prefix + '/library/') || path.includes('/equipment?') || path.includes('/optical-trains?') || path.includes('/catalog/calibration_master?') || path.includes('/catalog/projects?')) return empty();
    return new Response(null, { status: 404 });
  });
}
const cleanups: (() => void)[] = [];
afterEach(() => {
  for (const cleanup of cleanups.splice(0)) cleanup();
  workflowCache(app)?.setStorageReady(false);
  sessionStorage.removeItem('astrophoto.directImport.v1');
  vi.restoreAllMocks();
  app.api.fetchApi.mockReset();
});
function openSidebar(width = 340) {
  const element = document.createElement('div');
  element.className = 'astrophoto-ui';
  Object.assign(element.style, { width: width + 'px', height: '700px' });
  document.body.append(element);
  const i18n = createFrontendI18n();
  const wrapper = mount(Sidebar, { attachTo: element, props: { equipmentSession: {}, bundles: [] },
    global: { plugins: [i18n] } });
  cleanups.push(() => { wrapper.unmount(); element.remove(); });
  return { element, i18n, wrapper };
}
const tab = (name: string) => page.getByRole('tab', { name, exact: true });
const button = (name: string | RegExp) => page.getByRole('button', { name, exact: true });
const kindButton = (name: string) => page.getByRole('button', { name: new RegExp('^' + name + '(?:\\s|$)') });
function selectImportFile(element: HTMLElement, file: File, directory = false) {
  const input = element.querySelector<HTMLInputElement>(directory ? 'input[webkitdirectory]' : 'input[type=file]:not([multiple])')!;
  const transfer = new DataTransfer();
  if (directory) Object.defineProperty(file, 'webkitRelativePath', { value: 'M31/' + file.name });
  transfer.items.add(file);
  input.files = transfer.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
}
async function projectAction(row: string, action: string) {
  await expect.element(button(row)).toBeVisible();
  const target = button(row).elements()[0];
  const rect = target.getBoundingClientRect();
  target.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: rect.left + 5, clientY: rect.bottom }));
  await page.getByRole('menuitem', { name: action, exact: true }).click();
}
async function createProjectAction() {
  const root = document.querySelector('.ap-projects');
  if (!root) throw new Error('Project panel unavailable');
  root.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 40, clientY: 80 }));
  await page.getByRole('menuitem', { name: 'Create project', exact: true }).click();
}

async function selectCaptureCamera(purpose: string) {
  await page.getByRole('combobox', { name: purpose, exact: true }).click();
  await page.getByRole('option', { name: 'Dark', exact: true }).click();
  await page.getByRole('combobox', { name: 'Camera', exact: true }).click();
  await page.getByRole('option', { name: captureCamera.name, exact: true }).click();
}

async function retryNotice() {
  app.extensionManager.toast.error.mock.calls.at(-1)![1].action.onClick();
  const [dialog] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
  const details = mount(dialog.component);
  try {
    await details.findAll('button').find(button => button.text() === 'Retry')!.trigger('click');
  } finally {
    details.unmount();
  }
}

async function allAssets() { await tab('All Assets').click(); }
async function importAssets() {
  await allAssets();
  await button('Import Assets').click();
}

test('asset attribute inputs preserve numeric and empty values', async () => {
  serve();
  const wrapper = mount(AssetAttributes, { props: { id: 'test', modelValue: {} },
    global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => wrapper.unmount());
  const input = wrapper.find('input[type="number"]');
  await input.setValue('12.5');
  expect(wrapper.emitted('update:modelValue')?.at(-1)?.[0]).toMatchObject({ exposure: 12.5 });
  await wrapper.setProps({ modelValue: { exposure: 12.5 } });
  await input.setValue('');
  expect(wrapper.emitted('update:modelValue')?.at(-1)?.[0]).toMatchObject({ exposure: null });
});

test('file-first Light import retains the original files through inline camera and group creation', async () => {
  const steps: string[] = [];
  const preview = vi.fn();
  serve((path, request) => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path.includes('/equipment?')) return Response.json({ items: steps.includes('camera') ? [captureCamera] : [], next: null });
    if (path.includes('/optical-trains?')) return Response.json({ items: steps.includes('group') ? [captureTrain] : [], next: null });
    if (path === prefix + '/equipment') {
      steps.push('camera');
      return Response.json(captureCamera, { status: 201 });
    }
    if (path === prefix + '/optical-trains') {
      expect(JSON.parse(String(request.body))).toMatchObject({ camera_id: captureCamera.id });
      steps.push('group');
      return Response.json(captureTrain, { status: 201 });
    }
    if (path.includes('/calibration-candidates')) return empty();
    if (path === prefix + '/library/direct-imports/preview') {
      preview(JSON.parse(String(request.body)));
      return Response.json({ preview_id: 'preview', file_count: 1, failed: 1, size_bytes: 8, workspaces: [] });
    }
  });
  const { element } = openSidebar(280);
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await button('Choose folder').click();
  selectImportFile(element, new File(['12345678'], 'a.fit', { lastModified: 1234 }), true);
  await page.getByRole('combobox', { name: 'Frame Type' }).click();
  await page.getByRole('option', { name: 'Light', exact: true }).click();
  await button('Create equipment group').click();
  await page.getByRole('textbox', { name: /^Name \*/, exact: false }).last().fill(captureTrain.name);
  await button('Add Camera').click();
  await page.getByRole('textbox', { name: /^Product model/ }).fill('Fixture');
  await button('Save').click();
  await expect.element(page.getByRole('combobox', { name: 'Imaging camera' })).toHaveTextContent(captureCamera.name);
  await button('Save').click();
  await expect.element(page.getByRole('combobox', { name: 'Equipment Train' })).toHaveTextContent(captureTrain.name);
  await button('Import').click();
  await vi.waitFor(() => expect(preview).toHaveBeenCalledWith(expect.objectContaining({
    files: [expect.objectContaining({ name: 'a.fit', size_bytes: 8 })],
    catalog: expect.objectContaining({ name: 'M31', frame_type: 'light', equipment_train_id: captureTrain.id }),
  })));
  expect(steps).toEqual(['camera', 'group']);
});

test('catalog impact cancellation preserves the draft and approval submits the exact preview token', async () => {
  const writes = vi.fn();
  const endpoint = 'subframe_collection/' + asset.id;
  serve((path, request) => {
    if (path.endsWith('/edit-preview')) return Response.json({
      keep: [{ name: 'Bias' }], detach: [{ name: 'Flat', collection: 'M31', reason: 'equipment_group_changed' }],
      confirmation_token: 'verified',
    });
    if (path === prefix + '/catalog/' + endpoint && request.method === 'PATCH') {
      writes(JSON.parse(String(request.body))); return Response.json({});
    }
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogEditor, { attachTo: container, props: {
    endpoint, group: true, record: { name: 'M31', revision: 4, frame_type: 'light', calibration_state: 'unknown',
      equipment_train_id: '99999999-9999-4999-8999-999999999999', filter_state: 'unknown' },
  }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  app.extensionManager.dialog.confirm.mockReset().mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  await page.getByRole('combobox', { name: 'Equipment Train' }).click();
  await page.getByRole('option', { name: captureTrain.name }).click();
  await button('Save').click();
  await vi.waitFor(() => expect(app.extensionManager.dialog.confirm).toHaveBeenCalledTimes(1));
  expect(writes).not.toHaveBeenCalled();
  await button('Save').click();
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith({
    revision: 4, equipment_train_id: captureTrain.id, filter_state: 'unknown', filter_id: null, confirmation_token: 'verified',
  }));
});


test('asset type filter offers only types found in the catalog', async () => {
  serve(path => {
    if (path.startsWith(prefix + '/catalog/assets?')) return Response.json({ items: [
      facet({ id: asset.id, name: asset.name, asset_type: 'master_frame', master_type: 'unknown' }),
      facet({ id: 'video', name: 'Moon.mp4', asset_type: 'video' }),
    ], next: null });
    return undefined;
  });
  openSidebar();
  await allAssets();
  await button('Filters').click();
  await expect.element(button('Master Frame 1')).toBeVisible();
  await expect.element(button('Video 1')).toBeVisible();
  await expect.element(button('Image Result 1')).not.toBeInTheDocument();
  await button('Video 1').click();
  await userEvent.keyboard('{Escape}');
  await expect.element(button(/Andromeda.fit/)).not.toBeInTheDocument();
});

test('filter sections use the shared disclosure and retain selected options when collapsed', async () => {
  serve();
  openSidebar();
  await allAssets();
  await button('Filters').click();
  const section = button(/^Asset type/);
  await expect.element(section).toHaveAttribute('aria-expanded', 'true');
  await button('Master Frame 1').click();
  await section.click();
  await expect.element(section).toHaveAttribute('aria-expanded', 'false');
  const contentId = section.element().getAttribute('aria-controls');
  expect(contentId && document.getElementById(contentId)?.hasAttribute('hidden')).toBe(true);
  await section.click();
  await expect.element(button('Master Frame 1')).toHaveAttribute('aria-pressed', 'true');
  expect(document.querySelector('.ap-assets-filter-popover summary')).toBeNull();
});

test('facet filtering keeps matching subframe groups and combines categories', async () => {
  serve(path => {
    if (path.startsWith(prefix + '/library/import-groups?')) return Response.json({ items: [
      { id: 'light-group', revision: 1, name: 'Lights', frame_type: 'light', count: 1, workspaces: [] },
      { id: 'dark-group', revision: 1, name: 'Darks', frame_type: 'dark', count: 1, workspaces: [] },
    ], next: null });
    if (path.startsWith(prefix + '/catalog/assets?')) return Response.json({ items: [
      facet({ id: 'light-group', name: 'Lights', asset_type: 'subframe_collection', frame_type: 'light' }),
      facet({ id: 'dark-group', name: 'Darks', asset_type: 'subframe_collection', frame_type: 'dark' }),
      facet({ id: asset.id, name: asset.name, asset_type: 'master_frame', master_type: 'dark' }),
    ], next: null });
    return undefined;
  });
  openSidebar();
  await allAssets();
  await button('Filters').click();
  await button('Subframe Group 2').click();
  await button('Dark 1').click();
  await userEvent.keyboard('{Escape}');
  await expect.element(button(/Darks/)).toBeVisible();
  await expect.element(button(/Lights/)).not.toBeInTheDocument();
  await expect.element(button(/Andromeda.fit/)).not.toBeInTheDocument();
});

test.each([
  { kind: 'video', endpoint: 'video' },
  { kind: 'image_result', endpoint: 'image_result' },
])('catalog $endpoint detail shows the registered location', async ({ kind, endpoint }) => {
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path === prefix + '/catalog/' + endpoint + '/' + asset.id) return Response.json({
      id: asset.id, name: 'Result', revision: 1, asset_type: kind, workspace_id: workspace.id, relative_path: 'objects/images/result.fit', notes: 'Test note',
      filter_state: 'unknown', equipment_snapshot: { name: 'Imaging train' },
      filter_snapshot: { name: 'Historic H-alpha' },
    });
    return undefined;
  });
  const container = document.createElement('div');
  document.body.append(container);
  const wrapper = mount(CatalogDetails, { attachTo: container,
    props: { asset: { ...asset, catalog_resource: kind } }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await expect.element(page.getByText('C:/test/workspace/objects/images/result.fit')).toBeVisible();
  await expect.element(page.getByText('Test note')).toBeVisible();
  expect(wrapper.find('.ap-catalog-subtitle').text()).toBe(endpoint === 'video' ? 'Video' : 'Image Result');
  await expect.element(page.getByRole('heading', { name: 'Equipment and filter' })).not.toBeInTheDocument();
});

test.each([{}, { master_type: null }, { master_type: 'invalid' }])('master detail rejects missing or invalid purpose', async fields => {
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path === prefix + '/catalog/image_result/' + asset.id) return Response.json({
      id: asset.id, name: 'Master', revision: 1, asset_type: 'master_frame', ...fields,
    });
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogDetails, { attachTo: container,
    props: { asset: { ...asset, catalog_resource: 'image_result' } }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
});

test.each([undefined, 'video', 'subframe_collection', ['image_result']])('image detail rejects missing or mismatched asset type', async assetType => {
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path === prefix + '/catalog/image_result/' + asset.id) return Response.json({
      id: asset.id, name: 'Result', revision: 1, asset_type: assetType,
    });
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogDetails, { attachTo: container,
    props: { asset: { ...asset, catalog_resource: 'image_result' } }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
});

test.each([{ id: 'different' }, { name: '' }, { revision: 0 }, { revision: 1.5 }])('image detail rejects invalid identity or revision', async fields => {
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path === prefix + '/catalog/image_result/' + asset.id) return Response.json({
      id: asset.id, name: 'Result', revision: 1, asset_type: 'image_result', ...fields,
    });
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogDetails, { attachTo: container,
    props: { asset: { ...asset, catalog_resource: 'image_result' } }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
});

test('subframe detail rejects a response for a different file', async () => {
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path === prefix + '/catalog/subframe_collection/group?summary=1&bindings=1') return Response.json({
      id: 'group', name: 'Group', revision: 1, asset_type: 'subframe_collection',
    });
    if (path === prefix + '/catalog/subframe_collection/group/files/' + asset.id) return Response.json({ id: 'other' });
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogDetails, { attachTo: container,
    props: { asset: { ...asset, import_group_id: 'group' } }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
});

test('catalog deletion shows associations and respects cancel before submitting the inspected revision', async () => {
  const deleted = vi.fn();
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  const path = prefix + '/catalog/image_result/' + asset.id;
  serve((route, request) => {
    if (route === prefix + '/storage') return Response.json(storage(1));
    if (route === path + '/deletion-impact') return Response.json({
      name: 'Result', impact_revision: 'asset-impact', has_associations: true,
      projects: [{ project: 'M31', name: 'Result' }],
      calibration_bindings: [], sources: [], files: [{}],
    });
    if (route === path && request.method === 'DELETE') {
      deleted(JSON.parse(String(request.body)));
      return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 });
    }
    if (route === path) return Response.json({ id: asset.id, name: 'Result', asset_type: 'image_result', revision: 7 });
  });
  const container = document.createElement('div');
  document.body.append(container);
  const wrapper = mount(CatalogDetails, { attachTo: container,
    props: { asset: { ...asset, catalog_resource: 'image_result' } }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button('More actions').click();
  await page.getByRole('menuitem', { name: 'Delete asset', exact: true }).click();
  await vi.waitFor(() => expect(app.extensionManager.dialog.confirm).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ title: 'Delete Result?',
      message: expect.stringContaining('Delete 1 files managed by AstroPhoto'),
      itemList: ['Project M31 · Result'],
    }),
  ));
  expect(deleted).not.toHaveBeenCalled();
  await button('More actions').click();
  await page.getByRole('menuitem', { name: 'Delete asset', exact: true }).click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('REVISION_CONFLICT');
  expect(deleted).toHaveBeenCalledExactlyOnceWith({ revision: 7, impact_revision: 'asset-impact' });
  expect(wrapper.emitted('removed')).toBeUndefined();
});

test('open group details refresh on library changes without losing an edit', async () => {
  let record = { id: 'group', name: 'Original group', asset_type: 'subframe_collection', revision: 1, count: 2,
    frame_type: 'unknown', calibration_state: 'unknown' };
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path === prefix + '/catalog/subframe_collection/group?summary=1&bindings=1')
      return Response.json(record);
    return undefined;
  });
  const container = document.createElement('div');
  document.body.append(container);
  const wrapper = mount(CatalogDetails, { attachTo: container, props: { groupId: 'group' },
    global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await expect.element(page.getByRole('heading', { name: 'Original group' })).toBeVisible();
  record = { ...record, name: 'Updated group', revision: 2, count: 3 };
  app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await expect.element(page.getByRole('heading', { name: 'Updated group' })).toBeVisible();
  expect(wrapper.text()).toContain('3 frames');
  await button('Edit').click();
  const name = page.getByRole('textbox', { name: 'Name', exact: true });
  await name.fill('My unsaved change');
  record = { ...record, name: 'Changed remotely', revision: 3, count: 4 };
  app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await new Promise(resolve => setTimeout(resolve, 300));
  await expect.element(name).toHaveValue('My unsaved change');
  app.extensionManager.dialog.confirm.mockResolvedValue(true);
  await button('Cancel operation').click();
  await expect.element(page.getByRole('heading', { name: 'Changed remotely' })).toBeVisible();
  expect(wrapper.text()).toContain('4 frames');
});

test('catalog equipment binding can be selected, saved, and explicitly unbound', async () => {
  const trainId = '88888888-8888-4888-8888-888888888888';
  const filterId = '99999999-9999-4999-8999-999999999999';
  const train = { id: trainId, name: 'Imaging train', notes: null, status: 'published', row_version: 1,
    camera_id: null, primary_optics_id: null, accessory_id: null, filter_ids: [filterId], other_ids: [],
    summary: { camera: null, primary_optics: null, accessories: [], filters: ['L'], others: [] } };
  const requests: Record<string, unknown>[] = [];
  serve((path, request) => {
    if (path.startsWith(prefix + '/optical-trains?')) return Response.json({ items: [train], next: null });
    if (path === prefix + '/optical-trains/' + trainId) return Response.json(train);
    if (path === prefix + '/catalog/image_result/' + asset.id && request.method === 'PATCH') {
      requests.push(JSON.parse(String(request.body)));
      return Response.json({});
    }
    return undefined;
  });
  const wrapper = mount(CatalogOpticalBinding, { attachTo: document.body,
    props: { endpoint: 'image_result/' + asset.id, record: { revision: 1, filter_state: 'unknown' } },
    global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => wrapper.unmount());
  await button('Edit equipment train').click();
  const trainSelect = page.getByRole('combobox', { name: 'Equipment Train', exact: true });
  await expect.element(trainSelect).toBeEnabled();
  await trainSelect.click();
  await page.getByRole('option', { name: 'Imaging train', exact: true }).click();
  const filterSelect = page.getByRole('combobox', { name: 'Filter', exact: true });
  await expect.element(filterSelect).toBeEnabled();
  await filterSelect.click();
  await page.getByRole('option', { name: 'L', exact: true }).click();
  await button('Save').click();
  await vi.waitFor(() => expect(requests[0]).toEqual({ revision: 1, equipment_train_id: trainId,
    filter_state: 'selected', filter_id: filterId }));
  await wrapper.setProps({ record: { revision: 2, equipment_train_id: trainId, filter_state: 'selected', filter_id: filterId } });
  await button('Edit equipment train').click();
  await page.getByRole('combobox', { name: 'Equipment Train', exact: true }).click();
  await page.getByRole('option', { name: 'Unspecified', exact: true }).click();
  await button('Save').click();
  await vi.waitFor(() => expect(requests[1]).toEqual({ revision: 2, equipment_train_id: null,
    filter_state: 'unknown', filter_id: null }));
});

test('asset edits preserve a deleted equipment group by its historical ID', async () => {
  const groupId = '88888888-8888-4888-8888-888888888888';
  const historical = { ...asset, attributes: { ...asset.attributes, optical_train_id: groupId } };
  let sent: unknown;
  serve((path, request) => {
    if (path === prefix + '/optical-trains/' + groupId) return Response.json({ error: { code: 'TRAIN_NOT_FOUND' } }, { status: 404 });
    if (path === prefix + '/library/assets/' + asset.id && request.method === 'PATCH') {
      sent = JSON.parse(String(request.body));
      return Response.json(historical);
    }
    return undefined;
  });
  const wrapper = mount(AssetEditor, { attachTo: document.body, props: { asset: historical },
    global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => wrapper.unmount());
  await expect.element(page.getByRole('combobox', { name: 'Equipment group' })).toHaveTextContent(groupId);
  await page.getByRole('textbox', { name: 'Target', exact: true }).fill('M31 core');
  await button('Save').click();
  expect(sent).toMatchObject({ attributes: { target: 'M31 core', optical_train_id: groupId } });
});

test('outer asset rows show name and type without batch selection or actions', async () => {
  serve();
  openSidebar();
  await allAssets();
  await expect.element(page.getByRole('button', { name: 'Andromeda.fit Master Frame', exact: true })).toBeVisible();
  await expect.element(button('Filters')).toBeVisible();
  await expect.element(button('Import Assets')).toBeVisible();
  expect(button('Select multiple').elements()).toHaveLength(0);
  expect(page.getByRole('button', { name: 'More actions' }).elements()).toHaveLength(0);
  expect(page.getByRole('checkbox', { name: /Select / }).elements()).toHaveLength(0);
});

test('asset rows identify videos, masters, results and unknown types', async () => {
  const rows = [
    { ...asset, name: 'video.mp4', catalog_resource: 'video', attributes: {} },
    { ...asset, id: 'a', name: 'master.fit', catalog_resource: 'image_result', attributes: { role: 'master_frame' } },
    { ...asset, id: 'b', name: 'result.fit', catalog_resource: 'image_result', attributes: { role: 'processed' } },
    { ...asset, id: 'c', name: 'unknown.fit', catalog_resource: 'image_result', attributes: {} },
  ];
  serve(path => path.startsWith(prefix + '/library/assets?') ? Response.json({ items: rows, next: null }) : undefined);
  openSidebar();
  await allAssets();
  for (const name of ['video.mp4 Video', 'master.fit Master Frame', 'result.fit Image Result', 'unknown.fit Unknown']) {
    await expect.element(page.getByRole('button', { name, exact: true })).toBeVisible();
  }
});

test('the library opens a calibration master through its catalog resource', async () => {
  const master = { ...asset, catalog_resource: 'calibration_master', name: 'Dark.fit' };
  const imageResult = vi.fn();
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(0));
    if (path.startsWith(prefix + '/library/assets?')) return Response.json({ items: [master], next: null });
    if (path === prefix + '/catalog/calibration_master/' + master.id) {
      return Response.json({ id: master.id, name: 'Registered dark', revision: 1, asset_type: 'master_frame', master_type: 'dark' });
    }
    if (path === prefix + '/catalog/image_result/' + master.id) imageResult();
    return undefined;
  });
  openSidebar();
  await allAssets();
  await button('Dark.fit Master Frame').click();
  await expect.element(page.getByRole('heading', { name: 'Registered dark' })).toBeVisible();
  expect(imageResult).not.toHaveBeenCalled();
});

test.each([false, true])('calibration candidates show capture parameters before selection (replacement: %s)', async replacement => {
  const id = '88888888-8888-4888-8888-888888888888';
  const bind = vi.fn();
  const compare = vi.fn();
  if (replacement) app.extensionManager.dialog.confirm.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  serve((path, request) => {
    if (path === prefix + '/catalog/subframe_collection/' + id) {
      const masterIds = bind.mock.calls.length ? ['conflict'] : replacement ? ['existing'] : [];
      return Response.json({ frame_type: 'light', master_ids: masterIds });
    }
    if (path.startsWith(prefix + '/catalog/calibration_master?')) return Response.json({ items: [
      { id: 'match', name: 'Dark 120', master_type: 'dark', exposure_seconds: 120 },
      { id: 'unknown', name: 'Dark no exposure', master_type: 'dark' },
      ...(!bind.mock.calls.length ? [{ id: 'conflict', name: 'Dark 300', master_type: 'dark', exposure_seconds: 300 }] : []),
    ], next: null });
    if (path.endsWith('/bindings') && request.method !== 'POST') {
      return Response.json({ items: [bind.mock.calls.length
        ? { id: 'conflict', name: 'Dark 300', master_type: 'dark' }
        : { id: 'existing', name: 'Existing Dark', master_type: 'dark' }] });
    }
    if (path.endsWith('/bindings') && request.method === 'POST') {
      const body = JSON.parse(String(request.body));
      if (!body.preview) {
        bind(body);
        return Response.json({});
      }
      compare(body);
      return Response.json({ confirmation_token: 'token', items: [
        { id: 'match', fields: { camera_id: { status: 'match', actual: 'A', expected: 'A' } } },
        { id: 'unknown', fields: { gain: { status: 'unknown', actual: null, expected: 100 } } },
        { id: 'conflict', fields: { camera_id: { status: 'difference', actual: 'A', expected: 'B' } },
          ...(replacement ? { previous_master_name: 'Existing Dark' } : {}) },
      ].filter(item => body.master_ids.includes(item.id)) });
    }
    return undefined;
  });
  const element = document.createElement('div'); element.className = 'astrophoto-ui'; document.body.append(element);
  const wrapper = mount(CatalogCalibration, { attachTo: element, props: { id }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); element.remove(); });
  await expect.element(page.getByRole('heading', { name: 'Calibration master' })).toBeVisible();
  const dark = page.getByRole('combobox', { name: 'Dark', exact: true });
  if (replacement) await expect.element(dark).toHaveTextContent('Existing Dark');
  await dark.click();
  const candidate = page.getByRole('option', { name: /Dark 120/ });
  await expect.element(candidate).toBeVisible();
  expect(candidate.element().textContent).toContain('Exposure (s): 120');
  expect(page.getByRole('option', { name: /Dark no exposure/ }).element().textContent).toContain('Exposure (s): Not entered');
  await page.getByRole('option', { name: /Dark 300/ }).click();
  await expect.element(page.getByText(/Difference \(A \/ B\)/)).not.toBeInTheDocument();
  expect(compare).not.toHaveBeenCalled();
  expect(bind).not.toHaveBeenCalled();
  const confirm = button('Bind Calibration Masters');
  await confirm.click();
  if (replacement) {
    await expect.poll(() => app.extensionManager.dialog.confirm.mock.calls.length).toBe(1);
    await expect.element(confirm).toBeEnabled();
    expect(bind).not.toHaveBeenCalled();
    expect(app.extensionManager.dialog.confirm).toHaveBeenLastCalledWith(expect.objectContaining({
      message: expect.stringContaining('Existing Dark'),
    }));
    await confirm.click();
  }
  await expect.poll(() => bind.mock.calls).toEqual([[{ master_ids: ['conflict'], preview: false, confirmation_token: 'token' }]]);
  await expect.element(dark).toHaveTextContent('Dark 300');
  await expect.element(button('Bind Calibration Masters')).not.toBeInTheDocument();
});

test.each(['missing cursor', 'repeated cursor', 'duplicate master', 'malformed bindings'])('calibration rejects %s instead of showing partial candidates', async failure => {
  const id = '88888888-8888-4888-8888-888888888888';
  serve(path => {
    if (path === prefix + '/catalog/subframe_collection/' + id) return Response.json({ frame_type: 'light', master_ids: failure === 'malformed bindings' ? ['existing'] : [] });
    if (path.startsWith(prefix + '/catalog/calibration_master?')) {
      const item = { id: 'candidate', name: 'Dark', master_type: 'dark' };
      const items = failure === 'duplicate master' ? [item, item] : [item];
      if (failure === 'missing cursor') return Response.json({ items });
      return Response.json({ items, next: failure === 'repeated cursor' ? 'again' : null });
    }
    if (path.endsWith('/bindings')) return Response.json({ items: [{ id: 'existing' }] });
    return undefined;
  });
  const element = document.createElement('div'); element.className = 'astrophoto-ui'; document.body.append(element);
  const wrapper = mount(CatalogCalibration, { attachTo: element, props: { id }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); element.remove(); });
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
  expect(wrapper.text()).not.toContain('Dark');
});

test('subframe group editor submits group parameters and preserves optical snapshot when unchanged', async () => {
  let sent: any;
  serve((path, request) => {
    if (path === prefix + '/catalog/subframe_collection/group' && request.method === 'PATCH') {
      sent = JSON.parse(String(request.body)); return Response.json({ id: 'group' });
    }
    return undefined;
  });
  const container = document.createElement('div');
  container.className = 'astrophoto-ui';
  container.style.width = '300px';
  document.body.append(container);
  const wrapper = mount(CatalogEditor, { attachTo: container, props: { endpoint: 'subframe_collection/group', group: true,
    record: { name: 'Group', revision: 1, frame_type: 'light', calibration_state: 'unknown', filter_state: 'unknown', gain: 100 } },
    global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  for (const id of ['ap-edit-frame-type', 'ap-edit-calibration-state']) {
    expect(container.querySelector<HTMLElement>('#' + id)!.getBoundingClientRect().width).toBeGreaterThan(80);
  }
  await expect.element(page.getByRole('heading', { name: 'Capture Parameters' })).toBeVisible();
  await page.getByRole('spinbutton', { name: 'Gain' }).fill('120');
  await button('Save').click();
  await vi.waitFor(() => expect(sent).toEqual({ revision: 1, gain: 120 }));
});

test('subframe group displays shared parameters and read-only frame details', async () => {
  const groupId = '88888888-8888-4888-8888-888888888888';
  const first = { ...asset, import_group_id: groupId };
  const second = { ...first, id: '99999999-9999-4999-8999-999999999999', name: 'Andromeda-2.fit' };
  const removed = vi.fn();
  app.extensionManager.dialog.confirm.mockResolvedValue(true);
  serve((path, request) => {
    if (path === prefix + '/storage') return Response.json(storage(1));
    if (path === prefix + '/catalog/subframe_collection/' + groupId + '/files/' + second.id + '/deletion-impact') {
      return Response.json({ name: second.name, impact_revision: 'frame-impact', has_associations: false, files: [] });
    }
    if (path === prefix + '/catalog/subframe_collection/' + groupId + '/files/' + second.id && request.method === 'DELETE') {
      removed(JSON.parse(String(request.body)));
      return Response.json({ id: second.id, deleted: true, cleanup_pending: true });
    }
    if (path.startsWith(prefix + '/library/import-groups?')) return Response.json({ items: [{
      id: groupId, name: 'M31 capture', frame_type: 'light', available: true, revision: 7, count: 2,
      workspaces: [{ id: 'd', name: 'Disk D', count: 1 }, { id: 'e', name: 'Disk E', count: 1 }],
    }], next: null });
    if (path.includes('import_group_id=ungrouped')) return empty();
    if (path === prefix + '/catalog/subframe_collection/' + groupId + '/files?view=assets') {
      return Response.json({ items: [first, second], next: null });
    }
    if (path === prefix + '/catalog/subframe_collection/' + groupId + '/files/' + second.id)
      return Response.json({ id: second.id, workspace_id: workspace.id, relative_path: 'objects/subframes/two.fit' });
    if (path === prefix + '/catalog/subframe_collection/' + groupId + '?summary=1&bindings=1') return Response.json({ id: groupId,
      name: 'M31 capture', revision: 1, asset_type: 'subframe_collection', frame_type: 'light', calibration_state: 'uncalibrated', exposure_seconds: 180,
      equipment_snapshot: { name: 'Rig', components: [
        { id: 'camera', equipment_type: 'camera', name: 'Camera 1', product_name: 'ASI2600MM' },
        { id: 'filter1', equipment_type: 'filter', name: 'L filter' },
        { id: 'filter2', equipment_type: 'filter', name: 'Ha filter' },
      ] }, filter_state: 'selected', filter_snapshot: { name: 'L filter' }, master_ids: [], count: 2 });
    return undefined;
  });
  openSidebar();
  await allAssets();
  const groupRow = page.getByRole('button', { name: 'M31 capture Subframe Group', exact: true });
  await groupRow.click();
  await page.getByRole('button', { name: 'More actions' }).first().click();
  await expect.element(page.getByRole('menuitem', { name: 'Create Source node', exact: true })).not.toBeInTheDocument();
  await expect.element(page.getByRole('menuitem', { name: 'Delete asset', exact: true })).toBeVisible();
  await userEvent.keyboard('{Escape}');
  await expect.element(page.getByRole('heading', { name: 'Equipment and filter' })).toBeVisible();
  await expect.element(page.getByText(/Camera 1/)).toBeVisible();
  await expect.element(page.getByText('ASI2600MM')).toBeVisible();
  await expect.element(page.getByText('L filter')).toBeVisible();
  expect(page.getByText('Ha filter').elements()).toHaveLength(0);
  await expect.element(page.getByRole('heading', { name: 'Capture Parameters' })).toBeVisible();
  await expect.element(page.getByText('180', { exact: true })).toBeVisible();
  expect(app.api.fetchApi.mock.calls.some(([path]) => path.includes('/files?view=assets'))).toBe(false);
  await button('2 frames').click();
  await button(/Andromeda-2/).click();
  await expect.element(page.getByText('C:/test/workspace/objects/subframes/two.fit')).toBeVisible();
  expect(page.getByRole('button', { name: 'Save' }).elements()).toHaveLength(0);
  await button('Back').click();
  await page.getByRole('button', { name: 'More actions' }).nth(2).click();
  await page.getByRole('menuitem', { name: 'Remove subframe', exact: true }).click();
  await vi.waitFor(() => expect(removed).toHaveBeenCalledWith({ revision: 7, impact_revision: 'frame-impact' }));
  await vi.waitFor(() => expect(app.extensionManager.toast.warning).toHaveBeenCalledWith(
    'The asset was deleted, but cleanup is incomplete. Check storage status.', expect.anything()));
  await button('Back').click();
  await expect.element(groupRow).toBeVisible();
});

test('import offers four types and opens the appropriate browser file picker', async () => {
  serve(path => path === prefix + '/storage' ? Response.json(storage(1)) : undefined);
  const click = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  openSidebar();
  await importAssets();
  for (const kind of ['Subframe Group', 'Video', 'Master Frame', 'Image Result']) await kindButton(kind).click();
  expect(click).toHaveBeenCalledTimes(4);
});

test('UX-01/02: preserves the Assets filters and retains three host tabs in a narrow sidebar', async () => {
  serve(path => path.startsWith(prefix + '/catalog/projects?')
    ? Response.json({ items: [project], next: null })
    : undefined);
  const { element, i18n } = openSidebar(245);
  await expect.element(tab('All Assets')).toBeVisible();
  const assetsTabs = element.querySelectorAll<HTMLElement>('[aria-label="Assets"] [role="tab"]');
  expect(Array.from(assetsTabs, item => item.textContent?.trim())).toEqual(['All Assets', 'Projects']);
  assetsTabs[0].focus();
  await userEvent.keyboard('{ArrowRight}');
  await expect.element(tab('Projects')).toHaveFocus();
  await userEvent.keyboard('{Enter}');
  await expect.element(page.getByRole('combobox', { name: 'Search projects and assets' })).toBeVisible();
  const projectToolbar = element.querySelector<HTMLElement>('.ap-project-toolbar')!;
  const projectSearch = element.querySelector<HTMLElement>('.ap-project-tree-search')!;
  const projectRow = button(project.name);
  await expect.element(projectRow).toBeVisible();
  const toolbarBounds = projectToolbar.getBoundingClientRect();
  const searchBounds = projectSearch.getBoundingClientRect();
  expect(searchBounds.width).toBeCloseTo(toolbarBounds.width, 0);
  expect(searchBounds.top).toBeGreaterThan(toolbarBounds.top);
  expect(searchBounds.bottom).toBeLessThan(projectRow.element().getBoundingClientRect().top);
  await expect.element(page.getByRole('heading', { name: 'Calibration Library' })).not.toBeInTheDocument();
  await allAssets();
  expect(element.querySelector('#ap-asset-panel-allAssets > .ap-assets-toolbar details')).toBeNull();
  await expect.element(button(/Andromeda.fit/)).toBeVisible();
  await page.getByRole('combobox', { name: 'Search assets' }).fill('Andromeda');
  await button('Filters').click();
  await button('Master Frame 1').click();
  await userEvent.keyboard('{Escape}');
  await expect.element(page.getByRole('heading', { name: 'Calibration Library' })).not.toBeInTheDocument();
  await expect.element(page.getByRole('combobox', { name: 'Search assets' })).toHaveValue('Andromeda');
  await button('Filters').click();
  await expect.element(button('Master Frame 1')).toHaveAttribute('aria-pressed', 'true');
  await userEvent.keyboard('{Escape}');
  expect(element.querySelector('#ap-tab-assets')?.closest('[role="tablist"]')?.children).toHaveLength(3);
  const view = element.querySelector<HTMLElement>('#ap-asset-panel-allAssets')!;
  expect(view.scrollWidth).toBeLessThanOrEqual(view.clientWidth);
  i18n.global.locale.value = 'zh';
  await expect.element(tab('全部素材')).toBeVisible();
});

test('filter popover remains available and view settings are removed', async () => {
  serve();
  openSidebar();
  await allAssets();
  expect(button('View settings').elements()).toHaveLength(0);
  await button('Filters').click();
  await expect.element(button('Master Frame 1')).toBeVisible();
});

test('filter menu loads all catalog pages and preserves search on clear', async () => {
  serve((path) => {
    if (!path.startsWith(prefix + '/catalog/assets?')) return undefined;
    const params = new URLSearchParams(path.split('?')[1]);
    return Response.json(params.get('after') ? { items: [facet({ id: 'video', name: 'Orion.mp4', asset_type: 'video' })], next: null } : { items: [facet({ id: asset.id, name: asset.name, asset_type: 'master_frame' })], next: 'next' });
  });
  openSidebar();
  await allAssets();
  await button('Filters').click();
  await expect.element(button('Video 1')).toBeVisible();
  await button('Master Frame 1').click();
  await userEvent.keyboard('{Escape}');
  await page.getByRole('combobox', { name: 'Search assets' }).fill('Andromeda');
  await button('Filters').click();
  await button('Clear filters').click();
  await userEvent.keyboard('{Escape}');
  await expect.element(page.getByRole('combobox', { name: 'Search assets' })).toHaveValue('Andromeda');
  await expect.element(button('Filters')).toHaveFocus();
});

test('empty asset library offers no filter categories', async () => {
  serve(path => path.startsWith(prefix + '/library/assets?') || path.startsWith(prefix + '/catalog/assets?') ? empty() : undefined);
  openSidebar();
  await allAssets();
  await button('Filters').click();
  await expect.element(page.getByText('No filter options available yet.')).toBeVisible();
  await expect.element(page.getByRole('combobox', { name: 'Target', exact: true })).not.toBeInTheDocument();
});

test('filter options report a loading failure and can retry', async () => {
  let failed = false;
  serve(path => {
    if (path.startsWith(prefix + '/catalog/assets?') && !failed) {
      failed = true;
      return new Response(null, { status: 500 });
    }
    return undefined;
  });
  openSidebar();
  await allAssets();
  await button('Filters').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  await retryNotice();
  await expect.element(button('Master Frame 1')).toBeVisible();
});

test('filter options reject a missing pagination cursor and recover on retry', async () => {
  let malformed = true;
  serve(path => {
    if (path.startsWith(prefix + '/catalog/assets?') && malformed) return Response.json({ items: [] });
    return undefined;
  });
  openSidebar();
  await allAssets();
  await button('Filters').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  await expect.element(page.getByText('No filter options available yet.')).not.toBeInTheDocument();
  malformed = false;
  await retryNotice();
  await expect.element(button('Master Frame 1')).toBeVisible();
});

test('filter options reject missing required group metadata rather than reporting unknown', async () => {
  serve(path => path.startsWith(prefix + '/catalog/assets?') ? Response.json({ items: [
    facet({ id: 'group', name: 'Group', asset_type: 'subframe_collection', frame_type: undefined }),
  ], next: null }) : undefined);
  openSidebar();
  await allAssets();
  await button('Filters').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
  expect(page.getByRole('button', { name: 'Unknown 1', exact: true }).elements()).toHaveLength(0);
});

test('import calibration rejects malformed candidate responses', async () => {
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(3));
    if (path === prefix + '/storage/native-picker') return Response.json({ status: 'selected', path: 'C:/Photos/M31' });
    if (path === prefix + '/catalog/source-folder') return Response.json({ names: ['a.fit'] });
    if (path.startsWith(prefix + '/catalog/calibration-candidates?')) return Response.json({ items: [{
      id: 'master', name: 'Dark', master_type: false,
    }], next: null });
    return undefined;
  });
  const { element } = openSidebar();
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Subframe Group').click();
  selectImportFile(element, new File(['12345678'], 'a.fit', { lastModified: 1234 }), true);
  await page.getByRole('combobox', { name: 'Frame Type' }).click();
  await page.getByRole('option', { name: 'Light', exact: true }).click();
  await expect.element(page.getByRole('heading', { name: 'Calibration Library' })).toBeVisible();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
  await expect.element(page.getByRole('combobox', { name: 'Dark', exact: true })).toBeDisabled();
});

test('subframe import keeps one master per type and waits for candidate verification', async () => {
  const preview = vi.fn();
  let failCandidates = false;
  serve((path, request) => {
    if (path === prefix + '/storage') return Response.json(storage(3));
    if (path.startsWith(prefix + '/catalog/calibration-candidates?')) return failCandidates
      ? new Response(null, { status: 503 }) : Response.json({ items: [
      { id: 'dark-one', name: 'First dark', master_type: 'dark', status: 'match', comparison: {} },
      { id: 'dark-two', name: 'Second dark', master_type: 'dark', status: 'match', comparison: {} },
      { id: 'bias-one', name: 'First bias', master_type: 'bias', status: 'match', comparison: {} },
    ], next: null });
    if (path === prefix + '/library/direct-imports/preview') {
      preview(JSON.parse(String(request.body)));
      return Response.json({ preview_id: 'preview', file_count: 1, failed: 1, size_bytes: 8, workspaces: [] });
    }
    return undefined;
  });
  const { element } = openSidebar(245);
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Subframe Group').click();
  selectImportFile(element, new File(['12345678'], 'a.fit', { lastModified: 1234 }), true);
  await page.getByRole('combobox', { name: 'Frame Type' }).click();
  await page.getByRole('option', { name: 'Light', exact: true }).click();
  const dark = page.getByRole('combobox', { name: 'Dark', exact: true });
  const bias = page.getByRole('combobox', { name: 'Bias', exact: true });
  await page.getByRole('combobox', { name: 'Equipment Train', exact: true }).click();
  await page.getByRole('option', { name: captureTrain.name, exact: true }).click();
  await expect.element(dark).toBeEnabled();
  const darkControl = dark.element();
  const darkLabel = element.querySelector(`label[for="${darkControl.id}"]`)!;
  expect(darkLabel.getBoundingClientRect().bottom).toBeLessThan(darkControl.getBoundingClientRect().top);
  expect(darkControl.getBoundingClientRect().right).toBeLessThanOrEqual(element.getBoundingClientRect().right);
  await dark.click();
  await page.getByRole('option', { name: 'First dark' }).click();
  await bias.click();
  await page.getByRole('option', { name: 'First bias' }).click();
  await page.getByRole('textbox', { name: 'Name' }).fill('Calibrated group');
  await expect.element(button('Import')).toBeEnabled();
  failCandidates = true;
  await dark.click();
  await page.getByRole('option', { name: 'Second dark' }).click();
  await expect.element(page.getByText('Retry checking the selected master frames before importing.')).toBeVisible();
  await expect.element(dark).toHaveTextContent('Second dark');
  await expect.element(bias).toHaveTextContent('First bias');
  await expect.element(button('Import')).toBeDisabled();
  expect(preview).not.toHaveBeenCalled();
  failCandidates = false;
  await button('Retry').click();
  await expect.element(dark).toBeEnabled();
  await button('Import').click();
  await vi.waitFor(() => expect(preview).toHaveBeenCalledWith(expect.objectContaining({
    catalog: expect.objectContaining({ master_ids: ['bias-one', 'dark-two'] }),
  })));
});

test('copy subframe selection appends folders and removes only the selected frame', async () => {
  serve(path => path === prefix + '/storage' ? Response.json(storage(3)) : undefined);
  const { element } = openSidebar();
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Subframe Group').click();
  const input = element.querySelector<HTMLInputElement>('input[webkitdirectory]')!;
  for (const folder of ['First', 'Second']) {
    const file = new File([folder], folder + '.fit');
    Object.defineProperty(file, 'webkitRelativePath', { value: folder + '/' + file.name });
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  await button('2 frames').click();
  await button('Remove First/First.fit').click();
  await expect.element(button('1 frames')).toBeVisible();
  await expect.element(button('Remove Second/Second.fit')).toBeVisible();
});

test('copy previews file metadata, writes on confirmation and resumes only the missing original after reopening', async () => {
  const scope = pageScope();
  cleanups.push(()=>scope.stop());
  const {global} = createFrontendI18n();
  scope.run(()=>bindTaskTracking(pageRef(true),pageRef(true),(key,values)=>global.t(key,values??{})));
  const direct = prefix + '/library/direct-imports';
  const files = [new File(['fit'], 'M31.fit', { lastModified: 1234 }), new File(['moon'], 'Moon.fit', { lastModified: 5678 })];
  for (const file of files) Object.defineProperty(file, 'webkitRelativePath', { value: 'Panel01/' + file.name });
  const entries = files.map((file, index) => ({ id: 'entry-' + index, index, name: file.name, size_bytes: file.size,
    last_modified_ms: file.lastModified, workspace_id: workspace.id, lane: 'disk-0', status: 'pending', error: null as string | null }));
  const receipt = () => Response.json({ id: 'job', group_id: null, phase: entries.every(entry => entry.status === 'copied') ? 'completed' : 'importing', entries, binding_error: null });
  const puts: string[] = [];
  const previews: Record<string, unknown>[] = [];
  serve((path, request) => {
    if (path === prefix + '/storage') return Response.json(storage(3));
    if (path === prefix + '/storage/operations') return Response.json({ operations: puts.length ? [{
      operation_id: 'job', kind: 'import', phase: entries.every(entry => entry.status === 'copied') ? 'completed' : 'paused',
      error: null, receipt: { direct_import: true, copied: entries.filter(entry => entry.status === 'copied').length, total: 2 },
    }] : [] });
    if (path === direct + '/preview') {
      previews.push(JSON.parse(String(request.body)));
      return Response.json({ preview_id: 'job', file_count: 2, failed: 0, size_bytes: 7,
        workspaces: [{ workspace_id: workspace.id, lane: 'disk-0', file_count: 2, size_bytes: 7 }] });
    }
    if (path === direct || path === direct + '/job') return receipt();
    if (path.startsWith(direct + '/job/files/')) {
      const entry = entries.find(item => path.endsWith('/' + item.id))!;
      expect((request.body as File).name).toBe(entry.name);
      puts.push(entry.name);
      if (puts.length === 2) {
        entry.status = 'failed'; entry.error = 'WORKSPACE_OFFLINE';
        return Response.json({ error: { code: entry.error } }, { status: 409 });
      }
      entry.status = 'copied'; entry.error = null;
      return Response.json({ id: entry.id, status: entry.status, workspace_id: entry.workspace_id });
    }
  });
  const { element } = openSidebar();
  const picker = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Subframe Group').click();
  expect(picker).toHaveBeenCalledOnce();
  const filePicker = element.querySelector<HTMLInputElement>('input[type=file]:not([multiple])')!;
  const directoryPicker = element.querySelector<HTMLInputElement>('input[type=file][webkitdirectory]')!;
  expect(filePicker.multiple).toBe(false);
  expect(directoryPicker.multiple).toBe(true);
  function pick(input: HTMLInputElement, file: File) {
    const selected = new DataTransfer();
    selected.items.add(file);
    input.files = selected.files;
    input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  const captured = new DataTransfer();
  files.forEach(file => captured.items.add(file));
  directoryPicker.files = captured.files;
  directoryPicker.dispatchEvent(new Event('change', { bubbles: true }));
  await selectCaptureCamera('Frame Type');
  await button('Import').click();
  await vi.waitFor(() => expect(previews).toEqual([expect.objectContaining({ settings_revision: 3,
    catalog: expect.objectContaining({ kind: 'subframe_collection', name: 'Panel01' }),
    files: entries.map(({ name, size_bytes, last_modified_ms }) => ({ name, size_bytes, last_modified_ms })) })]));
  expect([undefined, false]).toContain(previews[0].parallel);
  await expect.element(button('Retry remaining files (1)')).toBeEnabled();
  expect(puts).toEqual(['M31.fit', 'Moon.fit']);
  const taskToggle = page.getByRole('button', { name: /Tasks/ });
  await expect.element(taskToggle).toBeVisible();
  await taskToggle.click();
  await tab('Settings').click();
  await button('View and resume import').click();
  await expect.element(button('Retry remaining files (1)')).toBeEnabled();
  await button('All Assets').click();
  sessionStorage.removeItem('astrophoto.directImport.v1');
  await button('View and resume import').click();
  await expect.element(page.getByText('Select the original files to resume the 1 remaining transfers.')).toBeVisible();
  await button('All Assets').click();
  sessionStorage.removeItem('astrophoto.directImport.v1');
  await button('Import Assets').click();
  await button('Resume import job (1/2)').click();
  await expect.element(page.getByText('Select the original files to resume the 1 remaining transfers.')).toBeVisible();
  const reselect = element.querySelector<HTMLInputElement>('.ap-operation input[type=file]')!;
  pick(reselect, files[1]);
  await button('Retry remaining files (1)').click();
  await expect.element(tab('All Assets')).toHaveAttribute('aria-selected', 'true');
  await expect.element(button('Import Assets')).toBeVisible();
  await expect.element(button('All Assets')).not.toBeInTheDocument();
  expect(puts).toEqual(['M31.fit', 'Moon.fit', 'Moon.fit']);
  await vi.waitFor(() => expect(sessionStorage.getItem('astrophoto.directImport.v1')).toBeNull());
});

test('subframe copy preflights the whole manifest and uploads it to the single workspace assigned to the group', async () => {
  const direct = prefix + '/library/direct-imports';
  const jobId = crypto.randomUUID();
  const groupId = crypto.randomUUID();
  const destination = { ...workspace, id: crypto.randomUUID(), name: 'External', is_default: false };
  const preview = vi.fn();
  const start = vi.fn();
  const files = ['Light_001.fit', 'Light_002.fit'].map(name => new File(['x'], name, { lastModified: 1000 }));
  const entries = files.map((file, index) => ({ id: crypto.randomUUID(), index, name: file.name, size_bytes: file.size,
    last_modified_ms: file.lastModified, workspace_id: destination.id, lane: 'disk-1', status: 'pending', error: null }));
  const uploaded: string[] = [];
  const receipt = () => Response.json({ id: jobId, group_id: groupId, entries, total: entries.length, binding_error: null,
    phase: uploaded.length === entries.length ? 'completed' : 'importing' });
  serve((path, request) => {
    if (path === prefix + '/storage') {
      const current = storage(5);
      current.workspaces.push(destination, { ...workspace, id: crypto.randomUUID(), is_default: false, name: 'Offline', status: 'offline' });
      return Response.json(current);
    }
    if (path === direct + '/preview') {
      preview(JSON.parse(String(request.body)));
      return Response.json({ preview_id: jobId, file_count: 2, failed: 0, size_bytes: 2, workspaces: [
        { workspace_id: destination.id, lane: 'disk-1', file_count: 2, size_bytes: 2 },
      ] });
    }
    if (path === direct) { start(JSON.parse(String(request.body))); return receipt(); }
    if (path === direct + '/' + jobId) return receipt();
    if (path.startsWith(direct + '/' + jobId + '/files/')) {
      const url = new URL(path, 'http://localhost');
      const entry = entries.find(item => url.pathname.endsWith('/' + item.id))!;
      expect(url.searchParams.get('workspace_id') ?? entry.workspace_id).toBe(destination.id);
      expect((request.body as File).name).toBe(entry.name);
      entry.status = 'copied';
      uploaded.push(entry.name);
      return Response.json({ id: entry.id, status: entry.status, workspace_id: entry.workspace_id });
    }
  });
  const { element } = openSidebar();
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Subframe Group').click();
  const input = element.querySelector<HTMLInputElement>('input[webkitdirectory]')!;
  const selected = new DataTransfer();
  for (const file of files) {
    Object.defineProperty(file, 'webkitRelativePath', { value: 'M31/' + file.name });
    selected.items.add(file);
  }
  input.files = selected.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
  await selectCaptureCamera('Frame Type');
  await button('Import').click();
  await expect.element(tab('All Assets')).toHaveAttribute('aria-selected', 'true');
  await expect.element(button('Import Assets')).toBeVisible();
  await expect.element(button('All Assets')).not.toBeInTheDocument();
  expect(preview).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ settings_revision: 5,
    files: files.map(file => ({ name: file.name, size_bytes: file.size, last_modified_ms: file.lastModified })),
    catalog: expect.objectContaining({ kind: 'subframe_collection', name: 'M31' }) }));
  const manifest = preview.mock.calls[0][0];
  expect([undefined, false]).toContain(manifest.parallel);
  expect(manifest.workspace_ids).toBeUndefined();
  expect(start).toHaveBeenCalledExactlyOnceWith({ preview_id: jobId, idempotency_key: expect.any(String) });
  expect(uploaded).toEqual(files.map(file => file.name));
});

test('UX-14/20/23: revision conflict preserves modified metadata; Reference has the unified delete action', async () => {
  const mutations: Record<string, unknown>[] = [];
  serve((path, request) => {
    if (path === prefix + '/library/assets/' + asset.id && request.method === 'PATCH') {
      mutations.push(JSON.parse(String(request.body)));
      return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 });
    }
  });
  openSidebar();
  await allAssets();
  await button(/Andromeda.fit/).click();
  await expect.element(button('Delete asset')).toBeVisible();
  await expect.element(button('Permanently delete file')).not.toBeInTheDocument();
  await page.getByRole('textbox', { name: 'Target', exact: true }).fill('M31 HDR');
  await button('Save').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('REVISION_CONFLICT');
  await expect.element(page.getByRole('textbox', { name: 'Target', exact: true })).toHaveValue('M31 HDR');
  expect(mutations).toEqual([{
    attributes: { ...asset.attributes, target: 'M31 HDR' },
  }]);
});

test('processed image imports without equipment or capture fields', async () => {
  const checked = vi.fn();
  serve((path, request) => {
    if (path === prefix + '/storage') return Response.json(storage(3));
    if (path === prefix + '/library/direct-imports/preview') {
      checked(JSON.parse(String(request.body)));
      return Response.json({ preview_id: 'preview', file_count: 1, failed: 1, size_bytes: 8, workspaces: [] });
    }
  });
  const { element } = openSidebar();
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Image Result').click();
  selectImportFile(element, new File(['12345678'], 'stack.fit', { lastModified: 1234 }));
  await page.getByRole('textbox', { name: 'Name' }).fill('Stack');
  await expect.element(page.getByRole('heading', { name: 'Equipment and filter' })).not.toBeInTheDocument();
  await button('Import').click();
  await vi.waitFor(() => expect(checked).toHaveBeenCalledWith({
    files: [{ name: 'stack.fit', size_bytes: 8, last_modified_ms: 1234 }], settings_revision: 3,
    catalog: { kind: 'image_result', asset_type: 'image_result', name: 'Stack', notes: null },
  }));
});

test('calibration master is configured during the master frame import', async () => {
  const checked = vi.fn();
  serve((path, request) => {
    if (path === prefix + '/storage') return Response.json(storage(3));
    if (path === prefix + '/storage/native-picker') return Response.json({ status: 'selected', path: 'C:/Photos/dark.fit' });
    if (path === prefix + '/library/direct-imports/preview') {
      checked(JSON.parse(String(request.body)));
      return Response.json({ preview_id: 'preview', file_count: 1, failed: 1, size_bytes: 8, workspaces: [] });
    }
  });
  const { element } = openSidebar();
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Master Frame').click();
  selectImportFile(element, new File(['12345678'], 'dark.fit', { lastModified: 1234 }));
  await selectCaptureCamera('Master purpose');
  await button('Import').click();
  await vi.waitFor(() => expect(checked).toHaveBeenCalledWith(expect.objectContaining({
    catalog: expect.objectContaining({ kind: 'image_result', asset_type: 'master_frame', master_type: 'dark' }),
  })));
});

test('capture editor shows binning directly and keeps sensitivity values', async () => {
  const values: Record<string, string | number> = reactive({ binning: '1', gain: 100, offset: 0 });
  const wrapper = mount(CaptureFields, { props: { modelValue: values }, attachTo: document.body,
    global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => wrapper.unmount());
  await expect.element(page.getByRole('heading', { name: 'Capture Parameters' })).toBeVisible();
  await expect.element(page.getByRole('combobox', { name: 'Binning' })).toBeVisible();
  await page.getByRole('combobox', { name: 'Sensitivity' }).click();
  await page.getByRole('option', { name: 'ISO', exact: true }).click();
  await page.getByRole('spinbutton', { name: 'ISO' }).fill('800');
  await expect.element(page.getByRole('combobox', { name: 'Binning' })).toHaveTextContent('1 × 1');
  await page.getByRole('combobox', { name: 'Binning' }).click();
  await page.getByRole('option', { name: '2 × 2', exact: true }).click();
  expect(values).toMatchObject({ gain: 100, offset: 0, iso: 800, binning: '2' });
  await page.getByRole('combobox', { name: 'Binning' }).click();
  await page.getByRole('option', { name: 'Other', exact: true }).click();
  await page.getByRole('textbox', { name: 'Custom binning' }).fill('2x3');
  expect(values.binning).toBe('2x3');
});

test('catalog editor displays a clear duplicate name error', async () => {
  serve((path, request) => {
    if (path === prefix + '/catalog/image_result/' + asset.id && request.method === 'PATCH')
      return Response.json({ error: { code: 'ASSET_NAME_CONFLICT' } }, { status: 409 });
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogEditor, { attachTo: container, props: {
    endpoint: 'image_result/' + asset.id, group: false,
    record: { id: asset.id, revision: 1, name: 'Master', asset_type: 'master_frame', master_type: 'light', filter_state: 'unknown' },
  }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await page.getByRole('textbox', { name: 'Name' }).fill('Existing');
  await button('Save').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.some(([title]) => /asset name is already in use/i.test(title))).toBe(true);
});

test('asset import displays a clear duplicate name error', async () => {
  serve((path, request) => {
    if (path === prefix + '/storage') return Response.json(storage(3));
    if (path === prefix + '/storage/native-picker') return Response.json({ status: 'selected', path: 'C:/Photos/duplicate.fit' });
    if (path === prefix + '/library/direct-imports/preview' && request.method === 'POST')
      return Response.json({ error: { code: 'ASSET_NAME_CONFLICT' } }, { status: 409 });
    return undefined;
  });
  const { element } = openSidebar();
  vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
  await importAssets();
  await kindButton('Master Frame').click();
  selectImportFile(element, new File(['12345678'], 'duplicate.fit', { lastModified: 1234 }));
  await selectCaptureCamera('Master purpose');
  await button('Import').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.some(([title]) => /asset name is already in use/i.test(title))).toBe(true);
});

test('an existing master frame can be edited into a calibration master', async () => {
  const writes = vi.fn();
  serve((path, request) => {
    if (path.endsWith('/edit-preview')) return Response.json({ keep: [], detach: [] });
    if (path.startsWith(prefix + '/catalog/subframe_collection?')) return empty();
    if (path === prefix + '/catalog/image_result/' + asset.id && request.method === 'PATCH') {
      writes(JSON.parse(String(request.body))); return Response.json({});
    }
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogEditor, { attachTo: container, props: {
    endpoint: 'image_result/' + asset.id, group: false,
    record: { id: asset.id, revision: 1, name: 'Master', asset_type: 'master_frame', master_type: 'unknown', filter_state: 'unknown' },
  }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await page.getByRole('combobox', { name: 'Master purpose' }).click();
  await page.getByRole('option', { name: 'Dark', exact: true }).click();
  await button('Save').click();
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith(expect.objectContaining({ revision: 1, master_type: 'dark' })));
});

test('catalog editor retains a historical camera when renaming a master', async () => {
  let sent: unknown;
  serve((path, request) => {
    if (path.startsWith(prefix + '/catalog/subframe_collection?')) return empty();
    if (path === prefix + '/catalog/calibration_master/' + asset.id && request.method === 'PATCH') {
      sent = JSON.parse(String(request.body)); return Response.json({});
    }
    return undefined;
  });
  const wrapper = mount(CatalogEditor, { attachTo: document.body, props: {
    endpoint: 'calibration_master/' + asset.id, group: false,
    record: { name: 'Master', revision: 1, asset_type: 'master_frame', master_type: 'dark',
      camera_id: 'missing-camera', camera_snapshot: { name: 'Historic camera' },
      filter_state: 'unknown' },
  }, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => wrapper.unmount());
  await page.getByRole('textbox', { name: 'Name' }).fill('Renamed');
  await button('Save').click();
  await vi.waitFor(() => expect(sent).toEqual({ revision: 1, name: 'Renamed' }));
});

test('new projects create folders and reference an imported catalog record', async () => {
  const catalog = prefix + '/catalog';
  const created = { ...project, id: 'new-project', name: 'Moon' };
  const writes = vi.fn();
  let exists = false;
  const folder = { id: 'raw-folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 };
  let folderCreated = false;
  serve((path, request) => {
    if (path === catalog + '/projects' && request.method === 'POST') {
      exists = true;
      return Response.json(created, { status: 201 });
    }
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: exists ? [created] : [], next: null });
    if (path === catalog + '/projects/' + created.id) return Response.json({
      project: created, items: folderCreated ? [folder] : [],
    });
    if (path.startsWith(catalog + '/assets?')) return Response.json({ items: [facet({ id: asset.id, name: asset.name, asset_type: 'subframe_collection' })], next: null });
    if (path === catalog + '/projects/' + created.id + '/folders' || path === catalog + '/projects/' + created.id + '/references') {
      writes(path.split('/').at(-1), JSON.parse(String(request.body)));
      if (path.endsWith('/folders')) folderCreated = true;
      return Response.json(path.endsWith('/folders') ? { items: [folder] } : {}, { status: 201 });
    }
  });
  openSidebar();
  await tab('Projects').click();
  await createProjectAction();
  await page.getByRole('textbox', { name: 'Name', exact: true }).fill('Moon');
  await userEvent.keyboard('{Enter}');
  await projectAction('Moon', 'New folder');
  await page.getByRole('textbox', { name: 'Folder name' }).fill('Raw');
  await userEvent.keyboard('{Enter}');
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith('folders', { paths: ['/Raw'] }));
  await page.getByText('Raw', { exact: true }).click();
  await vi.waitFor(() => expect(document.querySelector('.ap-project-tree .selected')?.textContent).toContain('Raw'));
  await projectAction('Raw', 'Add existing assets');
  await page.getByRole('checkbox', { name: /Andromeda.fit/ }).click();
  await button('Add (1)').click();
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith('references', {
    parent_path: '/Raw', assets: [{ kind: 'subframe_collection', resource_id: asset.id }],
  }));
});

test('changing project while project editing loads does not switch back to the old selection', async () => {
  const other = { ...project, id: 'other-project', name: 'Other project' };
  const target = prefix + '/catalog/projects/' + project.id;
  let resolveRead: ((response: Response) => void) | undefined;
  serve(path => {
    if (path.startsWith(prefix + '/catalog/projects?')) return Response.json({ items: [project, other], next: null });
    if (path === prefix + '/catalog/projects/' + other.id) return Response.json({ project: other, items: [] });
    return undefined;
  });
  const fallback = app.api.fetchApi.getMockImplementation()!;
  app.api.fetchApi.mockImplementation((path: string, request: RequestInit = {}) => {
    if (path !== target) return fallback(path, request);
    return new Promise<Response>(resolve => { resolveRead = resolve; });
  });
  openSidebar();
  await tab('Projects').click();
  await projectAction(project.name, 'Edit project');
  await vi.waitFor(() => expect(resolveRead).toBeDefined());
  await button(other.name).click();
  await vi.waitFor(() => expect(document.querySelector('.ap-project-tree .selected')?.textContent).toContain(other.name));
  resolveRead!(Response.json({ project, items: [] }));
  await new Promise(resolve => setTimeout(resolve, 100));
  expect(page.getByRole('textbox', { name: 'Project name' }).elements()).toHaveLength(0);
  expect(document.querySelector('.ap-project-tree .selected')?.textContent).toContain(other.name);
});

test('changing project while a new folder loads does not open an editor for the old selection', async () => {
  const other = { ...project, id: 'other-project', name: 'Other project' };
  const target = prefix + '/catalog/projects/' + project.id;
  let resolveRead: ((response: Response) => void) | undefined;
  serve(path => {
    if (path.startsWith(prefix + '/catalog/projects?')) return Response.json({ items: [project, other], next: null });
    if (path === prefix + '/catalog/projects/' + other.id) return Response.json({ project: other, items: [] });
    return undefined;
  });
  const fallback = app.api.fetchApi.getMockImplementation()!;
  app.api.fetchApi.mockImplementation((path: string, request: RequestInit = {}) => {
    if (path !== target) return fallback(path, request);
    return new Promise<Response>(resolve => { resolveRead = resolve; });
  });
  openSidebar();
  await tab('Projects').click();
  await projectAction(project.name, 'New folder');
  await vi.waitFor(() => expect(resolveRead).toBeDefined());
  await button(other.name).click();
  await vi.waitFor(() => expect(document.querySelector('.ap-project-tree .selected')?.textContent).toContain(other.name));
  resolveRead!(Response.json({ project, items: [] }));
  await new Promise(resolve => setTimeout(resolve, 100));
  expect(page.getByRole('textbox', { name: 'Folder name' }).elements()).toHaveLength(0);
  await expect.element(button(other.name)).toBeVisible();
});

test('changing project while the asset picker loads does not open it for the new selection', async () => {
  const other = { ...project, id: 'other-project', name: 'Other project' };
  const target = prefix + '/catalog/projects/' + project.id;
  let resolveRead: ((response: Response) => void) | undefined;
  serve(path => {
    if (path.startsWith(prefix + '/catalog/projects?')) return Response.json({ items: [project, other], next: null });
    if (path === prefix + '/catalog/projects/' + other.id) return Response.json({ project: other, items: [] });
    return undefined;
  });
  const fallback = app.api.fetchApi.getMockImplementation()!;
  app.api.fetchApi.mockImplementation((path: string, request: RequestInit = {}) => {
    if (path !== target) return fallback(path, request);
    return new Promise<Response>(resolve => { resolveRead = resolve; });
  });
  openSidebar();
  await tab('Projects').click();
  await projectAction(project.name, 'Add existing assets');
  await vi.waitFor(() => expect(resolveRead).toBeDefined());
  await button(other.name).click();
  await vi.waitFor(() => expect(document.querySelector('.ap-project-tree .selected')?.textContent).toContain(other.name));
  resolveRead!(Response.json({ project, items: [] }));
  await vi.waitFor(() => expect(app.api.fetchApi).toHaveBeenCalledWith(target, expect.anything()));
  await new Promise(resolve => setTimeout(resolve, 100));
  expect(document.querySelector('.ap-project-picker')).toBeNull();
  await expect.element(button(other.name)).toBeVisible();
});

test('a cancelled asset picker read cannot open the picker after a newer refresh', async () => {
  const target = prefix + '/catalog/projects/' + project.id;
  const pending: { resolve: (value: Response) => void; signal: AbortSignal }[] = [];
  let reads = 0;
  serve(path => path.startsWith(prefix + '/catalog/projects?') ? Response.json({ items: [project], next: null }) : undefined);
  const fallback = app.api.fetchApi.getMockImplementation()!;
  app.api.fetchApi.mockImplementation((path: string, request: RequestInit = {}) => {
    if (path !== target) return fallback(path, request);
    if (++reads === 1) return Promise.resolve(Response.json({ project, items: [
      { id: 'folder', name: 'Original', kind: 'folder', parent_id: null, resource_id: null, revision: 1 },
    ] }));
    return new Promise<Response>(resolve => pending.push({ resolve, signal: request.signal as AbortSignal }));
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await expect.element(button('Original')).toBeVisible();
  await projectAction(project.name, 'Add existing assets');
  await vi.waitFor(() => expect(pending).toHaveLength(1));
  app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await vi.waitFor(() => expect(pending).toHaveLength(2));
  expect(pending[0].signal.aborted).toBe(true);
  pending[1].resolve(Response.json({ project, items: [
    { id: 'folder', name: 'Current', kind: 'folder', parent_id: null, resource_id: null, revision: 2 },
  ] }));
  await expect.element(button('Current')).toBeVisible();
  pending[0].resolve(Response.json({ project, items: [] }));
  await new Promise(resolve => setTimeout(resolve, 100));
  expect(document.querySelector('.ap-project-picker')).toBeNull();
  await expect.element(button('Current')).toBeVisible();
});

test('project tree ignores an older refresh that finishes after a newer one', async () => {
  const target = prefix + '/catalog/projects/' + project.id;
  const pending: { resolve: (value: Response) => void; signal: AbortSignal }[] = [];
  let reads = 0;
  serve(path => path.startsWith(prefix + '/catalog/projects?') ? Response.json({ items: [project], next: null }) : undefined);
  const fallback = app.api.fetchApi.getMockImplementation()!;
  app.api.fetchApi.mockImplementation((path: string, request: RequestInit = {}) => {
    if (path !== target) return fallback(path, request);
    reads++;
    if (reads === 1) return Promise.resolve(Response.json({ project, items: [
      { id: 'folder', name: 'Original', kind: 'folder', parent_id: null, resource_id: null, revision: 1 },
    ] }));
    return new Promise<Response>(resolve => pending.push({ resolve, signal: request.signal as AbortSignal }));
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await expect.element(button('Original')).toBeVisible();
  app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await vi.waitFor(() => expect(pending).toHaveLength(1));
  app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await vi.waitFor(() => expect(pending).toHaveLength(2));
  expect(pending[0].signal.aborted).toBe(true);
  pending[1].resolve(Response.json({ project, items: [
    { id: 'folder', name: 'Current', kind: 'folder', parent_id: null, resource_id: null, revision: 2 },
  ] }));
  await expect.element(button('Current')).toBeVisible();
  pending[0].resolve(Response.json({ project, items: [
    { id: 'folder', name: 'Stale', kind: 'folder', parent_id: null, resource_id: null, revision: 1 },
  ] }));
  await new Promise(resolve => setTimeout(resolve, 100));
  await expect.element(button('Current')).toBeVisible();
  expect(page.getByRole('button', { name: 'Stale', exact: true }).elements()).toHaveLength(0);
});

test.each([
  { project },
  { project: { ...project, id: 'different' }, items: [] },
  { project, items: [{ id: 'folder', name: 'Raw', kind: 'folder', parent_id: null, revision: 1 }] },
  { project, items: [
    { id: 'folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 },
    { id: 'folder', name: 'Other', kind: 'folder', parent_id: null, resource_id: null, revision: 1 },
  ] },
])('project tree rejects malformed or mismatched responses', async response => {
  const target = prefix + '/catalog/projects/' + project.id;
  serve(path => {
    if (path.startsWith(prefix + '/catalog/projects?')) return Response.json({ items: [project], next: null });
    if (path === target) return Response.json(response);
    return undefined;
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('schema');
});

test('project tree cancels its pending read when unmounted', async () => {
  const target = prefix + '/catalog/projects/' + project.id;
  let signal: AbortSignal | undefined;
  serve(path => path.startsWith(prefix + '/catalog/projects?') ? Response.json({ items: [project], next: null }) : undefined);
  const fallback = app.api.fetchApi.getMockImplementation()!;
  app.api.fetchApi.mockImplementation((path: string, request: RequestInit = {}) => {
    if (path !== target) return fallback(path, request);
    signal = request.signal as AbortSignal;
    return new Promise<Response>(() => {});
  });
  const element = document.createElement('div'); element.className = 'astrophoto-ui'; document.body.append(element);
  const wrapper = mount(CatalogProjects, { attachTo: element, global: { plugins: [createFrontendI18n()] } });
  let unmounted = false;
  try {
    await button(project.name).click();
    await vi.waitFor(() => expect(signal).toBeDefined());
    wrapper.unmount();
    unmounted = true;
    expect(signal?.aborted).toBe(true);
  } finally {
    if (!unmounted) wrapper.unmount();
    element.remove();
  }
});

test('deleting a project cancels its pending tree refresh', async () => {
  const target = prefix + '/catalog/projects/' + project.id;
  let deleted = false;
  let reads = 0;
  let pending: { resolve: (value: Response) => void; signal: AbortSignal } | undefined;
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(true);
  serve((path, request) => {
    if (path.startsWith(prefix + '/catalog/projects?')) return Response.json({ items: deleted ? [] : [project], next: null });
    if (path === target && request.method === 'DELETE') { deleted = true; return Response.json({ deleted: true }); }
    if (path === target + '?path=%2F&view=impact') return Response.json({ affected_folders: 0, affected_references: 0, impact_token: 'token' });
    return undefined;
  });
  const fallback = app.api.fetchApi.getMockImplementation()!;
  app.api.fetchApi.mockImplementation((path: string, request: RequestInit = {}) => {
    if (path !== target || request.method !== 'GET') return fallback(path, request);
    reads++;
    if (reads === 1) return Promise.resolve(Response.json({ project, items: [] }));
    return new Promise<Response>(resolve => { pending = { resolve, signal: request.signal as AbortSignal }; });
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await vi.waitFor(() => expect(reads).toBe(1));
  app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await vi.waitFor(() => expect(pending).toBeDefined());
  await projectAction(project.name, 'Remove Project');
  await vi.waitFor(() => expect(deleted).toBe(true));
  await vi.waitFor(() => expect(pending?.signal.aborted).toBe(true));
  pending!.resolve(Response.json({ project, items: [] }));
  await expect.element(button(project.name)).not.toBeInTheDocument();
});

test('project picker retains selections across asset filters and submits mixed assets atomically', async () => {
  const catalog = prefix + '/catalog';
  const folder = { id: 'raw-folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 };
  const existing = { id: 'existing', name: 'Final result', kind: 'image_result', asset_type: 'image_result', resource_name: 'Final result', resource_id: 'result', parent_id: null, revision: 1 };
  const picked = vi.fn();
  serve((path, request) => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [folder, existing] });
    if (path.startsWith(catalog + '/assets?')) return Response.json({ items: [
      facet({ id: 'group', name: 'Light frames', asset_type: 'subframe_collection', frame_type: 'light' }),
      facet({ id: 'video', name: 'Moon video', asset_type: 'video' }),
      facet({ id: 'master', name: 'Moon master', asset_type: 'master_frame', master_type: 'light' }),
      facet({ id: 'result', name: 'Final result', asset_type: 'image_result' }),
    ], next: null });
    if (path === catalog + '/projects/' + project.id + '/references' && request.method === 'POST') {
      picked(JSON.parse(String(request.body))); return Response.json({ items: [] }, { status: 201 });
    }
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await button('Raw').click();
  await projectAction('Raw', 'Add existing assets');
  await expect.element(page.getByText('Destination: Andromeda project / Raw')).toBeVisible();
  const closePicker = document.querySelector<HTMLButtonElement>('.ap-project-picker-head button')!;
  expect(closePicker.getAttribute('aria-label')).toBe('Cancel operation');
  closePicker.click();
  await expect.element(button('Raw')).toHaveFocus();
  await projectAction('Raw', 'Add existing assets');
  await expect.element(page.getByRole('checkbox', { name: /Final result/ })).toBeEnabled();
  await page.getByRole('checkbox', { name: /Light frames/ }).click();
  await button('Filters').click();
  await button(/Video\s+1/).click();
  await userEvent.keyboard('{Escape}');
  await page.getByRole('checkbox', { name: /Moon video/ }).click();
  await button('Add (2)').click();
  await vi.waitFor(() => expect(picked).toHaveBeenCalledWith({ parent_path: '/Raw', assets: [
    { kind: 'subframe_collection', resource_id: 'group' }, { kind: 'video', resource_id: 'video' },
  ] }));
});

test('project removal previews impact and confirms before submitting the token', async () => {
  const target = prefix + '/catalog/projects/' + project.id;
  const deleted = vi.fn();
  const preview = vi.fn();
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(true);
  serve((path, request) => {
    if (path.startsWith(prefix + '/catalog/projects?')) return Response.json({ items: [project], next: null });
    if (path === target + '?path=%2F&view=impact') { preview(); return Response.json({ affected_folders: 1, affected_references: 2, impact_token: 'token' }); }
    if (path === target && request.method === 'DELETE') {
      deleted(JSON.parse(String(request.body)));
      return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 });
    }
  });
  openSidebar();
  await tab('Projects').click();
  await projectAction(project.name, 'Remove Project');
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('REVISION_CONFLICT');
  expect(deleted).toHaveBeenCalledExactlyOnceWith({ expected_impact: 'token' });
  expect(preview).toHaveBeenCalledOnce();
  expect(app.extensionManager.dialog.confirm).toHaveBeenCalledOnce();
  await expect.element(button(project.name)).toBeVisible();
});

test('project picker keeps selection and shows a localized missing-record error', async () => {
  const catalog = prefix + '/catalog';
  serve((path, request) => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [] });
    if (path.startsWith(catalog + '/assets?')) return Response.json({ items: [facet({ id: 'group', name: 'Lights', asset_type: 'subframe_collection' })], next: null });
    if (path === catalog + '/projects/' + project.id + '/references' && request.method === 'POST')
      return Response.json({ error: { code: 'LIBRARY_RECORD_NOT_FOUND' } }, { status: 404 });
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await projectAction(project.name, 'Add existing assets');
  await page.getByRole('checkbox', { name: /Lights/ }).click();
  await button('Add (1)').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain('The requested project, folder, or asset is unavailable. Refresh and try again.');
  await expect.element(page.getByRole('checkbox', { name: /Lights/ })).toBeChecked();
  await expect.element(button('Add (1)')).toBeVisible();
});

test('project opens a calibration master through its V1 image result', async () => {
  const catalog = prefix + '/catalog';
  const master = { id: 'master-node', resource_id: 'dark-master', name: 'Dark master', kind: 'image_result',
    asset_type: 'master_frame', resource_name: 'Dark master', parent_id: null, revision: 1 };
  const loaded = vi.fn();
  serve(path => {
    if (path === prefix + '/storage') return Response.json(storage(0));
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [master] });
    if (path === catalog + '/image_result/dark-master') {
      loaded();
      return Response.json({ id: master.resource_id, name: master.name, master_type: 'dark', asset_type: 'master_frame', revision: 1 });
    }
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await projectAction(master.name, 'View details');
  await expect.element(page.getByRole('heading', { name: master.name })).toBeVisible();
  expect(loaded).toHaveBeenCalled();
});

test('asset context menu adds to its parent folder', async () => {
  const catalog = prefix + '/catalog';
  const folder = { id: 'folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 };
  const video = { id: 'video', name: 'Moon video', kind: 'video', asset_type: 'video', resource_name: 'Moon video', parent_id: 'folder', revision: 1, resource_id: 'video-resource' };
  serve(path => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [folder, video] });
  });
  openSidebar();
  await tab('Projects').click();
  await button(project.name).click();
  await button('Raw').click();
  await projectAction('Moon video', 'Add existing assets');
  await expect.element(page.getByText('Destination: Andromeda project / Raw')).toBeVisible();
});

test('project inline creation cancels blank, invalid and duplicate inputs, and saves on blur', async () => {
  const catalog = prefix + '/catalog';
  const writes = vi.fn();
  const folder = { id: 'folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 };
  serve((path, request) => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [folder] });
    if (path.endsWith('/folders')) { writes(JSON.parse(String(request.body))); return Response.json({ items: [{ id: 'new-folder' }] }); }
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  await vi.waitFor(() => expect(wrapper.find('[data-node-row="folder"]').exists()).toBe(true));
  await projectAction(project.name, 'New folder');
  await userEvent.keyboard('{Enter}');
  expect(page.getByRole('textbox', { name: 'Folder name' }).elements()).toHaveLength(0);
  await projectAction(project.name, 'New folder');
  await page.getByRole('textbox', { name: 'Folder name' }).fill('bad/name');
  await userEvent.keyboard('{Enter}');
  await expect.element(page.getByText('Invalid name. Please try again.')).toBeVisible();
  await projectAction(project.name, 'New folder');
  await page.getByRole('textbox', { name: 'Folder name' }).fill('Raw');
  await userEvent.keyboard('{Enter}');
  await expect.element(page.getByText('An item with this name already exists here.')).toBeVisible();
  await projectAction(project.name, 'New folder');
  await page.getByRole('textbox', { name: 'Folder name' }).fill('Unfinished');
  await page.getByRole('combobox', { name: 'Search projects and assets' }).click();
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith({ paths: ['/Unfinished'] }));
  await vi.waitFor(() => expect(page.getByRole('textbox', { name: 'Folder name' }).elements()).toHaveLength(0));
});

test('project tree drag moves references within a project and rejects folder cycles', async () => {
  const catalog = prefix + '/catalog';
  const writes = vi.fn();
  const folder = { id: 'folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 };
  const child = { id: 'child', name: 'Nested', kind: 'folder', parent_id: 'folder', resource_id: null, revision: 1 };
  const video = { id: 'video', name: 'Moon', kind: 'video', asset_type: 'video', resource_name: 'Moon', parent_id: null, revision: 1, resource_id: 'video-resource' };
  serve((path, request) => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [folder, child, video] });
    if (path === catalog + '/projects/' + project.id + '/nodes/video' && request.method === 'PATCH') {
      writes(JSON.parse(String(request.body))); return Response.json({});
    }
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  await vi.waitFor(() => expect(wrapper.find('[data-node-row="folder"]').exists()).toBe(true));
  await button('Raw').click();
  await vi.waitFor(() => expect(wrapper.find('[data-node-row="child"]').exists()).toBe(true));
  await projectAction('Raw', 'Move to');
  await page.getByRole('combobox', { name: 'Move to', exact: true }).click();
  expect(page.getByRole('option').elements().map(option => option.textContent?.trim())).toEqual(['/']);
  await userEvent.keyboard('{Escape}');
  await wrapper.find('.ap-project-actions button').trigger('click');
  const drag = new DataTransfer();
  await wrapper.find('[data-node-row="folder"]').element.closest('li')!.dispatchEvent(new DragEvent('dragstart', { bubbles: true, dataTransfer: drag }));
  await wrapper.find('[data-node-row="child"]').element.closest('li')!.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: drag }));
  expect(writes).not.toHaveBeenCalled();
  await wrapper.find('[data-node-row="video"]').element.closest('li')!.dispatchEvent(new DragEvent('dragstart', { bubbles: true, dataTransfer: drag }));
  expect(wrapper.emitted('sourceDrag')?.at(-1)?.[1]).toBe('video-resource');
  await wrapper.find('[data-node-row="folder"]').element.closest('li')!.dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: drag }));
  await wrapper.find('[data-node-row="folder"]').element.closest('li')!.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: drag }));
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith({ parent_id: 'folder', revision: 1 }));
});

test('a failed refresh after a project rename conflict remains visible', async () => {
  const target = prefix + '/catalog/projects/' + project.id;
  let reads = 0;
  serve((path, request) => {
    if (path.startsWith(prefix + '/catalog/projects?')) return Response.json({ items: [project], next: null });
    if (path === target && request.method === 'PATCH') {
      return Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 });
    }
    if (path === target) {
      if (++reads === 1) return Response.json({ project, items: [] });
      return Response.json({ error: { code: 'STORAGE_UNAVAILABLE' } }, { status: 503 });
    }
    return undefined;
  });
  const container = document.createElement('div'); container.className = 'astrophoto-ui'; document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  await vi.waitFor(() => expect(reads).toBe(1));
  await userEvent.keyboard('{F2}');
  await page.getByRole('textbox', { name: 'Name' }).fill('New name');
  await userEvent.keyboard('{Enter}');
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('STORAGE_UNAVAILABLE');
  await expect.element(page.getByRole('textbox', { name: 'Name' })).toHaveValue('New name');
});

test('project and node renames save on blur and escape cancels', async () => {
  const catalog = prefix + '/catalog';
  const writes = vi.fn();
  const folder = { id: 'folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 };
  const renamedProject = { ...project };
  serve((path, request) => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [renamedProject], next: null });
    if (path === catalog + '/projects/' + project.id && request.method === 'PATCH') {
      const body = JSON.parse(String(request.body)); writes('project', body); renamedProject.name = body.name; return Response.json(renamedProject);
    }
    if (path === catalog + '/projects/' + project.id) return Response.json({ project: renamedProject, items: [folder] });
    if (path === catalog + '/projects/' + project.id + '/nodes/folder' && request.method === 'PATCH') {
      const body = JSON.parse(String(request.body)); writes('folder', body); folder.name = body.name; return Response.json(folder);
    }
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  await button('Raw').click();
  await userEvent.keyboard('{F2}');
  await page.getByRole('textbox', { name: 'Name' }).fill('Raw renamed');
  await page.getByRole('combobox', { name: 'Search projects and assets' }).click();
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith('folder', { name: 'Raw renamed', revision: 1 }));
  await button('Raw renamed').click();
  await userEvent.keyboard('{F2}');
  await page.getByRole('combobox', { name: 'Search projects and assets' }).click();
  expect(writes).toHaveBeenCalledTimes(1);
  await button('Raw renamed').click();
  await userEvent.keyboard('{F2}');
  await page.getByRole('textbox', { name: 'Name' }).fill('bad/name');
  await page.getByRole('combobox', { name: 'Search projects and assets' }).click();
  await expect.element(page.getByText('Invalid name. Please try again.')).toBeVisible();
  expect(writes).toHaveBeenCalledTimes(1);
  await button('Raw renamed').click();
  await userEvent.keyboard('{F2}');
  await page.getByRole('textbox', { name: 'Name' }).fill('Discard');
  await userEvent.keyboard('{Escape}');
  expect(writes).toHaveBeenCalledTimes(1);
  await button(project.name).click();
  await userEvent.keyboard('{F2}');
  await page.getByRole('textbox', { name: 'Name' }).fill('Project renamed');
  await page.getByRole('combobox', { name: 'Search projects and assets' }).click();
  await vi.waitFor(() => expect(writes).toHaveBeenCalledWith('project', { name: 'Project renamed', revision: 1 }));
});

test('project context menu opens without an ellipsis button and supports keyboard dismissal', async () => {
  const catalog = prefix + '/catalog';
  serve(path => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [] });
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  expect(wrapper.find('.ap-project-icon').exists()).toBe(false);
  await userEvent.keyboard('{ContextMenu}');
  await expect.element(page.getByRole('menuitem', { name: 'Rename', exact: true })).toBeVisible();
  await expect.element(page.getByRole('menuitem', { name: 'New folder', exact: true })).toHaveFocus();
  await userEvent.keyboard('{Escape}');
  await expect.element(button(project.name)).toHaveFocus();
  expect(page.getByRole('menu').elements()).toHaveLength(0);
  wrapper.find('[data-project-row]').element.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true }));
  await expect.element(page.getByRole('menuitem', { name: 'Rename', exact: true })).toBeVisible();
});

test('empty project area offers project creation with mouse and keyboard', async () => {
  serve();
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await expect.element(page.getByRole('combobox', { name: 'Search projects and assets' })).toBeVisible();
  expect(wrapper.find('.ap-project-toolbar button').exists()).toBe(false);
  wrapper.element.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 10, clientY: 20 }));
  await expect.element(page.getByRole('menuitem', { name: 'Create project', exact: true })).toBeVisible();
  await page.getByRole('menuitem', { name: 'Create project', exact: true }).click();
  await expect.element(page.getByRole('textbox', { name: 'Name' })).toBeVisible();
  await userEvent.keyboard('{Escape}');
  (wrapper.element as HTMLElement).focus();
  await userEvent.keyboard('{ContextMenu}');
  await expect.element(page.getByRole('menuitem', { name: 'Create project', exact: true })).toHaveFocus();
  await userEvent.keyboard('{Escape}');
  expect(document.activeElement).toBe(wrapper.element);
});

test('project inline creation preserves a valid name and can retry after a service failure', async () => {
  const catalog = prefix + '/catalog';
  let attempts = 0;
  serve((path, request) => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [] });
    if (path.endsWith('/folders') && request.method === 'POST') {
      attempts++;
      return attempts === 1 ? new Response(null, { status: 503 }) : Response.json({ items: [{ id: 'new-folder' }] });
    }
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  await projectAction(project.name, 'New folder');
  await page.getByRole('textbox', { name: 'Folder name' }).fill('Raw');
  await userEvent.keyboard('{Enter}');
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[1]?.action).toBeTruthy();
  await expect.element(page.getByRole('textbox', { name: 'Folder name' })).toHaveValue('Raw');
  await retryNotice();
  await vi.waitFor(() => expect(attempts).toBe(2));
  await vi.waitFor(() => expect(page.getByRole('textbox', { name: 'Folder name' }).elements()).toHaveLength(0));
});

test('project tree supports keyboard navigation and retains ancestors in search', async () => {
  const catalog = prefix + '/catalog';
  const folder = { id: 'folder', name: 'Raw', kind: 'folder', parent_id: null, resource_id: null, revision: 1 };
  const video = { id: 'video', name: 'Moon video', kind: 'video', asset_type: 'video', resource_name: 'Moon video', parent_id: 'folder', revision: 1, resource_id: 'video-resource' };
  serve(path => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [folder, video] });
    return undefined;
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  await vi.waitFor(() => expect(wrapper.find('[data-node-row="folder"]').exists()).toBe(true));
  await userEvent.keyboard('{ArrowDown}');
  await expect.element(button('Raw')).toHaveFocus();
  await userEvent.keyboard('{ArrowRight}');
  await expect.element(button('Moon video')).toBeVisible();
  await userEvent.keyboard('{F2}');
  await expect.element(page.getByRole('textbox', { name: 'Name', exact: true })).toHaveFocus();
  await userEvent.keyboard('{Escape}');
  const searchInput = page.getByRole('combobox', { name: 'Search projects and assets' }).element() as HTMLInputElement;
  searchInput.dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true }));
  searchInput.value = 'pinyin';
  searchInput.dispatchEvent(new InputEvent('input', { bubbles: true, isComposing: true }));
  await new Promise(resolve => setTimeout(resolve, 200));
  expect(button('Raw').elements()).toHaveLength(1);
  searchInput.value = 'Moon';
  searchInput.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true, data: 'Moon' }));
  await expect.element(button('Raw')).toBeVisible();
  await expect.element(button('Moon video')).toBeVisible();
  await expect.element(page.getByRole('combobox', { name: 'Search projects and assets' })).toHaveValue('Moon');
  await page.getByRole('combobox', { name: 'Search projects and assets' }).fill('No such item');
  await expect.element(page.getByText('No matching items.')).toBeVisible();
});

test.each(['{ArrowUp}', '{Shift>}{Tab}{/Shift}'])('keyboard navigation reveals the project row above the sticky search boundary (%s)', async keys => {
  const projects = Array.from({ length: 32 }, (_, index) => ({ ...project, id: String(index), name: `Project ${index}` }));
  serve(path => path.startsWith(prefix + '/catalog/projects?')
    ? Response.json({ items: projects, next: null })
    : undefined);
  const { element } = openSidebar(245);
  await tab('Projects').click();
  const previous = button(projects[10].name);
  const current = button(projects[11].name);
  await expect.element(current).toBeInTheDocument();
  const scrollView = element.querySelector<HTMLElement>('#ap-asset-panel-projects')!;
  scrollView.style.maxHeight = '180px';
  const toolbar = element.querySelector<HTMLElement>('.ap-project-toolbar')!;
  const previousBounds = previous.element().getBoundingClientRect();
  scrollView.scrollTop = previousBounds.top - toolbar.getBoundingClientRect().bottom + previousBounds.height / 2;
  expect(previous.element().getBoundingClientRect().top).toBeLessThan(toolbar.getBoundingClientRect().bottom);
  expect(current.element().getBoundingClientRect().top).toBeGreaterThan(toolbar.getBoundingClientRect().bottom);
  (current.element() as HTMLElement).focus({ preventScroll: true });
  await userEvent.keyboard(keys);
  await expect.element(previous).toHaveFocus();
  expect(previous.element().getBoundingClientRect().top).toBeGreaterThanOrEqual(toolbar.getBoundingClientRect().bottom - 1);
});

test('host notification adapter uses the current toast API and forwards description options', async () => {
  const { notifyHost, dismissNotification } = await import('../../src/host/notify');
  const modern = { success: vi.fn().mockReturnValue(7), error: vi.fn(), dismiss: vi.fn() };
  Object.assign(app.extensionManager, { toast: modern });
  cleanups.push(() => { Reflect.deleteProperty(app.extensionManager, 'toast'); });
  const id = notifyHost('success', 'Saved', { description: 'Your changes are stored.', duration: 9000 });
  expect(id).toBe(7);
  expect(modern.success).toHaveBeenCalledWith('Saved', expect.objectContaining({
    duration: 9000, closable: true, description: 'Your changes are stored.',
  }));
  dismissNotification(7);
  expect(modern.dismiss).toHaveBeenCalledWith(7);
});

test('project subframe groups expand in place, retry a page, and expose read-only file facts', async () => {
  let scrollIntoPage: (() => void) | undefined;
  vi.stubGlobal('IntersectionObserver', class {
    constructor(callback: IntersectionObserverCallback) {
      scrollIntoPage = () => callback([{ isIntersecting: true } as IntersectionObserverEntry], this as unknown as IntersectionObserver);
    }
    observe() {}
    disconnect() {}
  });
  cleanups.push(() => vi.unstubAllGlobals());
  const catalog = prefix + '/catalog';
  const group = { id: 'project-group', name: 'Bias alias', kind: 'subframe_collection', parent_id: null,
    revision: 1, resource_id: 'group-resource', resource_name: 'Bias', asset_type: 'subframe_collection' };
  const first = { id: asset.id, file_name: 'Bias_0001.fit', size_bytes: 55, file_path: 'D:/raw/Bias_0001.fit' };
  const second = { ...first, id: 'second', file_name: 'Bias_0002.fit' };
  let loads = 0;
  let secondPageAttempts = 0;
  serve(path => {
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [project], next: null });
    if (path === catalog + '/projects/' + project.id) return Response.json({ project, items: [group] });
    if (path.startsWith(catalog + '/subframe_collection/group-resource/files?')) {
      loads += 1;
      if (path.includes('after=')) {
        if (secondPageAttempts++ === 0) return Response.json({ error: { code: 'network' } }, { status: 503 });
        return Response.json({ items: [second], next: null, total: 2 });
      }
      return Response.json({ items: [first], next: first.id, total: 2 });
    }
  });
  const container = document.createElement('div'); document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); container.remove(); });
  await button(project.name).click();
  await expect.element(button(group.name)).toHaveAttribute('aria-expanded', 'false');
  expect(loads).toBe(0);
  await button(group.name).click();
  await expect.element(button(first.file_name)).toBeVisible();
  const groupTransfer = new DataTransfer();
  wrapper.find('[data-node-row="project-group"]').element.closest('li')!.dispatchEvent(
    new DragEvent('dragstart', { bubbles: true, dataTransfer: groupTransfer }));
  expect(wrapper.emitted('sourceDrag')?.at(-1)?.slice(1)).toEqual(['group-resource', true]);
  wrapper.find('[data-node-row="project-group"]').element.closest('li')!.dispatchEvent(
    new DragEvent('dragend', { bubbles: true, dataTransfer: groupTransfer }));
  const frameTransfer = new DataTransfer();
  const frameButton = button(first.file_name).elements()[0];
  expect(frameButton.getAttribute('draggable')).toBe('true');
  frameButton.dispatchEvent(new DragEvent('dragstart', { bubbles: true, dataTransfer: frameTransfer }));
  expect(wrapper.emitted('sourceDrag')?.at(-1)?.slice(1)).toEqual([first.id, false]);
  frameButton.dispatchEvent(new DragEvent('dragend', { bubbles: true, dataTransfer: frameTransfer }));
  expect(wrapper.emitted('sourceDragEnd')).toHaveLength(2);
  await vi.waitFor(() => expect(scrollIntoPage).toBeDefined());
  scrollIntoPage?.();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[1]?.action).toBeTruthy();
  await retryNotice();
  await expect.element(button(second.file_name)).toBeVisible();
  await expect.element(page.getByText('Subframe Group · 2 frames', { exact: true })).toBeVisible();
  await button(first.file_name).click();
  await expect.element(page.getByText(first.file_path)).toBeVisible();
  await expect.element(page.getByText('Online', { exact: true })).toBeVisible();
  await userEvent.keyboard('{ArrowLeft}');
  await expect.element(button(group.name)).toHaveFocus();
  await userEvent.keyboard('{ArrowLeft}');
  await expect.element(button(group.name)).toHaveAttribute('aria-expanded', 'false');
  expect(wrapper.find('[data-project-frames]').exists()).toBe(false);
  await button(group.name).dblClick();
  await expect.element(page.getByRole('textbox', { name: 'Name', exact: true })).toHaveValue(group.name);
});


test('detailed library errors notify the host and retain their retry control', async () => {
  const { default: LibraryError } = await import('../../src/features/assets/LibraryError.vue');
  const { ApiError } = await import('../../src/api/client');
  const toast = { error: vi.fn() };
  Object.assign(app.extensionManager, { toast });
  const element = document.createElement('div');
  document.body.append(element);
  const retry = vi.fn();
  const wrapper = mount(LibraryError, { attachTo: element, props: { error: new ApiError('network'), retry },
    global: { plugins: [createFrontendI18n()] } });
  cleanups.push(() => { wrapper.unmount(); element.remove(); Reflect.deleteProperty(app.extensionManager, 'toast'); });
  expect(toast.error).toHaveBeenCalledTimes(1);
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  await retryNotice();
  expect(retry).toHaveBeenCalledTimes(1);
});

test('the page keeps 100 selected files and an edited name across sidebar destruction',async()=>{
  serve(path=>path===prefix+'/storage'?Response.json(storage(3)):undefined);
  const panel=openSidebar();
  vi.spyOn(HTMLInputElement.prototype,'click').mockImplementation(()=>{});
  await importAssets();
  await kindButton('Subframe Group').click();
  const input=panel.element.querySelector<HTMLInputElement>('input[webkitdirectory]')!;
  const files=new DataTransfer();
  for(let i=0;i<100;i++){
    const file=new File([String(i)],'Light_'+i+'.fit');
    Object.defineProperty(file,'webkitRelativePath',{value:'Test/'+file.name});
    files.items.add(file);
  }
  input.files=files.files;
  input.dispatchEvent(new Event('change',{bubbles:true}));
  await page.getByRole('textbox',{name:'Name'}).fill('NGC 7000');
  panel.wrapper.unmount();
  panel.element.remove();
  const reopened=openSidebar();
  await expect.element(button('100 frames')).toBeVisible();
  expect(reopened.element.querySelector('input[webkitdirectory]')).toBe(input);
  await expect.element(page.getByRole('textbox',{name:'Name'})).toHaveValue('NGC 7000');
});
