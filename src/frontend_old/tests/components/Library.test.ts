import { mount } from '@vue/test-utils';
import { beforeEach, expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { fetchEquipment, type Device, type Draft, type Train } from '../../src/features/equipment/api';
import { DetailAccordion } from '../../src/shared/DetailAccordion';
import { RecordRows } from '../../src/shared/RecordRows';
import type { EquipmentSession } from '../../src/features/equipment/pages/EquipmentPage';
import { EquipmentForm, emptyDevice } from '../../src/features/equipment/pages/EquipmentForm';
import { Sidebar } from '../../src/features/sidebar/Sidebar';
import { createFrontendI18n } from '../../src/i18n';
import { ComfySingleSelect } from '../../src/shared/ComfySingleSelect';
import '../../src/styles/theme.css';
import { h } from 'vue';
import { app } from '../host';
import { status as readyStatus } from '../host/fixtures';

const base = '/astrophoto/v1';
const cameraId = '11111111-1111-4111-8111-111111111111';
const trainId = '22222222-2222-4222-8222-222222222222';
const opticsId = '33333333-3333-4333-8333-333333333333';
const camera: Device = {
  id: cameraId, equipment_type: 'camera', name: 'Observatory camera',
  product_name: 'Camera product', notes: null, row_version: 1, usage_summary: [],
};
const train: Train = {
  id: trainId, name: 'Wide field', notes: null, row_version: 3, components: [],
  camera_id: null, primary_optics_id: null, accessory_id: null, filter_ids: [], other_ids: [],
  summary: { camera: null, primary_optics: null, accessories: [], filters: [], others: [] },
};
const status = {
  ...readyStatus,
  capabilities: {
    equipment: { available: true, reason: null }, optical_trains: { available: true, reason: null },
  },
};

function json(value: object, responseStatus = 200) {
  return Response.json(value, { status: responseStatus });
}

function list<T>(items: T[] = []) {
  return json({ items, next: null, total: items.length });
}

type Handler = (route: string, request: RequestInit) => Response | Promise<Response> | undefined;
function serve(override?: Handler) {
  app.api.fetchApi.mockImplementation(async (path: string, options: RequestInit = {}) => {
    const response = override?.(path, options);
    if (response) return response;
    if (path === `${base}/status`) return json(status);
    if (path === `${base}/storage/lifecycle`) return json({ status: 'ready', lifecycle_status: 'ready',
      step: null, error: null, data_root: { path: 'C:/test' }, notices: [] });
    if (path === '/object_info') return json({});
    if (path.startsWith(`${base}/equipment?`) || path.startsWith(`${base}/optical-trains?`)) return list();
    return json({ error: { code: 'UNAUTHORIZED_STORAGE_OPERATION' } }, 403);
  });
}

test('equipment detail does not treat missing usage as empty', async () => {
  const { usage_summary: _usage, ...incomplete } = camera;
  serve(route => route.endsWith(cameraId) ? json(incomplete) : undefined);
  await expect(fetchEquipment(cameraId, new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});

test('equipment conflict preserves the draft until explicit reload of all fields', async () => {
  let current = camera;
  serve((path, options) => {
    if (path.startsWith(base + '/equipment?')) return list([current]);
    if (path !== base + '/equipment/' + cameraId) return;
    if (options.method === 'PATCH') {
      current = { ...camera, name: 'From another edit', product_name: 'Updated model', row_version: 2 };
      return json({ error: { code: 'REVISION_CONFLICT' } }, 409);
    }
    return json(current);
  });
  mountSidebar();
  await enterEquipment();
  await button(/^Observatory camera/).click();
  await button('Edit').click();
  await nameField().fill('Local draft');
  await button('Save').click();
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  await button('Reload saved data').click();
  await vi.waitFor(() => expect(app.extensionManager.dialog.confirm).toHaveBeenCalledTimes(1));
  await expect.element(nameField()).toHaveValue('Local draft');
  await button('Reload saved data').click();
  await expect.element(nameField()).toHaveValue('From another edit');
  await expect.element(page.getByRole('textbox', { name: /^Product model/ })).toHaveValue('Updated model');
});

test('device edits retain the instance name and use only changed fields and the original version', async () => {
  let current = { ...camera };
  const writes: unknown[] = [];
  serve((path, options) => {
    if (path.startsWith(base + '/equipment?')) return list([current]);
    if (path !== base + '/equipment/' + cameraId) return;
    if (options.method === 'PATCH') {
      const changes = JSON.parse(String(options.body));
      writes.push(changes);
      current = { ...current, ...changes, row_version: 2 };
    }
    return json(current);
  });
  mountSidebar({}, 280);
  await enterEquipment();
  await button(/^Observatory camera/).click();
  await button('Edit').click();
  await page.getByRole('textbox', { name: /^Product model/ }).fill('New model');
  await expect.element(nameField()).toHaveValue(camera.name);
  await button('Save').click();
  await expect.element(heading(camera.name)).toBeVisible();
  expect(writes).toEqual([{ product_name: 'New model', expected_version: 1 }]);
});

test('used group changing its camera only creates a new group', async () => {
  const writes: string[] = [];
  const copy = { ...train, id: opticsId, name: 'Separate', camera_id: cameraId, components: [camera],
    summary: { ...train.summary, camera: camera.name } };
  serve((path, options) => {
    if (path.startsWith(base + '/equipment?')) return list([camera]);
    if (path.startsWith(base + '/optical-trains?')) return list([train]);
    if (path.endsWith('/' + opticsId)) return json(copy);
    if (options.method === 'PATCH' || options.method === 'POST') {
      writes.push(options.method);
      expect(JSON.parse(String(options.body))).toMatchObject({ name: copy.name, camera_id: cameraId });
      return json(copy, 201);
    }
    if (path.endsWith('/' + trainId)) return json({ ...train, has_capture_references: true });
  });
  mountSidebar();
  await enterEquipment();
  await tab('Equipment Groups').click();
  await button(/^Wide field/).click();
  await button('Edit equipment group').click();
  await page.getByRole('combobox', { name: 'Imaging camera', exact: true }).click();
  await page.getByRole('option', { name: camera.name, exact: true }).click();
  await expect.element(button('Save as new group')).toBeDisabled();
  await nameField().fill(copy.name);
  await button('Save as new group').click();
  await expect.element(heading(copy.name)).toBeVisible();
  expect(writes).toEqual(['POST']);
});

function mountSidebar(equipmentSession: EquipmentSession = {}, width = 480) {
  const element = document.createElement('div');
  element.className = 'astrophoto-ui';
  Object.assign(element.style, { width: `${width}px`, height: '700px' });
  document.body.append(element);
  const i18n = createFrontendI18n();
  const wrapper = mount(Sidebar, { attachTo: element, props: { equipmentSession, bundles: [] }, global: { plugins: [i18n] } });
  return { wrapper, i18n };
}

const tab = (name: string) => page.getByRole('tab', { name, exact: true });
const button = (name: string | RegExp) => page.getByRole('button', { name, exact: true });
const heading = (name: string) => page.getByRole('heading', { name, exact: true });
const nameField = () => page.getByRole('textbox', { name: /^(Equipment name|Name)/ });
const exactText = (value: string) => page.getByText(value, { exact: true });

async function enterEquipment() {
  await tab('Settings').click();
  await exactText('Equipment').click();
  await expect.element(tab('My Equipment')).toBeVisible();
}

async function addCamera() {
  await button('Add equipment').click();
  await button(/^Camera Imaging/).click();
  await page.getByRole('textbox', { name: /^Product model/ }).fill(camera.product_name);
  await nameField().fill(camera.name);
}

beforeEach(() => {
  serve();
  app.extensionManager.dialog.confirm.mockReset().mockResolvedValue(true);
});

test('04-A/B: equipment loads lazily and a field rejection preserves input before successful creation', async ({ onTestFinished }) => {
  const warn = vi.spyOn(console, 'warn');
  onTestFinished(() => warn.mockRestore());
  const submissions: Record<string, unknown>[] = [];
  const save = Promise.withResolvers<Response>();
  serve((path, options) => {
    if (path === `${base}/equipment` && options.method === 'POST') {
      submissions.push(JSON.parse(String(options.body)));
      if (submissions.length === 1) return json({ error: { code: 'EQUIPMENT_VALIDATION_FAILED',
        details: { fields: { name: 'invalid_value' } } }, request_id: 'validation-id' }, 422);
      return save.promise;
    }
    if (path === `${base}/equipment/${cameraId}`) return json(camera);
  });
  mountSidebar();
  await expect.element(tab('Assets')).toHaveAttribute('aria-selected', 'true');
  expect(app.api.fetchApi.mock.calls.some(([path]) => path.startsWith(`${base}/equipment`))).toBe(false);
  await enterEquipment();
  await expect.element(page.getByText(/No equipment yet/)).toBeVisible();
  await addCamera();
  await expect.element(page.getByRole('textbox', { name: /^Product model/ })).toBeVisible();
  await button('Save').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.some(([, notice]) => Boolean(notice.action))).toBe(true);
  expect(app.extensionManager.toast.error).toHaveBeenCalledWith('Check the highlighted equipment or equipment group fields.', expect.anything());
  expect(warn.mock.calls.flat()).not.toContainEqual(expect.stringContaining('EQUIPMENT_VALIDATION_FAILED'));
  await expect.element(nameField()).toHaveValue(camera.name);
  await expect.element(nameField()).toHaveAttribute('aria-invalid', 'true');
  await button('Save').click();
  await expect.element(button('Saving…')).toBeDisabled();
  await tab('Nodes').click();
  await expect.element(tab('Settings')).toHaveAttribute('aria-selected', 'true');
  expect(app.extensionManager.dialog.confirm).not.toHaveBeenCalled();
  save.resolve(json(camera, 201));
  await expect.element(heading(camera.name)).toBeVisible();
  await expect.element(heading('Basic information')).toBeVisible();
  await expect.element(page.getByText('Product model', { exact: true })).toBeVisible();
  expect(submissions).toEqual([expect.objectContaining({ name: camera.name, equipment_type: 'camera' }), expect.objectContaining({ name: camera.name, equipment_type: 'camera' })]);
});

test('04-B: navigation cancellation retains the form, host remount restores it, and confirmed navigation discards it', async () => {
  const session: EquipmentSession = {};
  const original = mountSidebar(session);
  await enterEquipment();
  await addCamera();
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(false);
  await tab('Settings').click();
  expect(app.extensionManager.dialog.confirm).toHaveBeenCalledOnce();
  await expect.element(tab('Settings')).toHaveAttribute('aria-selected', 'true');
  await expect.element(nameField()).toHaveValue(camera.name);
  original.wrapper.unmount();

  const reopened = mountSidebar(session);
  await expect.element(page.getByText(/Unsaved edits recovered/)).toBeVisible();
  reopened.i18n.global.locale.value = 'zh';
  await expect.element(page.getByRole('textbox', { name: /^设备名称/ })).toHaveValue(camera.name);
  reopened.i18n.global.locale.value = 'en';
  await tab('Settings').click();
  await expect.element(button(/^Equipment/)).toBeVisible();
  await expect.element(nameField()).not.toBeInTheDocument();
  expect(session.current).toBeUndefined();
});

test.each([true, false])('04-C: equipment deletion confirms its impact (referenced: %s)', async referenced => {
  const device = { ...camera, usage_summary: referenced ? [{ train_id: trainId, name: train.name }] : [] };
  const deletions: unknown[] = [];
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(true);
  serve((path, options) => {
    if (path === `${base}/equipment/${cameraId}/deletion-impact`) return json({ token: 'token', references: { trains: device.usage_summary, assets: [], attributes: [], presets: [] } });
    if (path.startsWith(`${base}/equipment?`)) return list(deletions.length ? [] : [device]);
    if (path === `${base}/equipment/${cameraId}`) {
      if (options.method !== 'DELETE') return json(device);
      deletions.push(JSON.parse(String(options.body)));
      return new Response(null, { status: 204 });
    }
  });
  mountSidebar();
  await enterEquipment();
  await button(/^Observatory camera/).click();
  await expect.element(heading(camera.name)).toBeVisible();
  await button('Delete permanently').click();
  expect(app.extensionManager.toast.success).toHaveBeenCalledWith('Equipment deleted.', expect.anything());
  expect(app.extensionManager.dialog.confirm).toHaveBeenCalledOnce();
  expect(deletions).toEqual([{ token: 'token' }]);
});

test('04-B/C: train deletion confirms its impact', async () => {
  const current = { ...train };
  const deleteBodies: unknown[] = [];
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(true);
  serve((path, options) => {
    if (path.startsWith(`${base}/optical-trains?`)) return list(deleteBodies.length ? [] : [current]);
    if (path === `${base}/optical-trains/${trainId}/deletion-impact`) return json({ token: 'token', references: { trains: [], assets: [], attributes: [], presets: [] } });
    if (path !== `${base}/optical-trains/${trainId}`) return;
    if (options.method !== 'DELETE') return json(current);
    deleteBodies.push(JSON.parse(String(options.body)));
    return new Response(null, { status: 204 });
  });
  mountSidebar();
  await enterEquipment();
  await tab('Equipment Groups').click();
  await button(/^Wide field/).click();
  await expect.element(heading('Current configuration')).toBeVisible();
  const remove = button('Delete permanently');
  await expect.element(remove).toBeVisible();
  const actions = remove.element().parentElement!;
  expect(Array.from(actions.querySelectorAll('button'), entry => entry.textContent)).toEqual(['Edit equipment group', 'Delete permanently']);
  await remove.click();
  await expect.element(button('Create equipment group')).toBeVisible();
  await expect.element(button(/^Wide field/)).not.toBeInTheDocument();
  expect(deleteBodies).toEqual([{ token: 'token' }]);
  expect(app.extensionManager.dialog.confirm).toHaveBeenCalledOnce();
});

test('04-A: device and train filters remain independent and the tabs support manual keyboard activation', async () => {
  const requested = (route: string, parameters: Record<string, string>) => app.api.fetchApi.mock.calls.some(([path]) => {
    if (!path.startsWith(`${base}/${route}?`)) return false;
    const query = new URLSearchParams(path.split('?')[1]);
    return Object.entries(parameters).every(([key, value]) => query.get(key) === value);
  });
  mountSidebar();
  await enterEquipment();
  const devices = tab('My Equipment');
  const trains = tab('Equipment Groups');
  await devices.click();
  await expect.element(page.getByRole('heading', { name: /My Equipment/i })).not.toBeInTheDocument();
  await userEvent.keyboard('{ArrowRight}');
  await expect.element(trains).toHaveFocus();
  await expect.element(devices).toHaveAttribute('aria-selected', 'true');

  const filter = button('Filter records');
  const choices = page.getByRole('menu', { name: 'Filter records' });
  const deviceSearch = page.getByLabelText('Search by equipment name or product model');
  await filter.click();
  await choices.getByText('Camera', { exact: true }).click();
  await expect.poll(() => requested('equipment', { type: 'camera' })).toBe(true);
  await userEvent.keyboard('{Escape}');
  await expect.element(filter).toHaveFocus();
  await deviceSearch.fill('camera model');
  await expect.poll(() => requested('equipment', { type: 'camera', q: 'camera model' })).toBe(true);

  await trains.click();
  await expect.element(page.getByRole('heading', { name: /Equipment Groups/i })).not.toBeInTheDocument();
  const trainSearch = page.getByLabelText('Search group or equipment');
  await trainSearch.fill('wide field');
  await expect.poll(() => requested('optical-trains', { q: 'wide field' })).toBe(true);
  await devices.click();
  await expect.element(deviceSearch).toHaveValue('camera model');
  await button('Clear search and filters').click();
  await expect.element(deviceSearch).toHaveValue('');
  await expect.element(page.getByText(/No equipment yet/)).toBeVisible();
});

test('04-A/C: real Reka options support keyboard selection and Escape in a narrow sidebar, then save a train with quick-added optics', async () => {
  const optics: Device = { ...camera, equipment_type: 'primary_optics', name: 'Quick telescope', id: opticsId };
  const filter: Device = { ...camera, equipment_type: 'filter', name: 'Urban filter', id: '55555555-5555-4555-8555-555555555555' };
  const other: Device = { ...camera, equipment_type: 'other', name: 'Guide scope', id: '66666666-6666-4666-8666-666666666666' };
  const accessory: Device = { ...camera, equipment_type: 'optical_accessory', name: 'Reducer', id: '77777777-7777-4777-8777-777777777777' };
  let savedTrain = train;
  let quickAdded = false;
  let savedDraft: Draft | undefined;
  serve((path, options) => {
    if (path.startsWith(`${base}/equipment?`)) return list(quickAdded ? [camera, optics, filter, other, accessory] : [camera, filter, other, accessory]);
    if (path === `${base}/equipment` && options.method === 'POST') {
      expect(JSON.parse(String(options.body))).toMatchObject({ name: optics.name, equipment_type: 'primary_optics' });
      quickAdded = true;
      return json(optics, 201);
    }
    if (path === `${base}/optical-trains` && options.method === 'POST') {
      const draft = JSON.parse(String(options.body)) as Draft;
      savedDraft = draft;
      savedTrain = { ...train, ...draft, components: [camera, optics, filter, other, accessory] };
      return json(savedTrain, 201);
    }
    if (path === `${base}/optical-trains/${trainId}`) return json(savedTrain);
  });
  mountSidebar({}, 280);
  await enterEquipment();
  await tab('Equipment Groups').click();
  await button('Create equipment group').click();
  await nameField().fill(train.name);
  const picker = page.getByRole('combobox', { name: 'Imaging camera', exact: true });
  await expect.element(picker).toHaveTextContent('Select equipment');
  (picker.element() as HTMLElement).focus();
  await userEvent.keyboard('{ArrowDown}');
  const options = page.getByRole('listbox');
  const emptyOption = options.getByRole('option', { name: 'Select equipment', exact: true });
  const cameraOption = options.getByRole('option', { name: camera.name, exact: true });
  await expect.element(options).toBeVisible();
  // Reka focuses the current option after the portalled list has been positioned.
  await expect.element(emptyOption).toHaveFocus();
  expect(options.element().closest('.astrophoto-ui')).toBeNull();
  await userEvent.keyboard('{Escape}');
  await expect.element(picker).toHaveFocus();
  await userEvent.keyboard('{ArrowDown}');
  await expect.element(emptyOption).toHaveFocus();
  await userEvent.keyboard('{End}');
  await expect.element(cameraOption).toHaveFocus();
  await userEvent.keyboard('{Enter}');
  await expect.element(picker).toHaveTextContent(camera.name);

  await button('Add Telescope / lens').click();
  await page.getByRole('textbox', { name: /^Product model/ }).fill(optics.product_name);
  await nameField().fill(optics.name);
  await button('Save').click();
  await expect.element(nameField()).toHaveValue(train.name);
  await expect.element(page.getByRole('combobox', { name: 'Primary optics', exact: true })).toHaveTextContent(optics.name);
  const accessoryPicker = page.getByRole('combobox', { name: 'Optical accessory', exact: true });
  await accessoryPicker.click();
  await page.getByRole('option', { name: accessory.name, exact: true }).click();
  await expect.element(accessoryPicker).toHaveTextContent(accessory.name);
  const filters = page.getByLabelText('Available filters', { exact: true });
  await filters.click();
  await page.getByRole('option', { name: filter.name, exact: true }).click();
  await userEvent.keyboard('{Escape}');
  await expect.element(filters.getByText(filter.name, { exact: true })).toBeVisible();
  const others = page.getByLabelText('Other equipment', { exact: true });
  await others.click();
  await page.getByRole('option', { name: other.name, exact: true }).click();
  await userEvent.keyboard('{Escape}');
  await expect.element(others.getByText(other.name, { exact: true })).toBeVisible();
  await expect.element(button('Publish revision')).not.toBeInTheDocument();
  await button('Save').click();
  await expect.element(heading(train.name)).toBeVisible();
  expect(savedDraft).toMatchObject({ name: train.name, camera_id: cameraId, primary_optics_id: opticsId,
    accessory_id: accessory.id, filter_ids: [filter.id], other_ids: [other.id] });
});

test('04-A: generic record rows and detail folding also work with a non-device record', async () => {
  const rows = [{ key: 'source-1', title: 'First light' }];
  const Root = { render: () => h(DetailAccordion, { title: 'Details', count: '1', initiallyOpen: true }, {
    default: () => RecordRows({ records: rows, recordKey: row => row.key,
      renderRecord: row => h('div', row.title), renderEmpty: () => h('p', 'No records') }),
  }) };
  mount(Root, { attachTo: document.body });
  const trigger = button(/^Details/);
  const record = exactText('First light');
  await expect.element(trigger).toHaveAttribute('aria-expanded', 'true');
  await expect.element(record).toBeVisible();
  await trigger.click();
  await expect.element(trigger).toHaveAttribute('aria-expanded', 'false');
  await expect.element(record).not.toBeVisible();
});

test('04-C: disabled choices remain unavailable and the empty selection survives a keyboard round trip', async () => {
  const options = [{ value: '', label: 'Unset' }, { value: 'disabled', label: 'Unavailable', disabled: true },
    { value: 'active', label: 'Available' }];
  const selections: string[] = [];
  const control = mount(ComfySingleSelect, { attachTo: document.body, props: {
    id: 'asset-picker-test', label: 'Record source', value: '', options,
    onChange: value => { selections.push(value); void control.setProps({ value }); },
  } });
  const picker = page.getByRole('combobox', { name: 'Record source', exact: true });
  const emptyOption = page.getByRole('option', { name: 'Unset', exact: true });
  const activeOption = page.getByRole('option', { name: 'Available', exact: true });
  await expect.element(picker).toHaveTextContent('Unset');
  (picker.element() as HTMLElement).focus();
  await userEvent.keyboard('{ArrowDown}');
  await expect.element(page.getByRole('option', { name: 'Unavailable', exact: true })).toHaveAttribute('aria-disabled', 'true');
  await expect.element(emptyOption).toHaveFocus();
  await userEvent.keyboard('{ArrowDown}');
  await expect.element(activeOption).toHaveFocus();
  await userEvent.keyboard('{Enter}');
  await expect.element(picker).toHaveTextContent('Available');
  await expect.element(picker).toHaveFocus();
  await userEvent.keyboard('{ArrowDown}');
  await expect.element(activeOption).toHaveFocus();
  await userEvent.keyboard('{Home}');
  await expect.element(emptyOption).toHaveFocus();
  await userEvent.keyboard('{Enter}');
  await expect.element(picker).toHaveTextContent('Unset');
  expect(selections).toEqual(['active', '']);
});


test.each(['camera', 'primary_optics', 'optical_accessory', 'filter', 'other'] as const)(
  'equipment form exposes the same fields for %s', async kind => {
    const element = document.createElement('div');
    element.className = 'astrophoto-ui';
    document.body.append(element);
    const wrapper = mount(EquipmentForm, { attachTo: element, props: {
      kind, original: null, input: { ...emptyDevice }, change: vi.fn(), saved: vi.fn(),
      back: vi.fn(), reload: vi.fn(),
    }, global: { plugins: [createFrontendI18n()] } });
    await expect.element(page.getByRole('textbox', { name: /^Product model/ })).toBeVisible();
    await expect.element(nameField()).toBeVisible();
    await expect.element(page.getByLabelText('Notes', { exact: true })).toBeVisible();
    wrapper.unmount();
    element.remove();
  },
);
