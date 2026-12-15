import { startStorageSession } from '../../src/features/storage/storageSession';
import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { registerSidebar } from '../../src/host/sidebar';
import type { ComfyApp } from '../../src/host/comfy';
import { SearchField } from '../../src/shared/SearchField';
import { app, settings, tabs } from '../host';
import { definitions, status, storageStatus } from '../host/fixtures';

vi.mock('../../src/features/nodes/api', async (importOriginal) => {
  const original = await importOriginal<typeof import('../../src/features/nodes/api')>();
  const { getJson } = await import('../../src/api/client');
  return { ...original, fetchNodes: async (signal?: AbortSignal) =>
    original.nodeCatalog(await getJson('/object_info', signal, 'no-store'), 'custom_nodes.ComfyUI_AstroPhoto') };
});

function openSidebar() {
  const container = document.createElement('div');
  document.body.append(container);
  registerSidebar(app as unknown as ComfyApp, []);
  tabs[0].render(container);
  return container;
}

function tab(container: HTMLElement, id: string) {
  return container.querySelector<HTMLButtonElement>('#ap-tab-' + id)!;
}

const assetList = () => Response.json({ items: [], next: null });
const businessPaths = () => app.api.fetchApi.mock.calls.map(([path]) => path)
  .filter(path => path.startsWith('/astrophoto/v1/library/') || path.startsWith('/astrophoto/v1/catalog/'));
const statusPath = '/astrophoto/v1/status';
const openPath = '/astrophoto/v1/storage/open';
const lifecyclePath = '/astrophoto/v1/storage/lifecycle';
const lifecycle = (phase: 'not_open' | 'opening' | 'waiting_retry' | 'waiting_user' | 'ready') => ({
  ...storageStatus(phase), step: phase === 'opening' ? 'preparing_database' : null,
  next_retry_at: null, notices: [],
});
const defaultResponse = (path: string) => path.endsWith('/previews/settings') ? Response.json({revision:1,canvas:{width:480,max_height:320},canvas_min:64,canvas_max:4096,default_factor:4}) : path === statusPath ? Response.json(status)
  : path === lifecyclePath ? Response.json(lifecycle('ready'))
  : path === '/astrophoto/v1/mcp' ? Response.json({
    status: 'stopped', url: '', error: null, connections: [], registrations: [],
    unassociated_registration: false, canvas_changes: [],
  }) : assetList();

test('header offers connect AI and refresh without canvas or agent indicators', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => defaultResponse(path));
  const container = openSidebar();
  try {
    const header = container.querySelector('header')!;
    expect(header.textContent).toContain('Connect AI');
    expect(header.querySelector('.ap-refresh-button')).not.toBeNull();
    expect(header.querySelector('.ap-agent-canvas-status, .ap-mcp-dot')).toBeNull();
  } finally { tabs[0].destroy?.(); container.remove(); }
});

test('first visit waits for the library to open before loading assets', async () => {

  let state: 'not_open' | 'opening' | 'ready' = 'opening';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json(lifecycle(state));

    return defaultResponse(path);
  });
  const container = openSidebar();
  try {
    await expect.poll(() => app.api.fetchApi.mock.calls.map(([path]) => path).filter(path => path !== '/astrophoto/v1/mcp' && path !== '/astrophoto/v1/status')).toEqual([lifecyclePath]);
    expect(container.querySelector('#ap-panel-assets')?.textContent).toContain('once the data directory is ready');
    state = 'ready';
    await startStorageSession(app).refresh();
    await expect.element(page.getByRole('tab', { name: 'Projects', exact: true })).toBeVisible();
    await expect.poll(() => app.api.fetchApi.mock.calls.some(([path]) => path.startsWith('/astrophoto/v1/library/'))).toBe(true);
  } finally {
    tabs[0].destroy?.();
    container.remove();
  }
});

test('opening steps appear in the sidebar task area before business data loads', async () => {
  let state: 'not_open' | 'opening' = 'opening';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json(lifecycle(state));
    if (path === openPath) { state = 'opening'; return Response.json(lifecycle('opening'), { status: 202 }); }
    return defaultResponse(path);
  });
  const container = openSidebar();
  try {
    await expect.poll(() => container.querySelector('.ap-task-panel')?.textContent).toContain('Preparing database…');
    expect(container.querySelector('.ap-task-panel')?.textContent).toContain('Opening data directory');
    expect(container.querySelector('.ap-task-panel progress')).toBeNull();
    expect(businessPaths()).toEqual([]);
  } finally {
    tabs[0].destroy?.();
    container.remove();
  }
});

test('a failed open remains visible until the background check succeeds', async () => {
  let state: 'not_open' | 'waiting_retry' | 'ready' = 'waiting_retry';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json({ ...lifecycle(state),
      error: state === 'waiting_retry' ? { code: 'RECOVERY_REQUIRED', message: 'Restore the database.' } : null });
    if (path === openPath) { state = 'waiting_retry'; return Response.json(lifecycle('opening'), { status: 202 }); }
    return defaultResponse(path);
  });
  const container = openSidebar();
  try {
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.some(([title]) => title === 'The AstroPhoto data directory could not be opened.')).toBe(true);
    await expect.element(page.getByText('RECOVERY_REQUIRED', { exact: true })).not.toBeInTheDocument();
    expect(businessPaths()).toEqual([]);
    state = 'ready';
    container.querySelector<HTMLButtonElement>('.ap-refresh-button')!.click();
    await expect.element(page.getByRole('tab', { name: 'Projects', exact: true })).toBeVisible();
    await expect.poll(() => businessPaths().length).toBeGreaterThan(0);
    expect(app.api.fetchApi.mock.calls.some(([path]) => path === openPath)).toBe(false);
  } finally {
    tabs[0].destroy?.();
    container.remove();
  }
});

test('waiting for the user keeps asset requests back until the library opens', async () => {
  vi.useFakeTimers();
  let state: 'waiting_user' | 'ready' = 'waiting_user';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json({ ...lifecycle(state),
      error: state === 'waiting_user' ? { code: 'RECOVERY_REQUIRED', message: 'Restore the database.' } : null });
    if (path === openPath) return Response.json({}, { status: 202 });
    return defaultResponse(path);
  });
  const container = openSidebar();
  try {
    await vi.advanceTimersByTimeAsync(0);
    await vi.advanceTimersByTimeAsync(10000);
    expect(container.querySelector('#ap-panel-assets')?.textContent).toContain('once the data directory is ready');
    expect(businessPaths()).toEqual([]);
    state = 'ready';
    container.querySelector<HTMLButtonElement>('.ap-refresh-button')!.click();
    await vi.advanceTimersByTimeAsync(0);
    await vi.waitFor(()=>expect(businessPaths().length).toBeGreaterThan(0));
    expect(businessPaths().length).toBeGreaterThan(0);
  } finally {
    tabs[0].destroy?.();
    container.remove();
    vi.useRealTimers();
  }
});

test('a periodic check after waiting for the user updates settings and reopens assets', async () => {
  vi.useFakeTimers();
  let state: 'waiting_user' | 'ready' = 'waiting_user';
  const snapshot = { ...lifecycle('ready'), data_root: { path: 'C:/fixture', source: 'default' },
    database: { assets: 'ready' }, settings_revision: 0, default_workspace_id: 'workspace',
    pending_deletion_cleanup: 0,
    workspaces: [{ id: 'workspace', name: 'Local', root_path: 'C:/fixture/workspace', status: 'online',
      enabled: true, revision: 0, is_default: true, free_bytes: 100 }],
    cache: { path: 'C:/fixture/cache', max_size_gb: 20, used_bytes: 0, status: 'online' },
    capabilities: { write: true, import: true }, operations: [] };
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json({ ...lifecycle(state),
      error: state === 'waiting_user' ? { code: 'RECOVERY_REQUIRED', message: 'Restore the database.' } : null });
    if (path === openPath) return Response.json({}, { status: 202 });
    if (path === '/astrophoto/v1/storage') return Response.json(snapshot);
    return defaultResponse(path);
  });
  const lifecycleCalls = () => app.api.fetchApi.mock.calls.filter(([path]) => path === lifecyclePath).length;
  const storageCalls = () => app.api.fetchApi.mock.calls.filter(([path]) => path === '/astrophoto/v1/storage').length;
  const container = openSidebar();
  try {
    for (let i = 0; i < 6; i++) await vi.advanceTimersByTimeAsync(1);
    tab(container, 'settings').click();
    await nextTick();
    const panel = container.querySelector<HTMLElement>('#ap-panel-settings')!;
    [...panel.querySelectorAll<HTMLButtonElement>('.ap-module')]
      .find(button => button.textContent?.includes('Configuration'))!.click();
    await nextTick();
    expect(lifecycleCalls()).toBe(1);
    expect(panel.textContent).not.toContain('Rebuild AstroPhoto data…');
    expect(panel.textContent).not.toContain('Current path:');
    expect(businessPaths()).toEqual([]);
    const storageBefore = storageCalls();

    state = 'ready';
    await vi.advanceTimersByTimeAsync(9980);
    expect(lifecycleCalls()).toBe(1);
    expect(panel.textContent).not.toContain('Rebuild AstroPhoto data…');
    await vi.advanceTimersByTimeAsync(30);
    await nextTick();
    expect(lifecycleCalls()).toBe(2);
    expect(storageCalls()).toBeGreaterThan(storageBefore);
    expect(panel.textContent).toContain('Storage locations');
    expect(panel.textContent).not.toContain('Current path:');
    expect(container.querySelector('#ap-panel-assets')?.textContent ?? '')
      .not.toContain('once the data directory is ready');
    tab(container, 'assets').click();
    await nextTick();
    for (let i = 0; i < 6; i++) await vi.advanceTimersByTimeAsync(1);
    expect(businessPaths().length).toBeGreaterThan(0);
  } finally {
    tabs[0].destroy?.();
    container.remove();
    vi.useRealTimers();
  }
});

test('refresh checks the lifecycle immediately when ready and keeps the other refreshes', async () => {
  let notices: { id: string; type: string }[] = [];
  const counts = () => ({
    lifecycle: app.api.fetchApi.mock.calls.filter(([path]) => path === lifecyclePath).length,
    status: app.api.fetchApi.mock.calls.filter(([path]) => path === statusPath).length,
    library: businessPaths().length,
    catalog: app.api.fetchApi.mock.calls.filter(([path]) => path === '/object_info').length,
  });
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json({ ...lifecycle('ready'), notices });
    if (path === '/object_info') return Response.json({});
    return defaultResponse(path);
  });
  const container = openSidebar();
  try {
    await expect.element(page.getByRole('tab', { name: 'Projects', exact: true })).toBeVisible();
    tab(container, 'nodes').click();
    await expect.poll(() => counts().catalog).toBe(1);
    const before = counts();
    notices = [{ id: 'other-page-notice', type: 'recovered' }];
    container.querySelector<HTMLButtonElement>('.ap-refresh-button')!.click();
    await expect.poll(() => counts().lifecycle).toBe(before.lifecycle + 1);
    await expect.poll(() => counts().status).toBe(before.status + 1);
    await expect.poll(() => counts().library).toBeGreaterThan(before.library);
    await expect.poll(() => counts().catalog).toBeGreaterThan(before.catalog);
    await expect.poll(() => app.extensionManager.toast.info.mock.calls.some(([title]) => title === 'Data directory notices')).toBe(true);
  } finally {
    tabs[0].destroy?.();
    container.remove();
  }
});

test.each(['status', 'open'])('retries opening after the first %s request fails', async failedRequest => {
  let requests = 0;
  let attempts = 0;
  let state: 'not_open' | 'ready' = 'not_open';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) {
      if (++requests === 1 && failedRequest === 'status') throw new Error('offline');
      return Response.json(lifecycle(state));
    }
    if (path === openPath) {
      if (++attempts === 1 && failedRequest === 'open') throw new Error('offline');
      state = 'ready'; return Response.json(lifecycle('opening'), { status: 202 });
    }
    return defaultResponse(path);
  });
  const container = openSidebar();
  try {
    await startStorageSession(app).refresh(true);
    if (!attempts || failedRequest==='open') await startStorageSession(app).refresh(true);
    await expect.element(page.getByRole('tab', { name: 'Projects', exact: true })).toBeVisible();
    expect(attempts).toBe(failedRequest === 'open' ? 2 : 1);
  } finally {
    tabs[0].destroy?.();
    container.remove();
  }
});

test('returning to settings refreshes the persisted storage status', async () => {
  let pending = 0;
  const snapshot = () => ({ ...lifecycle('ready'), data_root: { path: 'C:/fixture', source: 'default' },
    database: { assets: 'ready' }, settings_revision: 0,
    default_workspace_id: 'workspace', pending_deletion_cleanup: pending,
    workspaces: [{ id: 'workspace', name: 'Local', root_path: 'C:/fixture/workspace', status: 'online',
      enabled: true, revision: 0, is_default: true, free_bytes: 100 }],
    cache: { path: 'C:/fixture/cache', max_size_gb: 20, used_bytes: 0, status: 'online' },
    capabilities: { write: true, import: true }, operations: [] });
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json(lifecycle('ready'));
    if (path === '/astrophoto/v1/storage') return Response.json(snapshot());
    if (path === '/astrophoto/v1/status') return Response.json(status);
    if (path === '/astrophoto/v1/storage/operations') return Response.json({ operations: [] });
    if (path === '/astrophoto/v1/preview-settings') return Response.json({});
    return assetList();
  });
  const container = openSidebar();
  try {
    tab(container, 'settings').click();
    await expect.poll(() => container.querySelectorAll('.ap-module').length).toBeGreaterThan(0);
    await expect.poll(() => app.api.fetchApi.mock.calls.some(([path]) => path === '/astrophoto/v1/storage')).toBe(true);
    tab(container, 'assets').click();
    await nextTick();
    pending = 2;
    tab(container, 'settings').click();
    await expect.poll(() => app.api.fetchApi.mock.calls.filter(([path]) => path === '/astrophoto/v1/storage').length).toBeGreaterThan(1);
    const module = [...container.querySelectorAll<HTMLButtonElement>('.ap-module')].find(button => button.textContent?.includes('Configuration'))!;
    module.click();
    await expect.poll(() => container.textContent).toContain('2 deletion cleanup items are pending. Check the service logs.');
  } finally {
    tabs[0].destroy?.();
    container.remove();
  }
});


test('settings hides the rebuild entry while failure notifications retain diagnostics', async () => {
  const resetPath = '/astrophoto/v1/storage/reset';
  let rebuilt = false;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json({ ...lifecycle(rebuilt ? 'ready' : 'waiting_retry'),
      error: rebuilt ? null : { code: 'RECOVERY_REQUIRED', message: 'Invalid storage settings.', details: { config_invalid: true } },
      reset: rebuilt ? { step: 'completed', backup_path: 'C:/backup', moved: [], workspace_path: 'C:/new-media', workspace_created: true } : null });
    if (path.endsWith('/native-picker')) return Response.json({ status: 'selected', path: 'D:/User backups' });
    if (path === resetPath) {
      rebuilt = true;
      return Response.json({}, { status: 202 });
    }
    if (path === openPath) return Response.json({}, { status: 202 });
    return defaultResponse(path);
  });
  const container = openSidebar();
  try {
    const failure = () => app.extensionManager.toast.error.mock.calls.filter(([title]) => title === 'The AstroPhoto data directory could not be opened.');
    await expect.poll(() => failure().length).toBe(1);
    const notice = failure()[0][1];
    expect(notice.description).toBeUndefined();
    notice.action.onClick();
    expect(app.extensionManager.dialog.showExtensionDialog).toHaveBeenCalledWith(expect.objectContaining({
      title: 'The AstroPhoto data directory could not be opened.',
    }));
    await expect.element(page.getByRole('tab', { name: 'Nodes', exact: true })).toBeVisible();
    await page.getByRole('tab', { name: 'Settings', exact: true }).click();
    const module = [...container.querySelectorAll<HTMLButtonElement>('.ap-module')].find(button => button.textContent?.includes('Configuration'))!;
    module.click();
    for (const action of ['Choose original database', 'Choose original media folder…', 'Retry']) {
      await expect.element(page.getByRole('button', { name: action, exact: true })).not.toBeInTheDocument();
    }
    await expect.element(page.getByRole('button', { name: 'Rebuild AstroPhoto data…' })).not.toBeInTheDocument();
    expect(app.api.fetchApi.mock.calls.some(([path]) => path === resetPath)).toBe(false);
  } finally {
    tabs[0].destroy?.();
    container.remove();
  }
});


test('one Vue sidebar starts on Assets, loads its library, follows host locale and cleans up', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => defaultResponse(path));
  const a = openSidebar();
  const b = document.createElement('div');
  document.body.append(b);
  registerSidebar(app as unknown as ComfyApp, []);
  expect(tabs).toHaveLength(1);
  const root = a.firstElementChild;
  expect(tab(a, 'assets').closest('[role="tablist"]')?.children).toHaveLength(3);
  expect(tab(a, 'assets').getAttribute('aria-selected')).toBe('true');
  await expect.poll(() => a.querySelector('#ap-asset-tab-projects')?.textContent).toBe('Projects');
  expect(app.api.fetchApi).toHaveBeenCalled();
  expect(app.api.fetchApi.mock.calls.map(([path]) => path).filter(path => !path.startsWith('/astrophoto/v1/library/') &&
    path !== statusPath && path !== lifecyclePath && path !== '/astrophoto/v1/mcp' &&
    path !== '/astrophoto/v1/storage/operations' && path !== '/astrophoto/v1/storage' &&
    path !== '/astrophoto/v1/diagnostics/notifications')).toEqual(['/astrophoto/v1/previews/settings']);
  expect(app.api.fetchApi.mock.calls.some(([path]) => path === openPath)).toBe(false);

  tab(a, 'assets').dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }));
  expect(document.activeElement).toBe(tab(a, 'settings'));
  expect(tab(a, 'assets').getAttribute('aria-selected')).toBe('true');

  settings.set('Comfy.Locale', 'zh-CN');
  app.ui.settings.dispatchEvent(new CustomEvent('Comfy.Locale.change', { detail: { value: 'zh-CN' } }));
  await nextTick();
  expect(a.querySelector('#ap-asset-tab-projects')?.textContent).toBe('项目');
  expect(tabs[0].title).toBe('天文');
  app.ui.settings.dispatchEvent(new CustomEvent('Comfy.Locale.change', { detail: { value: 'en' } }));
  await nextTick();
  expect(a.querySelector('#ap-asset-tab-projects')?.textContent).toBe('Projects');
  expect(tabs[0].title).toBe('AstroPhoto');
  tabs[0].render(a);
  expect(a.firstElementChild).toBe(root);
  tabs[0].render(b);
  expect(a.children).toHaveLength(0);
  tabs[0].destroy?.();
  tabs[0].destroy?.();
  expect(b.children).toHaveLength(0);

});

test('loads the catalog when visited and preserves the search across sidebar tabs', async () => {
  const definition = definitions.AstroPhotoFixture;
  app.api.fetchApi.mockImplementation(async (path: string) => path.startsWith('/astrophoto/v1/library/') ? assetList() : Response.json(path === '/object_info' ? {
    'Frame-A': { ...definition, name: 'Frame-A', display_name: 'Frame Alpha', category: 'AstroPhoto/Science', search_aliases: ['Infrared'] },
    'Frame-B': { ...definition, name: 'Frame-B', display_name: 'Frame Beta', category: 'AstroPhoto/Calibration', search_aliases: [] },
  } : path === lifecyclePath ? lifecycle('ready') : status));
  const container = openSidebar();
  tab(container, 'nodes').click();
  await expect.poll(() => container.querySelector<HTMLInputElement>('#ap-panel-nodes .ap-search-field input')?.getAttribute('role')).toBe('combobox');
  const input = container.querySelector<HTMLInputElement>('#ap-panel-nodes input')!;
  input.value = 'Infrared';
  input.dispatchEvent(new InputEvent('input', { bubbles: true }));
  await expect.poll(() => [...container.querySelectorAll('.ap-node-drag')].map(node => node.textContent?.trim())).toEqual(['Frame Alpha']);
  tab(container, 'assets').click();
  await nextTick();
  tab(container, 'nodes').click();
  await nextTick();
  expect(container.querySelector('#ap-panel-nodes h2')).toBeNull();
  expect(input.value).toBe('Infrared');
  expect(container.querySelectorAll('.ap-node-drag')).toHaveLength(1);
  expect(app.api.fetchApi.mock.calls.filter(([path]) => !path.startsWith('/astrophoto/v1/library/') &&
    path !== statusPath && path !== lifecyclePath && path !== '/astrophoto/v1/mcp' && path !== '/astrophoto/v1/storage/operations' && path !== '/astrophoto/v1/storage' &&
    path !== '/astrophoto/v1/diagnostics/notifications').map(([path]) => path)).toEqual(['/object_info', '/astrophoto/v1/previews/settings']);
});

test('IME defers debounced search, clear focuses the input and unmount cancels pending updates', async () => {
  vi.useFakeTimers();
  const onSearch = vi.fn();
  const view = mount(SearchField, { props: { label: 'Search', clearLabel: 'Clear search', onSearch }, attachTo: document.body });
  const input = view.get('input');
  await input.trigger('compositionstart');
  await input.setValue('hua');
  await vi.advanceTimersByTimeAsync(500);
  expect(onSearch).not.toHaveBeenCalled();
  input.element.value = '画板';
  await input.trigger('compositionend');
  await vi.advanceTimersByTimeAsync(180);
  expect(onSearch).toHaveBeenLastCalledWith('画板');
  await view.get('button').trigger('click');
  expect(document.activeElement).toBe(input.element);
  await vi.advanceTimersByTimeAsync(180);
  expect(onSearch).toHaveBeenLastCalledWith('');
  await input.setValue('pending');
  view.unmount();
  await vi.advanceTimersByTimeAsync(500);
  expect(onSearch).toHaveBeenCalledTimes(2);
});

test('CASE-02: refresh hides stale actions, rejects a late result and retries a failure', async () => {
  const requests: { resolve: (response: Response) => void; signal: AbortSignal }[] = [];
  app.api.fetchApi.mockImplementation((path, { signal }: { signal: AbortSignal }) => path === '/object_info'
    ? new Promise(resolve => { requests.push({ resolve, signal }); })
    : Promise.resolve(defaultResponse(path)));
  const container = openSidebar();
  const refresh = () => container.querySelector<HTMLButtonElement>('.ap-refresh-button')!.click();
  const catalog = (id: string) => Response.json({
    [id]: { ...definitions.AstroPhotoFixture, name: id, display_name: id, category: '' },
  });
  tab(container, 'nodes').click();
  await expect.poll(() => requests.length).toBe(1);
  requests[0].resolve(catalog('Initial'));
  await expect.poll(() => container.querySelector('.ap-node-drag')?.textContent?.trim()).toBe('Initial');
  refresh();
  await expect.poll(() => requests.length).toBe(2);
  expect(container.querySelector('#ap-panel-nodes h2')).toBeNull();
  expect(container.querySelector('.ap-node-drag')).toBeNull();
  refresh();
  await expect.poll(() => requests.length).toBe(3);
  expect(requests[1].signal.aborted).toBe(true);
  requests[2].resolve(new Response(null, { status: 503 }));
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[1]?.action?.label).toBe('Diagnostics');
  expect(container.querySelector<HTMLElement>('.ap-search-toolbar')?.hidden).toBe(true);
  requests[1].resolve(catalog('Obsolete'));
  await nextTick();
  expect(container.querySelector('.ap-node-drag')).toBeNull();
  app.extensionManager.toast.error.mock.calls.at(-1)![1].action.onClick();
  const [dialog] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
  const details = mount(dialog.component);
  await details.findAll('button').find(button => button.text() === 'Retry')!.trigger('click');
  details.unmount();
  await expect.poll(() => requests.length).toBe(4);
  requests[3].resolve(catalog('Current'));
  await expect.poll(() => container.querySelector('.ap-node-drag')?.textContent?.trim()).toBe('Current');
});



test('settings storage reuses the sidebar lifecycle poll and shares its state', async () => {
  vi.useFakeTimers();
  let state: 'ready' | 'waiting_user' = 'ready';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === lifecyclePath) return Response.json(state === 'ready'
      ? { ...lifecycle('ready'), reset: { step: 'completed', backup_path: 'D:/shared-backup', moved: [] } }
      : { ...lifecycle('waiting_user'), error: { code: 'RECOVERY_REQUIRED', message: 'Restore the database.' } });
    if (path === openPath) return Response.json({}, { status: 202 });
    return defaultResponse(path);
  });
  const lifecycleCalls = () => app.api.fetchApi.mock.calls.filter(([path]) => path === lifecyclePath).length;
  const container = openSidebar();
  try {
    await vi.advanceTimersByTimeAsync(0);
    expect(lifecycleCalls()).toBe(1);
    tab(container, 'settings').click();
    await vi.advanceTimersByTimeAsync(0);
    const panel = container.querySelector<HTMLElement>('#ap-panel-settings')!;
    [...panel.querySelectorAll<HTMLButtonElement>('.ap-module')]
      .find(button => button.textContent?.includes('Configuration'))!.click();
    await vi.advanceTimersByTimeAsync(0);
    expect(panel.textContent).toContain('D:/shared-backup');
    // The mounted settings panel only consumes the sidebar controller.
    expect(lifecycleCalls()).toBe(1);
    await vi.advanceTimersByTimeAsync(9999);
    expect(lifecycleCalls()).toBe(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(lifecycleCalls()).toBe(2);
    state = 'waiting_user';
    await vi.advanceTimersByTimeAsync(10000);
    expect(lifecycleCalls()).toBe(3);
    expect(panel.textContent).not.toContain('Rebuild AstroPhoto data…');
    expect(container.querySelector('#ap-panel-assets')?.textContent)
      .toContain('once the data directory is ready');
    tabs[0].destroy?.();
    await vi.advanceTimersByTimeAsync(30000);
    expect(lifecycleCalls()).toBe(6);
  } finally {
    tabs[0].destroy?.();
    container.remove();
    vi.useRealTimers();
  }
});
