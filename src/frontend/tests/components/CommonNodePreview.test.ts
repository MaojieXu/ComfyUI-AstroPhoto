import { afterEach, expect, test, vi } from 'vitest';
import { mountFileNodePreview } from '../../src/node_components/preview/FileNodePreview';
import type { FileNodeWidget } from '../../src/node_components/bindings';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';
import { sourcePath } from '../../src/host/runFileNode';
import { pngResponse } from '../preview';
vi.mock('../../src/host/workflowCache', () => ({
  cacheNode: async () => ({ tab_id: '00000000-0000-4000-8000-000000000001', node_id: '10' }),
  workflowCache: () => undefined,
}));

const mountFileSource = mountFiles('AstroPhotoFileSource', { origin: 'source', source_slot: 0, cached: true }, 'IMAGE_PATH');
const mountFolderSource = mountFiles('AstroPhotoFolderSource', { origin: 'source', source_slot: 0 }, 'FOLDER_PATH');
const mountAggregate = mountFiles('AstroPhotoAggregate');
const mountExtractFiles = mountFiles('AstroPhotoExtractFiles', { port: 'folder_path', cached: true });
const mountCollectResult = mountFiles('AstroPhotoCollectResult', { origin: 'result', result_key: 'astrophoto_asset_id' });

function mountFiles(node_type: string, preview: Partial<FileNodeWidget> = {}, output?: string) {
  return (host: ComfyApp, node: Parameters<typeof mountFileNodePreview>[1]) => {
    if (output) Object.assign(node, { outputs: [{ type: output }] });
    mountFileNodePreview(host, node, {
      node_type, mode: 'files', origin: 'inputs', port: null, source_slot: null,
      result_key: null, cached: false, inspector: { analysis: ['size', 'channels'], parameters: ['stretch_mode', 'linked'] }, ...preview,
    });
  };
}

const mountPreview = {
  AstroPhotoFileSource: mountFileSource,
  AstroPhotoFolderSource: mountFolderSource,
  AstroPhotoAggregate: mountAggregate,
  AstroPhotoExtractFiles: mountExtractFiles,
  AstroPhotoCollectResult: mountCollectResult,
};

afterEach(() => { vi.clearAllMocks(); vi.useRealTimers(); document.body.innerHTML = ''; });

const filePreviewPath = '/astrophoto/v1/node-components/fits-preview';
const filePreview = () => pngResponse({ width: 16, height: 8 });

test.each([
  ['AstroPhotoFileSource', 'C:/source.fit'],
  ['AstroPhotoFolderSource', 'C:/frames/one.fit'],
  ['AstroPhotoAggregate', 'C:/frames/one.fit'],
  ['AstroPhotoExtractFiles', 'C:/frames/one.fit'],
  ['AstroPhotoCollectResult', '00000000-0000-4000-8000-000000000001'],
])('%s previews its selected input or collected result', async (id, expected) => {
  vi.useFakeTimers();
  const requests: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [
      { name: 'one.fit', path: 'C:/frames/one.fit' }, { name: 'two.fit', path: 'C:/frames/two.fit' },
    ] });
    if (path === filePreviewPath) {
      requests.push(JSON.parse(String(request.body)));
      return filePreview();
    }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(`Unexpected request: ${path}`);
  });
  const container = document.body.appendChild(document.createElement('div'));
  const upstream = { id: 1, comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/frames' }] };
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const node = {
    id: 2, comfyClass: id, title: 'Test', path: id === 'AstroPhotoFileSource' ? 'C:/source.fit' : 'C:/frames',
    graph: {}, inputs: [{ name: 'folder_path', type: 'FOLDER_PATH' }], widgets: [{ name: 'source', type: 'astrophoto-source', value: id === 'AstroPhotoFileSource' ? 'C:/source.fit' : 'C:/frames' }, { name: 'selection', value: '["two.fit"]' }], size: [300, 300],
    getInputLink: () => ({ origin_slot: 0 }), getInputNode: () => upstream,
    setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) {
      container.append(element); return Object.assign(widget, { name, element, node: this });
    },
    onExecuted: undefined as ((output: unknown) => void) | undefined,
  };
  mountPreview[id as keyof typeof mountPreview](app as unknown as ComfyApp, node as never);
  if (id === 'AstroPhotoCollectResult') node.onExecuted?.({ astrophoto_asset_id: [expected] });
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({
    image_path: expected, display_factor: 2,
  }));
  await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  widget.onRemove();
});

test.each(['C:/frames', '00000000-0000-4000-8000-000000000003'])(
  'folder preview selects another file for source %s', async source => {
    vi.useFakeTimers();
    const requests: string[] = [];
    app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
      if (path.includes('/storage/collection-folder/')) return Response.json({ path: 'C:/frames' });
      if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [
        { name: 'one.fit', path: 'C:/frames/one.fit' }, { name: 'two.fit', path: 'C:/frames/two.fit' },
      ] });
      if (path === filePreviewPath) { requests.push(JSON.parse(String(request.body)).image_path); return filePreview(); }
      if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
      throw new Error(`Unexpected request: ${path}`);
    });
    const container = document.body.appendChild(document.createElement('div'));
    const widget = { onRemove: vi.fn() as () => void };
    const node = { id: 8, comfyClass: 'AstroPhotoFolderSource', title: 'Folder', graph: {}, inputs: [],
      widgets: [{ name: 'source', type: 'astrophoto-source', value: source }], size: [300, 300], setSize: vi.fn(),
      computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
      addDOMWidget(name: string, _type: string, element: HTMLElement) {
        container.append(element); return Object.assign(widget, { name, element, node: this });
      } };
    mountFolderSource(app as unknown as ComfyApp, node as never);
    try {
      container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
      await vi.advanceTimersByTimeAsync(500);
      await vi.waitFor(() => expect(requests.at(-1)).toBe('C:/frames/one.fit'));
      container.querySelector<HTMLButtonElement>('#common-preview-8')!.dispatchEvent(
        new PointerEvent('pointerdown', { bubbles: true, button: 0, pointerType: 'mouse' }));
      await vi.waitFor(() => expect([...document.querySelectorAll('[role="option"]')].some(item => item.textContent?.includes('two.fit'))).toBe(true));
      const option = [...document.querySelectorAll<HTMLElement>('[role="option"]')].find(item => item.textContent?.includes('two.fit'))!;
      option.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, pointerType: 'mouse' }));
      option.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0, pointerType: 'mouse' }));
      await vi.advanceTimersByTimeAsync(500);
      await vi.waitFor(() => expect(requests.at(-1)).toBe('C:/frames/two.fit'));
    } finally { widget.onRemove(); }
  },
);

function mountFilePreview(folder = false) {
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const node = {
    id: 10, comfyClass: folder ? 'AstroPhotoFolderSource' : 'AstroPhotoFileSource', title: 'Source', graph: { change: vi.fn() }, inputs: [],
    widgets: [{ name: 'source', type: 'astrophoto-source', value: folder ? 'C:/frames' : 'C:/a.fit' }], size: [300, 300],
    setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) {
      container.append(element); return Object.assign(widget, { name, element, node: this });
    },
  };
  (folder ? mountFolderSource : mountFileSource)(app as unknown as ComfyApp, node as never);
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  return { node, container, widget };
}

test('file preview saves the display switch and requests a fresh rendering', async () => {
  vi.useFakeTimers();
  const requests: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path === filePreviewPath) { requests.push(JSON.parse(String(request.body))); return filePreview(); }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { node, container, widget } = mountFilePreview();
  try {
    await vi.advanceTimersByTimeAsync(500);
    await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ display_factor: 2, display_stretch_mode: 'normal' }));
    const toggle = container.querySelector<HTMLButtonElement>('button[aria-pressed]')!;
    toggle.click();
    await vi.advanceTimersByTimeAsync(500);
    await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ display_stretch_mode: 'none' }));
    expect(node.graph.change).toHaveBeenCalled();
    expect((node as typeof node & { properties: Record<string, unknown> }).properties.astrophoto_preview_stretch_mode).toBe('none');
  } finally { widget.onRemove(); }
});

test('switching a source clears and releases the old image while the new preview is pending', async () => {
  vi.useFakeTimers();
  const revoke = vi.spyOn(URL, 'revokeObjectURL');
  let pending = false;
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path === filePreviewPath) {
      if (pending) return new Promise((_, reject) => request.signal!.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true }));
      return filePreview();
    }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { node, container, widget } = mountFilePreview();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  const old = container.querySelector('img')!.src;
  pending = true;
  node.widgets[0].value = 'C:/b.fit';
  await vi.advanceTimersByTimeAsync(500);
  expect(container.querySelector('img')).toBeNull();
  expect(revoke).toHaveBeenCalledWith(old);
  widget.onRemove();
  revoke.mockRestore();
});

test('changing to a slow asset clears the previous image before its path resolves', async () => {
  vi.useFakeTimers();
  const asset = '00000000-0000-4000-8000-000000000003';
  let resolvePath!: (response: Response) => void;
  const requests: string[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.includes('/assets/' + asset + '/path')) return new Promise(resolve => { resolvePath = resolve; });
    if (path === filePreviewPath) { requests.push(JSON.parse(String(request.body)).image_path); return filePreview(); }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { node, container, widget } = mountFilePreview();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  node.widgets[0].value = asset;
  await vi.advanceTimersByTimeAsync(500);
  expect(container.querySelector('img')).toBeNull();
  expect(requests).toEqual(['C:/a.fit']);
  resolvePath(Response.json({ path: 'C:/b.fit' }));
  await vi.waitFor(() => expect(requests.at(-1)).toBe('C:/b.fit'));
  widget.onRemove();
});

test('a preview request failure is shown in the file widget', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async path => {
    if (path === filePreviewPath) return Response.json({ error: { code: 'SOURCE_NOT_FOUND' } }, { status: 404 });
    throw new Error(path);
  });
  const { container, widget } = mountFilePreview();
  try {
    await vi.advanceTimersByTimeAsync(500);
    await vi.waitFor(() => expect(container.querySelector('[role="status"]')?.textContent).toBeTruthy());
    expect(container.querySelector('img')).toBeNull();
  } finally { widget.onRemove(); }
});

test('the viewer compares the stretched result with the unstretched frame', async () => {
  vi.useFakeTimers();
  let requests = 0;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === filePreviewPath) { requests++; return filePreview(); }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { container, widget } = mountFilePreview();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  container.querySelector<HTMLButtonElement>('button[aria-haspopup="dialog"]')!.click();
  await vi.advanceTimersByTimeAsync(500);
  const dialog = document.querySelector('.ap-inspector')!;
  await vi.waitFor(()=>expect(dialog.querySelectorAll('.ap-inspector-pane')).toHaveLength(2));
  expect(dialog.querySelectorAll('.ap-inspector-pane img')).toHaveLength(2);
  expect(requests).toBe(2);
  dialog.querySelector<HTMLButtonElement>('header button')!.click();
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  container.querySelector<HTMLButtonElement>('button[aria-haspopup="dialog"]')!.click();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(document.querySelectorAll('.ap-inspector-pane img')).toHaveLength(2));
  expect(requests).toBe(2);
  widget.onRemove();
});

test('upstream execution refreshes a folder even when the output path is unchanged', async () => {
  vi.useFakeTimers();
  let name = 'one.fit';
  const requested: string[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [{ name, path: 'C:/frames/' + name }] });
    if (path === filePreviewPath) { requested.push(JSON.parse(String(request.body)).image_path); return filePreview(); }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const source = { id: 33, comfyClass: 'AstroPhotoAggregate', widgets: [] };
  const output = { astrophoto_paths: ['C:/frames'], astrophoto_aggregate_count: [1] };
  const host = { ...app, nodeOutputs: { '33': output } } as unknown as ComfyApp;
  const node = { id: 44, title: 'Extract', comfyClass: 'AstroPhotoExtractFiles', graph: {}, inputs: [{ name: 'folder_path', type: 'FOLDER_PATH' }],
    widgets: [{ name: 'selection', value: '["one.fit","two.fit"]' }], size: [300, 300],
    getInputLink: () => ({ origin_slot: 0 }), getInputNode: () => source,
    setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) { container.append(element); return Object.assign(widget, { name, element, node: this }); },
  };
  mountExtractFiles(host, node as never);
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(requested.at(-1)).toBe('C:/frames/one.fit'));
  name = 'two.fit';
  output.astrophoto_aggregate_count = [2];
  app.api.dispatchEvent(new CustomEvent('executed', { detail: { node: '33' } }));
  await vi.advanceTimersByTimeAsync(1200);
  await vi.waitFor(() => expect(requested.at(-1)).toBe('C:/frames/two.fit'));
  expect(requested).toHaveLength(2);
  widget.onRemove();
});

test('a subgraph result cannot resolve to a root node with the same local id', async () => {
  const source = { id: 7, comfyClass: 'ExampleNode', graph: { id: 'subgraph-id', isSubgraph: true } };
  const host = { ...app, nodeOutputs: { '7': { astrophoto_paths: ['C:/wrong.fit'] },
    'subgraph-id:7': { astrophoto_paths: ['C:/correct.fit'] } } } as unknown as ComfyApp;
  expect(await sourcePath(host, source as never, 'IMAGE_PATH', 0)).toBe('C:/correct.fit');
});

test('host executing event refreshes a source whose path has not changed', async () => {
  vi.useFakeTimers();
  let requests = 0;
  app.api.fetchApi.mockImplementation(async (path: string, request?: RequestInit) => {
    if (path === filePreviewPath) { requests++; return filePreview(); }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { container, widget } = mountFilePreview();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  app.api.dispatchEvent(new CustomEvent('executing', { detail: '10' }));
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(requests).toBe(2));
  widget.onRemove();
});

test('the detail window switches the previewed file of a folder', async () => {
  vi.useFakeTimers();
  const requests: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request?: RequestInit) => {
    if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [
      { name: 'one.fit', path: 'C:/frames/one.fit' }, { name: 'two.fit', path: 'C:/frames/two.fit' },
    ] });
    if (path === filePreviewPath) { requests.push(JSON.parse(String(request?.body))); return filePreview(); }
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(`Unexpected request: ${path}`);
  });
  const { container, widget } = mountFilePreview(true);
  try {
    await vi.advanceTimersByTimeAsync(500);
    await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ image_path: 'C:/frames/one.fit' }));
    container.querySelector<HTMLButtonElement>('button[aria-haspopup="dialog"]')!.click();
    await vi.advanceTimersByTimeAsync(500);
    const select = document.querySelector<HTMLElement>('.ap-inspector-files [role="combobox"]')!;
    select.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, pointerType: 'mouse' }));
    await vi.waitFor(() => expect([...document.querySelectorAll('[role="option"]')].some(item => item.textContent?.includes('two.fit'))).toBe(true));
    const option = [...document.querySelectorAll<HTMLElement>('[role="option"]')].find(item => item.textContent?.includes('two.fit'))!;
    option.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, pointerType: 'mouse' }));
    option.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0, pointerType: 'mouse' }));
    await vi.advanceTimersByTimeAsync(500);
    await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ image_path: 'C:/frames/two.fit' }));
  } finally { widget.onRemove(); }
});
