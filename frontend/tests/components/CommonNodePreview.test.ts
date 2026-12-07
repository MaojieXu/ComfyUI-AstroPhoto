import { afterEach, expect, test, vi } from 'vitest';
import { mountCommonNodePreview } from '../../../extension/siril/frontend/CommonNodePreview';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';
import { sourcePath } from '../../src/host/runFileNode';
import { sirilBundle } from '../../../extension/siril/frontend';

afterEach(() => { vi.clearAllMocks(); vi.useRealTimers(); document.body.innerHTML = ''; });

test.each([
  ['AstroPhotoFileSource', 'C:/source.fit'],
  ['AstroPhotoFolderSource', 'C:/frames/one.fit'],
  ['AstroPhotoAggregate', 'C:/frames/one.fit'],
  ['AstroPhotoExtractFiles', 'C:/frames/two.fit'],
  ['AstroPhotoCollectResult', '00000000-0000-4000-8000-000000000001'],
])('%s previews its selected input or collected result', async (id, expected) => {
  vi.useFakeTimers();
  const requests: Record<string, unknown>[] = [];
  const job = '00000000-0000-4000-8000-000000000002';
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [
      { name: 'one.fit', path: 'C:/frames/one.fit' }, { name: 'two.fit', path: 'C:/frames/two.fit' },
    ] });
    if (path.endsWith('/siril/result-preview')) { requests.push(JSON.parse(String(request.body))); return Response.json({ job_id: job }); }
    if (path.includes('/' + job + '?wait=1')) return Response.json({ state: 'ready', before: true, after: true });
    if (path.endsWith('/before') || path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(`Unexpected request: ${path}`);
  });
  const container = document.body.appendChild(document.createElement('div'));
  const upstream = { id: 1, comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', value: 'C:/frames' }] };
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const node = {
    id: 2, comfyClass: id, title: 'Test', path: id === 'AstroPhotoFileSource' ? 'C:/source.fit' : 'C:/frames',
    graph: {}, inputs: [{ type: 'FOLDER_PATH' }], widgets: [{ name: 'source', value: id === 'AstroPhotoFileSource' ? 'C:/source.fit' : 'C:/frames' }, { name: 'selection', value: '["two.fit"]' }], size: [300, 300],
    getInputLink: () => ({ origin_slot: 0 }), getInputNode: () => upstream,
    setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) {
      container.append(element); return Object.assign(widget, { name, element, node: this });
    },
    onExecuted: undefined as ((output: unknown) => void) | undefined,
  };
  mountCommonNodePreview(app as unknown as ComfyApp, node as never, [sirilBundle]);
  if (id === 'AstroPhotoCollectResult') node.onExecuted?.({ astrophoto_asset_id: [expected] });
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ image_path: expected, input_factor: 2 }));
  await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  widget.onRemove();
});

test.each(['C:/frames', '00000000-0000-4000-8000-000000000003'])(
  'folder preview selects another file for source %s', async source => {
    vi.useFakeTimers();
    const requests: string[] = [];
    const job = '00000000-0000-4000-8000-000000000002';
    app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
      if (path.includes('/storage/collection-folder/')) return Response.json({ path: 'C:/frames' });
      if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [
        { name: 'one.fit', path: 'C:/frames/one.fit' }, { name: 'two.fit', path: 'C:/frames/two.fit' },
      ] });
      if (path.endsWith('/siril/result-preview')) { requests.push(JSON.parse(String(request.body)).image_path); return Response.json({ job_id: job }); }
      if (path.includes('/' + job + '?wait=1')) return Response.json({ state: 'ready', after: true });
      if (path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
      if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
      throw new Error(`Unexpected request: ${path}`);
    });
    const container = document.body.appendChild(document.createElement('div'));
    const widget = { onRemove: vi.fn() as () => void };
    const node = { id: 8, comfyClass: 'AstroPhotoFolderSource', title: 'Folder', graph: {}, inputs: [],
      widgets: [{ name: 'source', value: source }], size: [300, 300], setSize: vi.fn(),
      computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
      addDOMWidget(name: string, _type: string, element: HTMLElement) {
        container.append(element); return Object.assign(widget, { name, element, node: this });
      } };
    mountCommonNodePreview(app as unknown as ComfyApp, node as never, [sirilBundle]);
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

function mountFilePreview() {
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const node = {
    id: 10, comfyClass: 'AstroPhotoFileSource', title: 'Source', graph: { change: vi.fn() }, inputs: [],
    widgets: [{ name: 'source', value: 'C:/a.fit' }], size: [300, 300],
    setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) {
      container.append(element); return Object.assign(widget, { name, element, node: this });
    },
  };
  mountCommonNodePreview(app as unknown as ComfyApp, node as never, [sirilBundle]);
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  return { node, container, widget };
}

test('file preview saves the display switch and requests a fresh rendering', async () => {
  vi.useFakeTimers();
  const requests: Record<string, unknown>[] = [];
  const job = '00000000-0000-4000-8000-000000000002';
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/siril/result-preview')) { requests.push(JSON.parse(String(request.body))); return Response.json({ job_id: job }); }
    if (path.includes('?wait=1')) return Response.json({ state: 'ready', after: true, channels: 1, width: 16, height: 8 });
    if (path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { node, container, widget } = mountFilePreview();
  try {
    await vi.advanceTimersByTimeAsync(500);
    await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ input_factor: 2, display_auto_stretch: true }));
    const toggle = container.querySelector<HTMLButtonElement>('button[aria-label="Preview auto stretch"]')!;
    toggle.click();
    await vi.advanceTimersByTimeAsync(500);
    await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ display_auto_stretch: false }));
    expect(node.graph.change).toHaveBeenCalled();
    expect((node as typeof node & { properties: Record<string, unknown> }).properties.astrophoto_preview_auto_stretch).toBe(false);
  } finally { widget.onRemove(); }
});

test('switching a source clears and releases the old image while the new preview is pending', async () => {
  vi.useFakeTimers();
  const job = '00000000-0000-4000-8000-000000000002';
  const revoke = vi.spyOn(URL, 'revokeObjectURL');
  let pending = false;
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/siril/result-preview')) return Response.json({ job_id: job });
    if (path.includes('?wait=1')) {
      if (pending) return new Promise((_, reject) => request.signal!.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true }));
      return Response.json({ state: 'ready', after: true });
    }
    if (path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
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
  const job = '00000000-0000-4000-8000-000000000002';
  const asset = '00000000-0000-4000-8000-000000000003';
  let resolvePath!: (response: Response) => void;
  const requests: string[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.includes('/assets/' + asset + '/path')) return new Promise(resolve => { resolvePath = resolve; });
    if (path.endsWith('/siril/result-preview')) { requests.push(JSON.parse(String(request.body)).image_path); return Response.json({ job_id: job }); }
    if (path.includes('?wait=1')) return Response.json({ state: 'ready', after: true });
    if (path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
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

test.each([
  ['SIRIL_DISABLED', 'Siril is disabled'],
  ['SIRIL_NOT_CONFIGURED', 'Siril is not configured'],
  ['SIRIL_NOT_FOUND', 'Siril was not found'],
  ['SIRIL_REVALIDATION_REQUIRED', 'The Siril executable changed. Verify it again.'],
])('reports %s without blaming the file and releases failed preview images', async (code, expected) => {
  vi.useFakeTimers();
  const job = '00000000-0000-4000-8000-000000000002';
  const revoke = vi.spyOn(URL, 'revokeObjectURL');
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/siril/result-preview')) return Response.json({ job_id: job });
    if (path.includes('?wait=1')) return Response.json({ state: 'failed', error: code, before: true });
    if (path.endsWith('/before')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { container, widget } = mountFilePreview();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(container.textContent).toContain(expected));
  expect(revoke).toHaveBeenCalled();
  widget.onRemove();
  revoke.mockRestore();
});

test('the single-image viewer does not request another preview or show an empty before pane', async () => {
  vi.useFakeTimers();
  const job = '00000000-0000-4000-8000-000000000002';
  let requests = 0;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/siril/result-preview')) { requests++; return Response.json({ job_id: job }); }
    if (path.endsWith('/validate')) return Response.json({ valid: true });
    if (path.includes('?wait=1')) return Response.json({ state: 'ready', after: true });
    if (path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const { container, widget } = mountFilePreview();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  container.querySelector<HTMLButtonElement>('.ap-node-compare')!.click();
  await vi.advanceTimersByTimeAsync(500);
  const dialog = document.querySelector('.ap-inspector')!;
  expect(dialog.querySelectorAll('.ap-inspector-pane')).toHaveLength(1);
  expect(dialog.querySelector('.ap-inspector-pane img')).not.toBeNull();
  expect(requests).toBe(1);
  dialog.querySelector<HTMLButtonElement>('header button')!.click();
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  container.querySelector<HTMLButtonElement>('.ap-node-compare')!.click();
  await vi.advanceTimersByTimeAsync(500);
  await vi.waitFor(() => expect(document.querySelector('.ap-inspector-pane img')).not.toBeNull());
  expect(requests).toBe(1);
  widget.onRemove();
});

test('upstream execution refreshes a folder even when the output path is unchanged', async () => {
  vi.useFakeTimers();
  const job = '00000000-0000-4000-8000-000000000002';
  let name = 'one.fit';
  const requested: string[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.includes('/storage/directories')) return Response.json({ path: 'C:/frames', parent: 'C:/', directories: [], files: [{ name, path: 'C:/frames/' + name }] });
    if (path.endsWith('/siril/result-preview')) { requested.push(JSON.parse(String(request.body)).image_path); return Response.json({ job_id: job }); }
    if (path.includes('?wait=1')) return Response.json({ state: 'ready', after: true });
    if (path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
    if (path.endsWith('/cancel') || path.includes('/node-results/')) return Response.json({});
    throw new Error(path);
  });
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const source = { id: 33, comfyClass: 'AstroPhotoAggregate', widgets: [] };
  const output = { astrophoto_paths: ['C:/frames'], astrophoto_aggregate_count: [1] };
  const host = { ...app, nodeOutputs: { '33': output } } as unknown as ComfyApp;
  const node = { id: 44, title: 'Extract', comfyClass: 'AstroPhotoExtractFiles', graph: {}, inputs: [{ type: 'FOLDER_PATH' }],
    widgets: [{ name: 'selection', value: '["one.fit","two.fit"]' }], size: [300, 300],
    getInputLink: () => ({ origin_slot: 0 }), getInputNode: () => source,
    setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) { container.append(element); return Object.assign(widget, { name, element, node: this }); },
  };
  mountCommonNodePreview(host, node as never);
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
  const source = { id: 7, comfyClass: 'SirilNode', graph: { id: 'subgraph-id', isSubgraph: true } };
  const host = { ...app, nodeOutputs: { '7': { astrophoto_paths: ['C:/wrong.fit'] },
    'subgraph-id:7': { astrophoto_paths: ['C:/correct.fit'] } } } as unknown as ComfyApp;
  expect(await sourcePath(host, source as never, 'IMAGE_PATH', 0)).toBe('C:/correct.fit');
});

test('host executing event refreshes a source whose path has not changed', async () => {
  vi.useFakeTimers();
  const job = '00000000-0000-4000-8000-000000000002';
  let requests = 0;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/siril/result-preview')) { requests++; return Response.json({ job_id: job }); }
    if (path.includes('?wait=1')) return Response.json({ state: 'ready', after: true });
    if (path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }), { headers: { 'content-type': 'image/png' } });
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
