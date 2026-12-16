import { describe, expect, it, vi } from 'vitest';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';
import { registerNodeComponents } from '../../src/node_components';

vi.mock('../../src/host/extensionIdentity',()=>({extensionModuleName:()=> 'custom_nodes.AstroPhoto'}));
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
  const file = { direction: 'output', port: 'file_path' };
  const definition = {
    inputs: [], extra_inputs: [], outputs: [{id: file.port, type: 'IMAGE_PATH'}], parameters: [],
    components: [{type: 'Preview', id: 'file', default: file, sources: [file]}],
  };
  return Response.json({nodes: [{node_type: 'AstroPhotoFileSource', mode: 'declared', definition, zh: definition}]});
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
});
