import { mount } from '@vue/test-utils';
import { defineComponent, h } from 'vue';
import { expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { getPreviewSettings } from '../../src/node_components/preview/settings';
import { fetchOperations, fetchStorage, isPartialReceipt, type Storage } from '../../src/api/storage';
import StoragePage from '../../src/features/storage/StoragePage.vue';
import { createFrontendI18n } from '../../src/i18n';
import { useResource } from '../../src/shared/useResource';
import { app } from '../host';

const api = '/astrophoto/v1';
const workspace = {
  id: 'workspace', name: 'Local', root_path: 'C:/fixture/workspace', status: 'online', enabled: true,
  revision: 0, is_default: true, free_bytes: 100,
};

function storageSnapshot(): Storage {
  return {
    status: 'ready', data_root: { path: 'C:/fixture', source: 'default' }, database: { assets: 'ready' },
    settings_revision: 1, default_workspace_id: 'workspace', workspaces: [workspace],
    cache: { path: 'C:/fixture/cache', max_size_gb: 20, used_bytes: 0, status: 'online' },
    capabilities: { write: true, import: true }, operations: [], pending_deletion_cleanup: 0,
  };
}

function response(body: unknown, status = 200) {
  return Response.json(body, { status });
}

function vueOptions() {
  return { attachTo: document.body, global: { plugins: [createFrontendI18n()] } };
}

function mountStorage() {
  const Parent = defineComponent(() => {
    const { resource, refresh } = useResource(fetchStorage, true);
    return () => h(StoragePage, { resource: resource.value, refresh });
  });
  return mount(Parent, vueOptions());
}

function settings(revision: number, width = 460) {
  return { revision, canvas: { width, max_height: 390 }, canvas_min: 220, canvas_max: 1400, default_factor: 2 };
}

test('configuration saves the 1/16 default preview resolution', async () => {
  let preview = { ...settings(1), default_factor: 2 };
  const saves: unknown[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(storageSnapshot());
    expect(path).toBe(`${api}/previews/settings`);
    if (init.method === 'PUT') {
      const body = JSON.parse(String(init.body));
      saves.push(body);
      preview = { ...preview, revision: 2, default_factor: body.default_factor };
    }
    return response(preview);
  });
  const view = mountStorage();
  try {
    const select = page.getByRole('combobox', { name: 'Default preview resolution' });
    await select.click();
    await page.getByRole('option', { name: '1/16', exact: true }).click();
    await expect.element(select).toHaveTextContent('1/16');
    expect(saves).toEqual([{ expected_revision: 1, canvas: preview.canvas, default_factor: 16 }]);
  } finally {
    view.unmount();
  }
});

test('ordinary import partial status comes from the server, including skipped files', async () => {
  const job = { operation_id: 'job', kind: 'import', phase: 'completed', status: 'partial',
    error: null, receipt: { failed: 0, skipped: 1 } };
  app.api.fetchApi.mockResolvedValue(response({ operations: [job] }));
  const [result] = await fetchOperations(new AbortController().signal);
  expect(isPartialReceipt(result)).toBe(true);
  for (const status of ['unexpected', undefined]) {
    app.api.fetchApi.mockResolvedValue(response({ operations: [{ ...job, status }] }));
    await expect(fetchOperations(new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
  }
});

test('task list accepts nanosecond timestamps while rejecting invalid timestamps', async () => {
  const job = { operation_id: 'job', kind: 'import', phase: 'completed', status: 'completed',
    created_ns: 1796546733847063800, error: null, receipt: { total: 3, processed: 3, copied: 3 } };
  app.api.fetchApi.mockResolvedValue(response({ operations: [job] }));
  expect((await fetchOperations(new AbortController().signal))[0].operation_id).toBe('job');
  for (const created_ns of [-1, 0.5, '1796546733847063800', null]) {
    app.api.fetchApi.mockResolvedValue(response({ operations: [{ ...job, created_ns }] }));
    await expect(fetchOperations(new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
  }
});

test('storage shows the pending deletion cleanup count and clears it on refresh', async () => {
  const snapshot = { ...storageSnapshot(), pending_deletion_cleanup: 2 };
  const view = mount(StoragePage, { props: { resource: { state: 'ready', data: snapshot }, refresh: vi.fn() },
    global: { plugins: [createFrontendI18n()] } });
  expect(view.text()).toContain('2 deletion cleanup items are pending. Check the service logs.');
  await view.setProps({ resource: { state: 'ready', data: { ...snapshot, pending_deletion_cleanup: 0 } } });
  expect(view.text()).not.toContain('deletion cleanup items are pending');
  view.unmount();
});

test.each([-1, 0.5, '1', undefined])('storage rejects an invalid cleanup count: %s', async count => {
  app.api.fetchApi.mockResolvedValue(response({ ...storageSnapshot(), pending_deletion_cleanup: count }));
  await expect(fetchStorage()).rejects.toMatchObject({ code: 'schema' });
});

test.each([['ready'], ['degraded'], null, 0])('storage does not coerce malformed status: %s', async status => {
  app.api.fetchApi.mockResolvedValue(response({ ...storageSnapshot(), status }));
  await expect(fetchStorage()).rejects.toMatchObject({ code: 'schema' });
});

test.each([-1, 0.5, Number.MAX_SAFE_INTEGER + 1])('storage rejects invalid settings and workspace revisions: %s', async revision => {
  const snapshot = storageSnapshot();
  app.api.fetchApi.mockResolvedValueOnce(response({ ...snapshot, settings_revision: revision }));
  await expect(fetchStorage()).rejects.toMatchObject({ code: 'schema' });
  app.api.fetchApi.mockResolvedValueOnce(response({ ...snapshot, workspaces: [{ ...snapshot.workspaces[0], revision }] }));
  await expect(fetchStorage()).rejects.toMatchObject({ code: 'schema' });
});

test.each([
  { phase: 'invented', receipt: {} },
  { phase: 'copying', receipt: { processed: 0.5 } },
  { phase: 'copying', receipt: { errors: [{ entry: 1.5, code: 'SOURCE_CHANGED' }] } },
])('task list rejects unsupported phases and fractional counters', async value => {
  app.api.fetchApi.mockResolvedValue(response({ operations: [{ operation_id: 'job', kind: 'import',
    error: null, ...value }] }));
  await expect(fetchOperations(new AbortController().signal)).rejects.toMatchObject({ code: 'schema' });
});

test('storage page does not offer an import mode', async () => {
  app.api.fetchApi.mockResolvedValue(response(storageSnapshot()));
  mountStorage();
  await expect.element(page.getByRole('heading', { name: 'Storage locations' })).toBeVisible();
  await expect.element(page.getByRole('radio', { name: /Index original files|Copy to storage/ })).not.toBeInTheDocument();
});

test('03-A the storage page registers workspaces while keeping the data root fixed', async () => {
  const snapshot = storageSnapshot();
  snapshot.operations = [{ operation_id: 'job', kind: 'import', phase: 'importing' }];
  snapshot.volumes = [{
    id: 'configured-volume', workspace_ids: [workspace.id], quota_bytes: 1000000000, used_bytes: 0,
    reserved_bytes: 0, remaining_quota_bytes: 1000000000, free_bytes: 2000000000, available_bytes: 1000000000,
  }];
  const requests: { name: string; path: string }[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/locations`);
    expect(init.method).toBe('POST');
    const input = JSON.parse(String(init.body));
    requests.push(input);
    snapshot.workspaces.push({
      ...workspace, id: input.name, name: input.name, root_path: input.path, is_default: false,
    });
    return response({ request_id: input.name }, 201);
  });

  mountStorage();
  const add = page.getByRole('button', { name: 'Add storage location' });
  const rows = page.getByRole('listitem');
  await expect.element(rows.nth(0).getByText(workspace.root_path, { exact: true })).not.toBeInTheDocument();
  await rows.nth(0).getByLabelText(/Actions for/).click();
  await expect.element(page.getByRole('dialog').getByRole('button', { name: 'Remove', exact: true })).toBeDisabled();
  await expect.element(page.getByRole('dialog').getByRole('textbox', { name: 'Location name' })).not.toBeInTheDocument();
  await page.getByRole('heading', { name: 'Storage locations' }).click();
  await expect.element(page.getByRole('dialog')).not.toBeInTheDocument();
  await userEvent.hover(rows.nth(0).getByRole('button', { name: 'Local absolute path' }));
  await expect.element(page.getByTestId('tooltip-text')).toHaveTextContent(workspace.root_path);
  await userEvent.unhover(rows.nth(0).getByRole('button', { name: 'Local absolute path' }));
  for (const name of ['Z archive', 'A archive']) {
    await add.click();
    await page.getByRole('textbox', { name: 'Location name' }).fill(` ${name} `);
    await page.getByRole('textbox', { name: 'Local absolute path' }).fill(` D:/${name} `);
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect.element(page.getByText(name, { exact: true })).toBeVisible();
  }
  await expect.element(rows.nth(0).getByText('Local', { exact: true })).toBeVisible();
  await expect.element(rows.nth(1).getByText('Z archive', { exact: true })).toBeVisible();
  await expect.element(rows.nth(2).getByText('A archive', { exact: true })).toBeVisible();
  expect(requests).toEqual([{ name: 'Z archive', path: 'D:/Z archive' }, { name: 'A archive', path: 'D:/A archive' }]);

  await expect.element(page.getByRole('heading', { name: 'Shared volume quota' })).toBeVisible();
  await expect.element(page.getByRole('button', { name: /Move AstroPhoto data|Edit quota|Migrate workspace|Clear cache/ })).not.toBeInTheDocument();
  await expect.element(page.getByRole('heading', { name: 'Cache settings' })).toBeVisible();
  await expect.element(page.getByRole('spinbutton', { name: 'Limit (GiB)' })).toBeVisible();
  await expect.element(page.getByText(/clears AstroPhoto Cache on exit/)).not.toBeInTheDocument();
  await expect.element(page.getByText('C:/fixture', { exact: true })).not.toBeInTheDocument();
  await expect.element(page.getByText('C:/old', { exact: false })).not.toBeInTheDocument();
  await expect.element(page.getByRole('region', { name: 'Storage operation' })).not.toBeInTheDocument();
});

test('changing the cache limit saves only the quota and current settings revision', async () => {
  const snapshot = storageSnapshot();
  const requests: unknown[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/settings`);
    expect(init.method).toBe('PATCH');
    const input = JSON.parse(String(init.body));
    requests.push(input);
    snapshot.cache.max_size_gb = input.cache.max_size_gb;
    snapshot.settings_revision += 1;
    return response({ request_id: 'cache-limit' });
  });

  mountStorage();
  const field = page.getByRole('spinbutton', { name: 'Limit (GiB)' });
  await expect.element(page.getByRole('button', { name: 'Save cache limit' })).not.toBeInTheDocument();
  await expect.element(field).toHaveValue('20');
  await field.fill('0');
  await field.element().blur();
  await expect.element(page.getByRole('alert')).toHaveTextContent('Enter a value greater than 0 and no more than 100000.');
  expect(requests).toEqual([]);
  await field.fill('8');
  await userEvent.keyboard('{Enter}');
  await expect.poll(() => requests.length).toBe(1);
  expect(requests).toEqual([{ expected_revision: 1, cache: { max_size_gb: 8 } }]);
  await expect.element(field).toHaveValue('8');
  await field.fill('9');
  await field.element().blur();
  await expect.poll(() => requests.length).toBe(2);
  expect(requests[1]).toEqual({ expected_revision: 2, cache: { max_size_gb: 9 } });
  await page.getByRole('group').filter({ has: field }).getByRole('button', { name: 'Increase limit' }).click();
  await expect.poll(() => requests.length).toBe(3);
  expect(requests[2]).toEqual({ expected_revision: 3, cache: { max_size_gb: 10 } });
});

test.each([false, true])('confirms location removal and distinguishes offline files (%s)', async offline => {
  const snapshot = storageSnapshot();
  snapshot.workspaces.push({ ...workspace, id: 'archive', name: 'Archive', is_default: false });
  const removal = vi.fn();
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === api + '/storage') return response(snapshot);
    if (path.endsWith('/removal-impact')) return response({
      path: 'D:/photos', offline, files: ['objects/a.fit'], projects: ['Project / A'],
      calibrations: [], impact_revision: 'approval', request_id: 'preview',
    });
    expect(path).toBe(api + '/storage/locations/workspace');
    expect(init.method).toBe('DELETE');
    removal(JSON.parse(String(init.body)));
    snapshot.workspaces.shift();
    return response({ removed: true, request_id: 'removed' });
  });
  mountStorage();
  const row = page.getByRole('listitem').first();
  const dialog = page.getByRole('dialog', { name: 'Remove storage location' });
  async function open() {
    await row.getByLabelText(/Actions for/).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Remove', exact: true }).click();
    await expect.element(dialog.getByText('D:/photos', { exact: true })).toBeVisible();
  }
  await open();
  await expect.element(dialog.getByText(offline ? /Files will remain/ : /Other files will be kept/)).toBeVisible();
  await expect.element(dialog.getByRole('combobox')).not.toBeInTheDocument();
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  expect(removal).not.toHaveBeenCalled();
  await open();
  await dialog.getByRole('button', { name: 'Confirm deletion' }).click();
  await expect.element(row.getByText('Archive', { exact: true })).toBeVisible();
  expect(removal.mock.calls).toEqual([[{ expected_revision: 0, impact_revision: 'approval' }]]);
});

test('folder browser fills the storage location path and can cancel', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === `${api}/storage`) return response(storageSnapshot());
    if (path === `${api}/storage/native-picker`) return response({ status: 'unavailable', path: null });
    if (path === `${api}/storage/directories`) return response({
      path: null, parent: null, directories: [{ name: 'Drive C', path: 'C:/' }],
    });
    if (path === `${api}/storage/directories?path=C%3A%2F` ||
        path === `${api}/storage/directories?path=C%3A%5C`) return response({
      path: 'C:/', parent: null, directories: [{ name: 'Images', path: 'C:/Images' }],
    });
    if (path === `${api}/storage/directories?path=C%3A%2FImages`) return response({
      path: 'C:/Images', parent: 'C:/', directories: [],
    });
    throw new Error('Unexpected request ' + path);
  });
  mountStorage();
  await page.getByRole('button', { name: 'Add storage location' }).click();
  const input = page.getByRole('textbox', { name: 'Local absolute path' });
  await page.getByRole('button', { name: 'Choose folder' }).click();
  await page.getByRole('button', { name: 'Drive C' }).click();
  await page.getByRole('button', { name: 'Images' }).click();
  await expect.element(page.getByRole('dialog', { name: 'Choose folder' })).toBeVisible();
  await page.getByRole('navigation', { name: 'Current path' }).getByRole('button', { name: 'C:\\', exact: true }).click();
  await page.getByRole('button', { name: 'Images', exact: true }).click();
  await expect.element(page.getByRole('button', { name: 'Add to batch' })).not.toBeInTheDocument();
  await page.getByRole('button', { name: 'Select this folder' }).click();
  await expect.element(input).toHaveValue('C:/Images');
  await page.getByRole('button', { name: 'Choose folder' }).click();
  await page.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect.element(input).toHaveValue('C:/Images');
});

test('folder browser creates and selects a new empty folder', async () => {
  let created = false;
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(storageSnapshot());
    if (path === `${api}/storage/native-picker`) return response({ status: 'unavailable', path: null });
    if (path === `${api}/storage/directories` && init?.method === 'POST') {
      expect(JSON.parse(String(init.body))).toEqual({ parent: 'C:/', name: 'New folder' });
      created = true;
      return response({ path: 'C:/New folder', request_id: 'created' }, 201);
    }
    if (path === `${api}/storage/directories`) return response({
      path: null, parent: null, directories: [{ name: 'Drive C', path: 'C:/' }],
    });
    if (path === `${api}/storage/directories?path=C%3A%2F`) return response({
      path: 'C:/', parent: null, directories: [],
    });
    if (path === `${api}/storage/directories?path=C%3A%2FNew+folder`) return response({
      path: 'C:/New folder', parent: 'C:/', directories: [],
    });
    throw new Error('Unexpected request ' + path);
  });
  mountStorage();
  await page.getByRole('button', { name: 'Add storage location' }).click();
  await page.getByRole('button', { name: 'Choose folder' }).click();
  await page.getByRole('button', { name: 'Drive C' }).click();
  await page.getByRole('button', { name: 'New folder' }).click();
  await page.getByRole('textbox', { name: 'Folder name' }).fill('New folder');
  await page.getByRole('button', { name: 'Create', exact: true }).click();
  await expect.poll(() => created).toBe(true);
  await expect.element(page.getByText('C:/New folder', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Select this folder' }).click();
  await expect.element(page.getByRole('textbox', { name: 'Local absolute path' })).toHaveValue('C:/New folder');
});

test('storage location order is saved through the policy API', async () => {
  const snapshot = storageSnapshot();
  snapshot.workspaces.push({ ...workspace, id: 'second', name: 'Second', is_default: false });
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/location-policy`);
    expect(init.method).toBe('PUT');
    const body = JSON.parse(String(init.body));
    expect(body.order).toEqual(['second', workspace.id]);
    snapshot.workspaces.reverse();
    snapshot.settings_revision++;
    return response({ request_id: 'reorder' });
  });
  mountStorage();
  const rows = page.getByRole('listitem');
  await expect.element(rows.nth(1).getByRole('button', { name: 'Drag Second to reorder' })).toBeVisible();
  rows.nth(1).getByRole('button', { name: 'Drag Second to reorder' }).element().dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true }));
  await expect.element(rows.nth(0).getByText('Second', { exact: true })).toBeVisible();
});

test('dragging a storage location saves the reordered IDs', async () => {
  const snapshot = storageSnapshot();
  snapshot.workspaces.push({ ...workspace, id: 'second', name: 'Second', is_default: false });
  const orders: string[][] = [];
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/location-policy`);
    const body = JSON.parse(String(init.body));
    orders.push(body.order);
    snapshot.workspaces.reverse();
    snapshot.settings_revision++;
    return response({ request_id: 'drag-reorder' });
  });
  const wrapper = mountStorage();
  await expect.element(page.getByText('Second', { exact: true })).toBeVisible();
  const handle = wrapper.element.querySelector('[aria-label="Drag Second to reorder"]');
  const target = wrapper.element.querySelector('.ap-workspace-row');
  expect(handle).not.toBeNull();
  expect(target).not.toBeNull();
  const transfer = new DataTransfer();
  handle!.dispatchEvent(new DragEvent('dragstart', { bubbles: true, cancelable: true, dataTransfer: transfer }));
  target!.dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: transfer }));
  target!.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: transfer }));
  await vi.waitFor(() => expect(orders).toEqual([['second', workspace.id]]));
});

test('03-C a rejected workspace registration keeps the draft and allows another attempt', async () => {
  const snapshot = storageSnapshot();
  const failed = vi.fn(() => response({ error: { code: 'INVALID_STORAGE_PATH' } }, 422));
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/locations`);
    const input = JSON.parse(String(init.body));
    expect(input.name).toBe('Archive');
    if (input.path === 'relative') return failed();
    snapshot.workspaces.push({ ...workspace, id: 'archive', name: input.name, root_path: input.path, is_default: false });
    return response({ request_id: 'archive' }, 201);
  });

  mountStorage();
  await page.getByRole('button', { name: 'Add storage location' }).click();
  const name = page.getByRole('textbox', { name: 'Location name' });
  const path = page.getByRole('textbox', { name: 'Local absolute path' });
  const save = page.getByRole('button', { name: 'Save', exact: true });
  await name.fill('Archive');
  await path.fill('relative');
  await save.click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('INVALID_STORAGE_PATH');
  await expect.element(name).toHaveValue('Archive');
  await expect.element(path).toHaveValue('relative');
  await path.fill('D:/archive');
  await save.click();
  await expect.element(page.getByText('Archive', { exact: true })).toBeVisible();
  await expect.element(save).not.toBeInTheDocument();
  expect(failed).toHaveBeenCalledTimes(1);
});

test('canvas layout settings apply and reject older or malformed responses', async () => {
  const accepted = settings(102, 500);
  app.api.fetchApi.mockResolvedValueOnce(response(accepted));
  expect(await getPreviewSettings()).toEqual(accepted);
  app.api.fetchApi.mockResolvedValueOnce(response(settings(100)));
  expect(await getPreviewSettings()).toEqual(accepted);
  expect(document.documentElement.style.getPropertyValue('--astrophoto-canvas-preview-width')).toBe('500px');
  app.api.fetchApi.mockResolvedValueOnce(response({ canvas: { width: 'invalid' } }));
  await expect(getPreviewSettings()).rejects.toMatchObject({ code: 'schema' });
});

test('location limit saves from the row and the menu only offers removal', async () => {
  const snapshot = storageSnapshot();
  const writes: unknown[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/location-policy`);
    expect(init.method).toBe('PUT');
    const body = JSON.parse(String(init.body));
    writes.push(body);
    snapshot.workspaces[0] = { ...snapshot.workspaces[0], quota_bytes: body.quotas.workspace };
    snapshot.settings_revision++;
    return response({ request_id: 'saved' });
  });
  mountStorage();
  const row = page.getByRole('listitem').nth(0);
  await row.getByLabelText(/Actions for/).click();
  const panel = page.getByRole('dialog', { name: 'Actions for Local' });
  await expect.element(panel.getByRole('button', { name: 'Remove', exact: true })).toBeVisible();
  await expect.element(panel.getByRole('textbox')).not.toBeInTheDocument();
  await expect.element(panel.getByRole('button', { name: 'Save', exact: true })).not.toBeInTheDocument();
  await page.getByRole('heading', { name: 'Storage locations' }).click();
  expect(writes).toEqual([]);
  const limit = row.getByRole('spinbutton', { name: 'Capacity limit' });
  await limit.fill('2');
  await limit.element().blur();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes).toEqual([{ expected_revision: 1, order: ['workspace'], intent: { kind: 'quota', location_id: 'workspace' }, quotas: { workspace: 2 * 1073741824 } }]);
  await expect.element(row.getByText('Local', { exact: true })).toBeVisible();
});

test('location menu restores focus after Escape', async () => {
  const snapshot = storageSnapshot();
  app.api.fetchApi.mockResolvedValue(response(snapshot));
  const view = mountStorage();
  const trigger = page.getByRole('button', { name: 'Actions for Local' });
  await trigger.click();
  const panel = page.getByRole('dialog');
  await userEvent.keyboard('{Escape}');
  await expect.element(panel).not.toBeInTheDocument();
  await expect.element(trigger).toHaveFocus();
  view.unmount();
});

test('location limit reports an error and can be retried', async () => {
  const snapshot = storageSnapshot();
  let attempts = 0;
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/location-policy`);
    if (++attempts === 1) return response({ error: { code: 'TEMPORARY_FAILURE' } }, 500);
    const body = JSON.parse(String(init.body));
    snapshot.workspaces[0] = { ...snapshot.workspaces[0], quota_bytes: body.quotas.workspace };
    snapshot.settings_revision++;
    return response({ request_id: 'saved' });
  });
  mountStorage();
  const row = page.getByRole('listitem').nth(0);
  const limit = row.getByRole('spinbutton', { name: 'Capacity limit' });
  await limit.fill('1');
  await limit.element().blur();
  await expect.poll(() => attempts).toBe(1);
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([, issue]) => issue?.description)).toContain('TEMPORARY_FAILURE');
  await limit.fill('1');
  await limit.element().blur();
  await expect.poll(() => attempts).toBe(2);
  await expect.element(row.getByText(/1 GiB/)).toBeVisible();
});

test('unconfigured location limit shows free disk space as a placeholder', async () => {
  const snapshot = storageSnapshot();
  const gib = 1073741824;
  snapshot.workspaces[0] = { ...workspace, free_bytes: 60 * gib, used_bytes: 5 * gib, reserved_bytes: gib };
  snapshot.volumes = [{ id: 'disk', workspace_ids: [workspace.id], quota_bytes: 50 * gib,
    used_bytes: 20 * gib, reserved_bytes: 2 * gib, remaining_quota_bytes: 28 * gib,
    free_bytes: 60 * gib, available_bytes: 58 * gib }];
  app.api.fetchApi.mockImplementation(async () => response(snapshot));
  mountStorage();
  const row = page.getByRole('listitem').nth(0);
  const limit = row.getByRole('spinbutton', { name: 'Capacity limit' });
  await expect.element(limit).toHaveAttribute('placeholder', '60.00');
  await expect.element(limit).toHaveValue('');
  await expect.element(row.getByRole('slider')).toHaveAttribute('aria-valuenow', '60');
  expect(app.api.fetchApi.mock.calls.filter(([path]) => path === `${api}/storage/location-policy`)).toHaveLength(0);
});

test('location slider commits a limit without changing other locations', async () => {
  const snapshot = storageSnapshot();
  const gib = 1073741824;
  snapshot.workspaces[0] = { ...workspace, free_bytes: 60 * gib, used_bytes: 5 * gib, reserved_bytes: gib };
  snapshot.workspaces.push({ ...workspace, id: 'second', name: 'Second', is_default: false, quota_bytes: 9 * gib });
  const writes: unknown[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, init: RequestInit) => {
    if (path === `${api}/storage`) return response(snapshot);
    expect(path).toBe(`${api}/storage/location-policy`);
    const body = JSON.parse(String(init.body));
    writes.push(body);
    snapshot.workspaces[0] = { ...snapshot.workspaces[0], quota_bytes: body.quotas.workspace };
    snapshot.settings_revision++;
    return response({ request_id: 'slider' });
  });
  const view = mountStorage();
  const row = page.getByRole('listitem').first();
  const slider = row.getByRole('slider');
  await expect.element(slider).toHaveAttribute('aria-valuemax', '66');
  (slider.element() as HTMLElement).focus();
  await userEvent.keyboard('{End}');
  await expect.poll(() => writes.length).toBe(1);
  expect(writes).toEqual([{ expected_revision: 1, order: ['workspace', 'second'],
    intent: { kind: 'quota', location_id: 'workspace' }, quotas: { workspace: 66 * gib, second: 9 * gib } }]);
  await expect.element(row.getByRole('spinbutton', { name: 'Capacity limit' })).toHaveValue('66');
  view.unmount();
});
