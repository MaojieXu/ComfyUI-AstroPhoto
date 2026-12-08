import { expect, test, vi } from 'vitest';
import { mountFileNodePreview } from '../../src/node_components/preview/FileNodePreview';
import type { FileNodeWidget } from '../../src/node_components/bindings';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';
import { workflowCache } from '../../src/host/workflowCache';

const scope = { tab_id: '00000000-0000-4000-8000-000000000001', node_id: '10' };
const cacheState = vi.hoisted(() => ({ connected: true }));
vi.mock('../../src/host/workflowCache', async () => {
  const { ref } = await import('vue');
  const generation = ref(0);
  return {
    cacheNode: async () => cacheState.connected ? scope : undefined,
    workflowCache: () => ({ generation, resync: () => { generation.value++; } }),
    generation,
  };
});

test('the Core file preview opens from a folded node, uses the configured size, and saves the stretch mode', async () => {
  const canvas = document.createElement('canvas');
  canvas.width = 32;
  canvas.height = 16;
  const png = canvas.toDataURL().split(',')[1];
  const requests: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, options?: RequestInit) => {
    if (!path.endsWith('/node-components/fits-preview')) throw new Error(path);
    requests.push(JSON.parse(String(options?.body)));
    return Response.json({ png, width: 512, height: 256, channels: 1 });
  });
  const { defaultPreviewFactor } = await import('../../src/node_components/preview/settings');
  const previousFactor = defaultPreviewFactor.value;
  defaultPreviewFactor.value = 16;
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { onRemove: () => {}, serialize: true };
  const node = {
    id: 10, comfyClass: 'AstroPhotoFileSource', title: 'Source',
    graph: { change: vi.fn() }, widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/frames/source.fit' }],
    properties: {}, size: [300, 300], setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) {
      container.append(element);
      return Object.assign(widget, { name, element, node: this });
    },
  };
  try {
    Object.assign(node, { outputs: [{ type: 'IMAGE_PATH' }] });
    mountFileNodePreview(app as unknown as ComfyApp, node as never, {
      node_type: 'AstroPhotoFileSource', mode: 'files', origin: 'source', port: 'file_path', source_slot: 0,
      selection: null, result_key: null, cached: true, action: null,
    } satisfies FileNodeWidget);
    const expand = container.querySelector<HTMLButtonElement>('button[aria-expanded]')!;
    expect(expand.getAttribute('aria-expanded')).toBe('false');
    expect(widget.serialize).toBe(false);
    expect(requests).toHaveLength(0);
    container.querySelector<HTMLButtonElement>('button[aria-haspopup="dialog"]')!.click();
    await vi.waitFor(() => expect(document.querySelector('.ap-inspector img')).not.toBeNull());
    expect(requests[0]).toMatchObject({
      image_path: 'C:/frames/source.fit', display_factor: 16, display_stretch_mode: 'normal',
      cache_node: { ...scope, node_type: 'AstroPhotoFileSource' },
    });
    document.querySelector<HTMLButtonElement>('.ap-inspector header button')!.click();
    expand.click();
    await vi.waitFor(() => expect(container.textContent).toContain('32 × 16'));
    const controls = [...container.querySelectorAll<HTMLButtonElement>('button[aria-pressed]')];
    expect(controls).toHaveLength(3);
    controls[2].click();
    await vi.waitFor(() => expect(requests.at(-1)).toMatchObject({ display_stretch_mode: 'strong' }));
    expect(node.properties).toMatchObject({ astrophoto_preview_stretch_mode: 'strong' });
  } finally {
    widget.onRemove();
    defaultPreviewFactor.value = previousFactor;
  }
});

test('a visible file preview retries after its cache connection recovers and resynchronizes after reset', async () => {
  cacheState.connected = false;
  const canvas = document.createElement('canvas');
  const png = canvas.toDataURL().split(',')[1];
  let previewRequests = 0;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (!path.endsWith('/node-components/fits-preview')) throw new Error(path);
    previewRequests++;
    if (previewRequests === 2) return Response.json({ error: { code: 'OPERATION_CANCELLED' } }, { status: 422 });
    return Response.json({ png, width: 300, height: 150, channels: 1 });
  });
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { onRemove: () => {} };
  const node = {
    id: 10, comfyClass: 'AstroPhotoFileSource', title: 'Source', graph: { change: vi.fn() },
    widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/frames/source.fit' }], properties: {}, size: [300, 300],
    setSize: vi.fn(), computeSize: () => [300, 300], setDirtyCanvas: vi.fn(),
    addDOMWidget(name: string, _type: string, element: HTMLElement) {
      container.append(element);
      return Object.assign(widget, { name, element, node: this });
    },
  };
  try {
    Object.assign(node, { outputs: [{ type: 'IMAGE_PATH' }] });
    mountFileNodePreview(app as unknown as ComfyApp, node as never, {
      node_type: 'AstroPhotoFileSource', mode: 'files', origin: 'source', port: 'file_path', source_slot: 0,
      selection: null, result_key: null, cached: true, action: null,
    } satisfies FileNodeWidget);
    container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
    await vi.waitFor(() => expect(container.querySelector('[role="status"]')?.textContent).toContain('failed'));
    expect(previewRequests).toBe(0);
    cacheState.connected = true;
    const cache = workflowCache(app as unknown as ComfyApp)!;
    cache.generation.value++;
    await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
    expect(previewRequests).toBe(1);
    cache.generation.value++;
    await vi.waitFor(() => expect(previewRequests).toBe(3));
    await vi.waitFor(() => expect(container.querySelector('img')).not.toBeNull());
  } finally {
    cacheState.connected = true;
    widget.onRemove();
  }
});
