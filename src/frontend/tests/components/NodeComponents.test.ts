import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { createI18n } from 'vue-i18n';
import { describe, expect, it, vi } from 'vitest';
import { ImagePreview } from '../../src/node_components/preview/ImagePreview';
import { PointSelect } from '../../src/node_components/preview/PointSelect';
import { RectangleSelect } from '../../src/node_components/preview/RectangleSelect';
import { mountNodeWidgets, outputPreviewUrl } from '../../src/node_components/preview/mountNodeWidgets';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';
import { registerNodeComponents } from '../../src/node_components';
import { pngResponse } from '../preview';

vi.mock('../../src/host/extensionIdentity',()=>({extensionModuleName:()=> 'custom_nodes.AstroPhoto'}));
const i18n = createI18n({ legacy: false, locale: 'en', messages: { en: {
  nodePreview: { preview: 'Preview' },
  nodeComponents: { rectangle: 'Select region', point: 'Select point' },
} } });
const image = { width: 800, height: 400 };

function bindingFixture() {
  type Extension = Parameters<ComfyApp['registerExtension']>[0];
  type Node = Parameters<NonNullable<Extension['nodeCreated']>>[0];
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const connection = new EventTarget();
  const host = {
    ...app, registerExtension,
    api: { ...app.api, addEventListener: connection.addEventListener.bind(connection) },
  } as unknown as ComfyApp;
  const widget = { onRemove: () => {} };
  const node = {
    id: 1, comfyClass: 'AstroPhotoFileSource', graph: null as object | null,
    size: [300, 120], computeSize: () => [300, 120], setSize: vi.fn(), setDirtyCanvas: vi.fn(),
    onRemoved: vi.fn(),
    removeWidget: vi.fn(widget=>widget.onRemove()),
    addDOMWidget: vi.fn((name: string, _type: string, element: HTMLElement) => ({ ...widget, name, element, node })),
  };
  registerNodeComponents(host);
  const extension = registerExtension.mock.calls.map(([value]) => value)
    .find(value => value.name === 'AstroPhoto.NodeComponents')!;
  extension.beforeRegisterNodeDef?.({}, {name:node.comfyClass,python_module:"custom_nodes.AstroPhoto"});
  return { connection, node, create: () => extension.nodeCreated!(node as unknown as Node) };
}

function fileBindingResponse() {
  return Response.json({ nodes: [{
    node_type: 'AstroPhotoFileSource', mode: 'files', origin: 'source', port: 'file_path',
    source_slot: 0, selection: null, result_key: null, cached: true, inspector: { analysis: ['size', 'channels'], parameters: ['stretch_mode', 'linked'] },
  }] });
}

describe('shared node components', () => {
  it('retries a failed declaration for the existing node on reconnect and only mounts once', async () => {
    const { connection, node, create } = bindingFixture();
    let attempts = 0;
    const fetchApi = app.api.fetchApi.mockImplementation(async (path: string) => {
      if (path === '/astrophoto/v1/diagnostics/frontend-errors') return new Response(null, { status: 202 });
      if (++attempts === 1) throw new Error('offline');
      return fileBindingResponse();
    });
    try {
      await create();
      node.graph = {};
      expect(node.addDOMWidget.mock.calls[0][0]).toBe('astrophoto_retry');
      connection.dispatchEvent(new Event('reconnected'));
      connection.dispatchEvent(new Event('reconnected'));
      await vi.waitFor(() => expect(node.addDOMWidget).toHaveBeenCalledTimes(2));
      await create();
      expect(attempts).toBe(2);
      expect(node.addDOMWidget).toHaveBeenCalledTimes(2);
    } finally {
      node.addDOMWidget.mock.results.at(-1)?.value.onRemove();
      fetchApi.mockReset();
    }
  });

  it('discards a delayed declaration when the node has already been removed', async () => {
    const { connection, node, create } = bindingFixture();
    const previous = node.onRemoved;
    let finish!: (value: Response) => void;
    const fetchApi = app.api.fetchApi.mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
    try {
      const pending = create();
      node.graph = {};
      node.onRemoved();
      node.graph = null;
      finish(fileBindingResponse());
      await pending;
      connection.dispatchEvent(new Event('reconnected'));
      expect(previous).toHaveBeenCalledOnce();
      expect(node.onRemoved).toBe(previous);
      expect(node.addDOMWidget).not.toHaveBeenCalled();
      expect(fetchApi).toHaveBeenCalledTimes(1);
    } finally {
      fetchApi.mockReset();
    }
  });

  it('displays the temporary image received from a declared output', () => {
    const host = { api: { apiURL: (route: string) => '/proxy/api' + route } } as ComfyApp;
    const src = outputPreviewUrl(host, {
      astrophoto_preview_images: [{ filename: 'average.png', subfolder: '', type: 'temp' }],
    });
    const view = mount(ImagePreview, { props: { src }, global: { plugins: [i18n] } });
    expect(view.get('img').attributes('src')).toBe('/proxy/api/view?filename=average.png&subfolder=&type=temp');
    view.unmount();
  });

  it('mounts a declared preview and consumes the node execution reply', async () => {
    const element = document.createElement('div');
    const widget = { element, name: 'preview', serialize: true, onRemove: () => undefined };
    const original = vi.fn();
    const node = { addDOMWidget: vi.fn((_name, _type, content: HTMLElement) => {
      widget.element = content;
      return { ...widget, node };
    }), onExecuted: original };
    const host = { ...app, api: { ...app.api, apiURL: (route: string) => '/api' + route } } as unknown as ComfyApp;
    mountNodeWidgets(host, node as unknown as Parameters<typeof mountNodeWidgets>[1], {
      node_type: 'AstroPhotoAverageImages', mode: 'output', port: 'image', point: null, rectangle: null,
    });
    const output = { astrophoto_preview_images: [{ filename: 'average.png', subfolder: '', type: 'temp' }] };
    node.onExecuted(output);
    await nextTick();
    expect(original).toHaveBeenCalledWith(output);
    expect(widget.element.querySelector('img')?.getAttribute('src')).toContain('/api/view?filename=average.png');
    node.addDOMWidget.mock.results[0].value.onRemove();
    expect(node.onExecuted).toBe(original);
  });

  it('writes point and rectangle selections in original pixels', async () => {
    const onPoint = vi.fn();
    const point = mount(PointSelect, { props: { image, onSelect: onPoint }, global: { plugins: [i18n] } });
    Object.defineProperty(point.element, 'getBoundingClientRect', { value: () => new DOMRect(10, 20, 200, 100) });
    point.element.dispatchEvent(new PointerEvent('pointerup', { button: 0, clientX: 60, clientY: 45 }));
    expect(onPoint).toHaveBeenCalledWith({ x: 200, y: 100 });
    point.unmount();

    const onRectangle = vi.fn();
    const rectangle = mount(RectangleSelect, { props: { image, onSelect: onRectangle }, global: { plugins: [i18n] } });
    Object.defineProperty(rectangle.element, 'getBoundingClientRect', { value: () => new DOMRect(10, 20, 200, 100) });
    Object.defineProperty(rectangle.element, 'setPointerCapture', { value: () => undefined });
    const pointer = { pointerId: 1, button: 0 };
    rectangle.element.dispatchEvent(new PointerEvent('pointerdown', { ...pointer, clientX: 60, clientY: 45 }));
    rectangle.element.dispatchEvent(new PointerEvent('pointerup', { ...pointer, clientX: 110, clientY: 70 }));
    expect(onRectangle).toHaveBeenCalledWith({ x: 200, y: 100, width: 200, height: 100 });
    rectangle.unmount();
  });

  it('switches one preview between input and output and keeps the selection across execution', async () => {
    const container = document.body.appendChild(document.createElement('div'));
    const widget = { onRemove: () => {} };
    const upstream = { id: 7 };
    const node = {
      id: 8, graph: {}, inputs: [{ name: 'frame' }],
      size: [300, 120], computeSize: () => [300, 120], setSize: vi.fn(),
      getInputLink: () => ({ origin_slot: 0 }),
      getInputNode: () => upstream,
      addDOMWidget: (_name: string, _type: string, element: HTMLElement) => {
        container.append(element);
        return Object.assign(widget, { node, element, name: _name });
      },
      onExecuted: (_output: unknown) => {},
    };
    const revoke = vi.spyOn(URL, 'revokeObjectURL');
    const fetchApi = app.api.fetchApi.mockResolvedValue(pngResponse({ width: 800, height: 400 }));
    const host = {
      ...app, nodeOutputs: { 7: { astrophoto_paths: ['C:/formal.fit'] } },
      api: { ...app.api, fetchApi, apiURL: (route: string) => '/api' + route },
    } as unknown as ComfyApp;
    mountNodeWidgets(host, node as never, {
      node_type: 'Compare', mode: 'both', port: 'frame', output_port: 'image', point: null, rectangle: null,
    });
    const [input, output] = container.querySelectorAll('button');
    const result = (filename: string) => ({ astrophoto_preview_images: [{ filename, subfolder: '', type: 'temp' }] });
    try {
      await vi.waitFor(() => expect(container.querySelector('img')?.src ?? '').toContain('blob:'));
      expect(JSON.parse(fetchApi.mock.calls[0][1].body)).toMatchObject({ image_path: 'C:/formal.fit' });
      node.onExecuted(result('first.png'));
      await nextTick();
      expect(input.getAttribute('aria-pressed')).toBe('true');
      expect(container.querySelector('img')?.src).toContain('blob:');
      output.click();
      await nextTick();
      expect(revoke.mock.calls.some(([url]) => String(url).startsWith('blob:'))).toBe(true);
      expect(container.querySelector('img')?.src).toContain('filename=first.png');
      node.onExecuted(result('second.png'));
      await nextTick();
      expect(output.getAttribute('aria-pressed')).toBe('true');
      expect(container.querySelectorAll('img')).toHaveLength(1);
      expect(container.querySelector('img')?.src).toContain('filename=second.png');

      let inputSignal: AbortSignal | undefined;
      fetchApi.mockImplementationOnce((_path, options: RequestInit) => new Promise((_, reject) => {
        inputSignal = options.signal!;
        inputSignal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
      }));
      input.click();
      await vi.waitFor(() => expect(inputSignal).toBeDefined());
      output.click();
      await vi.waitFor(() => expect(inputSignal?.aborted).toBe(true));
      host.nodeOutputs!['7'] = { astrophoto_paths: ['C:/new-formal.fit'] };
      await new Promise(resolve => window.setTimeout(resolve, 300));
      expect(fetchApi).toHaveBeenCalledTimes(2);
      expect(container.querySelector('img')?.src).toContain('filename=second.png');
    } finally {
      widget.onRemove();
      container.remove();
      fetchApi.mockReset();
    }
  });
});
