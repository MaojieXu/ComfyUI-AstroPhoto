import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { registerFileWidgets as registerFitsSource } from '../../src/node_components/fileWidgets';
import { mountCollectLabels } from '../../src/node_components/nodeActions';
import type { ComfyApp } from '../../src/host/comfy';
import { app, settings } from '../host';
import { startWorkflowCache, workflowCache } from '../../src/host/workflowCache';

vi.mock('../../src/host/workflowCache', async importOriginal => ({
  ...await importOriginal<typeof import('../../src/host/workflowCache')>(),
  cacheNode: async () => ({ tab_id: 'canvas', node_id: '2' }),
}));

function selectionBindings() {
  const definition = {
    inputs: [{id: 'folder_path'}], extra_inputs: [], outputs: [], components: [],
    parameters: [{id: 'selection', relative_to: {direction: 'input', port: 'folder_path'}}],
  };
  return Response.json({ nodes: [{ node_type: 'AstroPhotoExtractFiles', mode: 'declared', definition, zh: definition }] });
}

beforeEach(() => {
  startWorkflowCache(app);
  workflowCache(app)!.setStorageReady(true);
});
afterEach(() => workflowCache(app)!.setStorageReady(false));

test('collect ports use localized labels without changing host Autogrow input keys', () => {
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const host = { ...app, registerExtension } as unknown as ComfyApp;
  const inputs = [{ name: 'files.file0' }, { name: 'folders.folder0' }] as
    { name: string; label?: string; localized_name?: string }[];
  const widget = { onRemove: vi.fn() as () => void };
  const node = { comfyClass: 'AstroPhotoAggregate', inputs, addWidget: () => ({}), setDirtyCanvas: vi.fn(),
    addDOMWidget: (name: string, _type: string, element: HTMLElement) => Object.assign(widget, { name, element, node }) };
  settings.set('Comfy.Locale', 'zh');
  const fitted = node as unknown as Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
  mountCollectLabels(host, fitted);
  expect(inputs.map(input => [input.name, input.label, input.localized_name])).toEqual([
    ['files.file0', '待汇集 1 · 文件路径', '待汇集 1 · 文件路径'],
    ['folders.folder0', '待汇集 1 · 文件夹路径', '待汇集 1 · 文件夹路径'],
  ]);
  const added = { name: 'files.file1' } as typeof inputs[number];
  inputs.push(added);
  fitted.onAfterGraphConfigured?.();
  expect(added.localized_name).toBe('待汇集 2 · 文件路径');
  host.extensionManager.setting.set('Comfy.Locale', 'en');
  expect(added.localized_name).toBe('To collect 2 · File path');
  fitted.onRemoved?.();
  settings.delete('Comfy.Locale');
});

test('folder picker keeps a local source without loading a separate file list', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [{ name: 'first.fit', path: 'C:/frames/first.fit' }] });
    throw new Error(`Unexpected request: ${path}`);
  });
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const host = { ...app, canvas: { read_only: false, selectOnly: false }, registerExtension } as unknown as ComfyApp;
  let element: HTMLElement;
  let options: { getValue: () => string; setValue: (value: string) => void };
  const node = {
    graph: { change: vi.fn() }, size: [300, 200], setSize: vi.fn(), computeSize: () => [300, 200],
    addDOMWidget(name: string, _type: string, el: HTMLElement, opts: typeof options) {
      element = el; options = opts; document.body.append(el);
      return { name, element: el, node: this, onRemove: vi.fn(), get value() { return opts.getValue(); },
        set value(value: string) { opts.setValue(value); } };
    },
  };
  registerFitsSource(host);
  const widget = registerExtension.mock.calls[0][0].getCustomWidgets!(host).ASTRO_FOLDER_SOURCE(node as never, 'source', {} as never, host).widget;
  options!.setValue('C:/frames');
  await vi.waitFor(() => expect(element!.querySelector<HTMLInputElement>('input[readonly]')?.value).toBe('C:/frames'));
  expect(element!.querySelector('.ap-source-files')).toBeNull();
  expect(app.api.fetchApi.mock.calls.some(([path]) => String(path).includes('/storage/directories'))).toBe(false);
  expect(element!.querySelector('[role=combobox]')).toBeNull();
  expect(app.api.fetchApi.mock.calls.some(([path]) => String(path).includes('/library/import-groups'))).toBe(false);
  widget.onRemove?.(); element!.remove();
});

test('folder picker shows a registered collection folder without loading a file list', async () => {
  const id = '00000000-0000-4000-8000-000000000002';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.includes('/library/import-groups')) return Response.json({
      items: ['Group_10', 'Group_2', 'Group_1'].map((name, index) => ({
        id: index === 0 ? id : crypto.randomUUID(), name, frame_type: 'light', available: true, revision: 1, count: 1,
        workspaces: [{ id: 'd', name: 'Disk D', count: 1 }],
      })), next: null,
    });
    if (path.includes('/storage/collection-folder/')) return Response.json({ path: 'C:/library/Group' });
    throw new Error(`Unexpected request: ${path}`);
  });
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const host = { ...app, canvas: { read_only: false, selectOnly: false }, registerExtension } as unknown as ComfyApp;
  let element: HTMLElement;
  let options: { getValue: () => string; setValue: (value: string) => void };
  const node = {
    graph: { change: vi.fn() }, size: [300, 200], setSize: vi.fn(), computeSize: () => [300, 200],
    addDOMWidget(name: string, _type: string, el: HTMLElement, opts: typeof options) {
      element = el; options = opts; document.body.append(el);
      return { name, element: el, node: this, onRemove: vi.fn(), get value() { return opts.getValue(); },
        set value(value: string) { opts.setValue(value); } };
    },
  };
  registerFitsSource(host);
  const widget = registerExtension.mock.calls[0][0].getCustomWidgets!(host).ASTRO_FOLDER_SOURCE(node as never, 'source', {} as never, host).widget;
  options!.setValue(id);
  await vi.waitFor(() => expect(element!.textContent).toContain('Group_10'));
  await page.getByRole('combobox').click();
  await vi.waitFor(() => expect([...document.querySelectorAll('[role=option]')].map(option => option.textContent?.trim()))
    .toEqual(['Group_1', 'Group_2', 'Group_10']));
  await userEvent.keyboard('{Escape}');
  expect(options!.getValue()).toBe(id);
  await page.getByRole('button', { name: 'Local', exact: true }).click();
  await vi.waitFor(() => expect(element!.querySelector<HTMLInputElement>('input[readonly]')?.value).toBe('C:/library/Group'));
  expect(element!.querySelector('.ap-source-files')).toBeNull();
  expect(element!.querySelector('[role=combobox]')).toBeNull();
  expect(app.api.fetchApi.mock.calls.some(([path]) => String(path).includes('/files?'))).toBe(false);
  widget.onRemove?.(); element!.remove();
});

test('extract picker selects registered collection members', async () => {
  const id = '00000000-0000-4000-8000-000000000002';
  const asset = { id: 'one', revision: 1, name: 'one.fit', size_bytes: 1,
    workspace_id: 'workspace', available: true, attributes: {} };
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/node-components/widgets')) return selectionBindings();
    if (path.endsWith('/node-components/preview')) return Response.json({ frames: [asset, { ...asset, id: 'two', name: 'two.fit' }] });
    throw new Error(`Unexpected request: ${path}`);
  });
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const host = { ...app, canvas: { read_only: false, selectOnly: false }, registerExtension } as unknown as ComfyApp;
  let element: HTMLElement;
  let options: { getValue: () => string; setValue: (value: string) => void };
  const node = {
    graph: { change: vi.fn() }, size: [300, 200], setSize: vi.fn(), computeSize: () => [300, 200],
    comfyClass: 'AstroPhotoExtractFiles', inputs: [{ name: 'folder_path', type: 'FOLDER_PATH' }],
    getInputNode: () => ({ comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: id }] }),
    getInputLink: () => ({ origin_slot: 0 }),
    addDOMWidget(name: string, _type: string, el: HTMLElement, opts: typeof options) {
      element = el; options = opts; document.body.append(el);
      return { name, element: el, node: this, onRemove: vi.fn(), get value() { return opts.getValue(); },
        set value(value: string) { opts.setValue(value); } };
    },
  };
  registerFitsSource(host);
  const widget = registerExtension.mock.calls[0][0].getCustomWidgets!(host).ASTRO_FILE_SELECTION(node as never, 'selection', {} as never, host).widget;
  await page.getByLabelText('Select files…').click();
  await expect.element(page.getByRole('option', { name: 'one.fit' })).toBeVisible();
  await page.getByRole('option', { name: 'one.fit' }).click();
  await vi.waitFor(() => expect(JSON.parse(options!.getValue())).toEqual(['one.fit']));
  await page.getByRole('option', { name: 'two.fit' }).click();
  await vi.waitFor(() => expect(JSON.parse(options!.getValue())).toEqual(['one.fit', 'two.fit']));
  for (const [name, values] of [['Invert', []], ['Select all', ['one.fit', 'two.fit']], ['Clear', []]] as const) {
    const button = Array.from(element!.querySelectorAll('button')).find(b => b.textContent?.trim() === name);
    expect(button).toBeDefined();
    button!.click();
    await vi.waitFor(() => expect(JSON.parse(options!.getValue())).toEqual(values));
  }
  expect(element!.querySelector<HTMLButtonElement>('[aria-label="Select files…"]')?.textContent).not.toContain('one.fit');
  widget.onRemove?.(); element!.remove();
});

test('a missing file clears its old displayed path while a network error is not called removal', async () => {
  settings.set('Comfy.Locale', 'zh');
  const id = '00000000-0000-4000-8000-000000000002';
  let state: 'ready' | 'offline' | 'removed' = 'ready';
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (state === 'offline') throw new Error('network');
    if (path.includes('/library/assets?')) return Response.json({ items: [], next: null });
    if (state === 'removed') return Response.json({ error: { code: 'ASSET_NOT_FOUND' } }, { status: 404 });
    if (path.includes('/library/assets/')) return Response.json({ id, name: 'image.fit' });
    if (path.includes('/assets/')) return Response.json({ path: 'C:/image.fit' });
    throw new Error(`Unexpected request: ${path}`);
  });
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const host = { ...app, canvas: { read_only: false, selectOnly: false }, registerExtension } as unknown as ComfyApp;
  let element: HTMLElement;
  let options: { getValue: () => string; setValue: (value: string) => void };
  const node = {
    graph: { change: vi.fn() }, size: [300, 200], setSize: vi.fn(), computeSize: () => [300, 200],
    addDOMWidget(name: string, _type: string, el: HTMLElement, opts: typeof options) {
      element = el; options = opts; document.body.append(el);
      return { name, element: el, node: this, onRemove: vi.fn(), get value() { return opts.getValue(); },
        set value(value: string) { opts.setValue(value); } };
    },
  };
  registerFitsSource(host);
  const widget = registerExtension.mock.calls[0][0].getCustomWidgets!(host).ASTRO_FILE_SOURCE(node as never, 'source', {} as never, host).widget;
  expect(element!.querySelector('[role=combobox]')).toBeNull();
  options!.setValue(id);
  await vi.waitFor(() => expect(element!.querySelector('input[readonly]')).toBeNull());
  await page.getByRole('button', { name: '本地', exact: true }).click();
  await vi.waitFor(() => expect(element!.querySelector<HTMLInputElement>('input[readonly]')?.value).toBe('C:/image.fit'));
  expect(element!.textContent).not.toContain('暂无素材文件');
  state = 'offline'; app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await vi.waitFor(() => expect(app.extensionManager.toast.error).toHaveBeenCalledWith('素材加载失败，请重试。', expect.anything()));
  expect(element!.textContent).not.toContain('素材已移除，请重新选择。');
  expect(element!.querySelector<HTMLInputElement>('input[readonly]')?.value).toBe('C:/image.fit');
  state = 'removed'; app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  await vi.waitFor(() => expect(app.extensionManager.toast.warning).toHaveBeenCalledWith('素材已移除，请重新选择。', expect.anything()));
  expect(element!.querySelector<HTMLInputElement>('input[readonly]')?.value).toBe('');
  expect(options!.getValue()).toBe(id);
  widget.onRemove?.(); element!.remove(); settings.delete('Comfy.Locale');
});

test('a saved selection reports and keeps names that left the connected folder', async () => {
  const id = '00000000-0000-4000-8000-000000000002';
  const asset = (name: string) => ({ id: name, revision: 1, name, size_bytes: 1,
    workspace_id: 'workspace', available: true, attributes: {} });
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/node-components/widgets')) return selectionBindings();
    if (path.endsWith('/node-components/preview')) return Response.json({ frames: [asset('kept.fit')] });
    throw new Error(`Unexpected request: ${path}`);
  });
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const host = { ...app, canvas: { read_only: false, selectOnly: false }, registerExtension } as unknown as ComfyApp;
  let options: { getValue: () => string; setValue: (value: string) => void } | undefined;
  const node = {
    graph: { change: vi.fn() }, size: [300, 200], setSize: vi.fn(), computeSize: () => [300, 200],
    comfyClass: 'AstroPhotoExtractFiles', inputs: [{ name: 'folder_path', type: 'FOLDER_PATH' }],
    getInputNode: () => ({ comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: id }] }),
    getInputLink: () => ({ origin_slot: 0 }),
    addDOMWidget(name: string, _type: string, el: HTMLElement, opts: typeof options) {
      options = opts; document.body.append(el);
      return { name, element: el, node: this, onRemove: vi.fn(), get value() { return opts!.getValue(); },
        set value(value: string) { opts!.setValue(value); } };
    },
  };
  registerFitsSource(host);
  const widget = registerExtension.mock.calls[0][0].getCustomWidgets!(host).ASTRO_FILE_SELECTION(node as never, 'selection', {} as never, host).widget;
  options!.setValue(JSON.stringify(['kept.fit', 'gone.fit']));
  (node as typeof node & { onConfigure: (data: unknown) => void }).onConfigure({});
  await vi.waitFor(()=>expect(document.querySelector('.ap-file-selection small[role=status]:last-child')?.parentElement?.textContent ?? document.body.textContent).toContain('gone.fit'));
  expect(JSON.parse(options!.getValue())).toEqual(['kept.fit','gone.fit']);
  expect(node.graph.change).not.toHaveBeenCalled();
  widget.onRemove?.();
});
