import { afterEach, expect, test, vi } from 'vitest';
import { page } from 'vitest/browser';
import { registerDeclaredPreviews } from '../../src/node_components/preview/declaredPreview';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';

type Extension = Parameters<ComfyApp['registerExtension']>[0];
type HostNode = Parameters<NonNullable<Extension['nodeCreated']>>[0];
let cleanup: (() => void) | undefined;
afterEach(() => { cleanup?.(); cleanup = undefined; vi.useRealTimers(); });

test('registered node capability mounts a reusable session-only preview', async () => {
  vi.useFakeTimers();
  const requests: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/previews/nodes')) return Response.json({ nodes: [{ node_type: 'AstroPhotoTest', trigger: 'parameter_change', source_input: 'image_path', parameters: ['strength'] }] });
    if (path.endsWith('/previews/nodes/AstroPhotoTest')) {
      requests.push(JSON.parse(String(request.body)));
      return Response.json({ before_png: 'YQ==', after_png: 'Yg==' });
    }
    throw new Error(`Unexpected request ${path}`);
  });
  const container = document.body.appendChild(document.createElement('div'));
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const graph = { change: vi.fn() };
  const host = { ...app, registerExtension, canvas: { setDirty: vi.fn() } } as unknown as ComfyApp;
  const widget = { onRemove: vi.fn() as () => void };
  const source = { id: 9, comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/source.fit' }] };
  const node = {
    id: 4, graph, comfyClass: 'AstroPhotoTest', title: 'Test', inputs: [{ name: 'image_path' }],
    widgets: [{ name: 'strength', value: 2 }], properties: {},
    getInputNode: () => source, getInputLink: () => ({ origin_slot: 0 }),
    setSize: vi.fn(), computeSize: () => [300, 100],
    addDOMWidget: (name: string, _kind: string, element: HTMLElement) => {
      container.append(element);
      return Object.assign(widget, { name, node, element });
    },
  };
  registerDeclaredPreviews(host, []);
  await registerExtension.mock.calls[0][0].nodeCreated?.(node as unknown as HostNode, host);
  cleanup = () => { widget.onRemove(); container.remove(); };
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  await vi.advanceTimersByTimeAsync(800);
  expect(requests).toEqual([{ image_path: 'C:/source.fit', parameters: { strength: 2 }, display_factor: 2, display_linked: true }]);
  const chevron = container.querySelector<HTMLElement>('.icon-\\[lucide--chevron-right\\]')!;
  expect(chevron.closest('button')!.getAttribute('aria-expanded')).toBe('true');
  expect(getComputedStyle(chevron).transform).toBe('matrix(0, 1, -1, 0, 0, 0)');
  await page.elementLocator(container).getByRole('combobox', { name: 'Preview resolution' }).click();
  await page.getByRole('option', { name: '1/8', exact: true }).click();
  await page.elementLocator(container).getByRole('button', { name: 'Link RGB channels' }).click();
  await vi.advanceTimersByTimeAsync(800);
  expect(requests.at(-1)).toMatchObject({ display_factor: 8, display_linked: false });
  expect(graph.change).not.toHaveBeenCalled();
  expect(node.properties).toEqual({});
});

test('a disconnected or failed preview clears the previous image', async () => {
  vi.useFakeTimers();
  let connected = true;
  let failing = false;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/previews/nodes')) return Response.json({ nodes: [{ node_type: 'AstroPhotoTest', trigger: 'parameter_change', source_input: 'image_path', parameters: [] }] });
    if (path.endsWith('/previews/nodes/AstroPhotoTest')) {
      return failing ? Response.json({ error: { code: 'PREVIEW_FAILED' } }, { status: 422 })
        : Response.json({ before_png: 'YQ==', after_png: 'Yg==' });
    }
    throw new Error(`Unexpected request ${path}`);
  });
  const container = document.body.appendChild(document.createElement('div'));
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const source = { id: 9, comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/source.fit' }] };
  const node = {
    id: 4, graph: { change: vi.fn() }, comfyClass: 'AstroPhotoTest', title: 'Test', inputs: [{ name: 'image_path' }],
    widgets: [], properties: {},
    getInputNode: () => connected ? source : null, getInputLink: () => connected ? { origin_slot: 0 } : null,
    setSize: vi.fn(), computeSize: () => [300, 100],
    addDOMWidget: (name: string, _kind: string, element: HTMLElement) => {
      container.append(element);
      return Object.assign({ onRemove: vi.fn() as () => void }, { name, node, element });
    },
  } as unknown as HostNode & Record<string, unknown>;
  registerDeclaredPreviews({ ...app, registerExtension, canvas: { setDirty: vi.fn() } } as unknown as ComfyApp, []);
  await registerExtension.mock.calls[0][0].nodeCreated?.(node, { ...app } as unknown as ComfyApp);
  try {
    container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
    await vi.advanceTimersByTimeAsync(800);
    expect(container.querySelector('img')).not.toBeNull();
    connected = false;
    container.querySelector<HTMLButtonElement>('button[aria-label="Refresh"]')!.click();
    await vi.advanceTimersByTimeAsync(800);
    expect(container.querySelector('img')).toBeNull();
    expect(container.textContent).toContain('No image available');
    connected = true;
    failing = true;
    container.querySelector<HTMLButtonElement>('button[aria-label="Refresh"]')!.click();
    await vi.advanceTimersByTimeAsync(800);
    expect(container.querySelector('img')).toBeNull();
    expect(container.textContent).toContain('Preview failed');
  } finally {
    container.remove();
  }
});
