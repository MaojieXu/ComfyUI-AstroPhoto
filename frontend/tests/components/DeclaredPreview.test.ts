import { afterEach, expect, test, vi } from 'vitest';
import { page } from 'vitest/browser';
import { registerDeclaredPreviews } from '../../src/host/declaredPreview';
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
  const source = { id: 9, comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', value: 'C:/source.fit' }] };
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
  await page.elementLocator(container).getByRole('combobox', { name: 'Preview resolution' }).click();
  await page.getByRole('option', { name: '1/8', exact: true }).click();
  await page.elementLocator(container).getByRole('button', { name: 'Link RGB channels' }).click();
  await vi.advanceTimersByTimeAsync(800);
  expect(requests.at(-1)).toMatchObject({ display_factor: 8, display_linked: false });
  expect(graph.change).not.toHaveBeenCalled();
  expect(node.properties).toEqual({});
});
