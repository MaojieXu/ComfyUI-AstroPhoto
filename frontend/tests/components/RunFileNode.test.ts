import { expect, test, vi } from 'vitest';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '../../src/host/comfy';
import { runFileNode } from '../../src/host/runFileNode';
import { app } from '../host';

const workflow = {
  nodeToNodeLocatorId: (node: { id: number; graph?: { id?: string; isSubgraph?: boolean } }) =>
    node.graph?.isSubgraph ? `${node.graph.id}:${node.id}` : String(node.id),
  nodeLocatorIdToNodeExecutionId: (locatorId: string) => locatorId,
};

test('copy button submits only the target with resolved upstream values', async () => {
  const queue = vi.fn().mockResolvedValue({ prompt_id: 'task' });
  const rootGraph = { id: 'root' };
  const host = {
    api: { queuePrompt: queue },
    rootGraph,
    extensionManager: { workflow },
    graphToPrompt: vi.fn().mockResolvedValue({ workflow: {}, output: {
      '9': { class_type: 'AstroPhotoAggregate', inputs: { 'files.file0': ['1', 0], 'folders.folder0': ['2', 0] } },
      '1': { class_type: 'AstroPhotoFileSource', inputs: {} },
      '2': { class_type: 'AstroPhotoFolderSource', inputs: {} },
    } }),
  } as unknown as ComfyApp;
  const sources = [
    { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/one.fit' }] },
    { comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/frames' }] },
  ];
  const node = { id: 9, graph: rootGraph, inputs: [{ name: 'file0', type: 'IMAGE_PATH' }, { name: 'folder0', type: 'FOLDER_PATH' }],
    getInputLink: () => ({}), getInputNode: (index: number) => sources[index] } as unknown as LGraphNode;
  await runFileNode(host, node);
  expect(queue).toHaveBeenCalledWith(0, { workflow: {}, output: { '9': {
    class_type: 'AstroPhotoAggregate', inputs: { 'files.file0': 'C:/one.fit', 'folders.folder0': 'C:/frames' },
  } } }, { partialExecutionTargets: ['9'] });
});

test('copy button rejects a node without connected inputs', async () => {
  const host = { api: { queuePrompt: vi.fn() }, rootGraph: { id: 'root' }, extensionManager: { workflow } } as unknown as ComfyApp;
  const node = { id: 9, inputs: [], getInputLink: () => null } as unknown as LGraphNode;
  await expect(runFileNode(host, node)).rejects.toThrow('SOURCE_UNAVAILABLE');
  expect(host.api.queuePrompt).not.toHaveBeenCalled();
});

test('partial execution uses the connected rejection map and rejects an unpublished slot', async () => {
  const queuePrompt = vi.fn().mockResolvedValue({ prompt_id: 'task' });
  const graphToPrompt = vi.fn().mockImplementation(async () => ({
    workflow: {}, output: { '9': { inputs: { image_path: ['2', 2] } } },
  }));
  const rootGraph = { id: 'root' };
  const host = {
    api: { queuePrompt }, graphToPrompt,
    rootGraph,
    extensionManager: { workflow },
    nodeOutputs: { '2': { astrophoto_paths: ['C:/stack.fit', null, 'C:/low.fit', 'C:/high.fit'] } },
  } as unknown as ComfyApp;
  const source = { id: 2, comfyClass: 'AstroPhotoSiril_stack' };
  let slot = 2;
  const node = { id: 9, graph: rootGraph, inputs: [{ name: 'image_path', type: 'IMAGE_PATH' }],
    getInputLink: () => ({ origin_slot: slot }), getInputNode: () => source } as unknown as LGraphNode;
  await runFileNode(host, node);
  expect(queuePrompt.mock.calls[0][1].output['9'].inputs.image_path).toBe('C:/low.fit');
  slot = 1;
  await expect(runFileNode(host, node)).rejects.toThrow('SOURCE_UNAVAILABLE');
  expect(queuePrompt).toHaveBeenCalledTimes(1);
});

test('a node inside a subgraph is submitted with its execution id', async () => {
  const queuePrompt = vi.fn().mockResolvedValue({ prompt_id: 'task' });
  const rootGraph = { id: 'root' };
  const host = {
    api: { queuePrompt },
    rootGraph,
    extensionManager: { workflow },
    graphToPrompt: vi.fn().mockResolvedValue({ workflow: {}, output: {
      '12:9': { class_type: 'AstroPhotoAggregate', inputs: { 'files.file0': ['1', 0] } },
    } }),
  } as unknown as ComfyApp;
  const node = { id: 9, graph: { id: '12', isSubgraph: true },
    inputs: [{ name: 'file0', type: 'IMAGE_PATH' }], getInputLink: () => ({}),
    getInputNode: () => ({ comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/one.fit' }] }),
  } as unknown as LGraphNode;
  await runFileNode(host, node);
  expect(queuePrompt).toHaveBeenCalledWith(0, { workflow: {}, output: { '12:9': {
    class_type: 'AstroPhotoAggregate', inputs: { 'files.file0': 'C:/one.fit' },
  } } }, { partialExecutionTargets: ['12:9'] });
});

test('switching workflows while sources resolve rejects the stale submission', async () => {
  const queuePrompt = vi.fn().mockResolvedValue({ prompt_id: 'task' });
  let resolveSource: ((value: Response) => void) | undefined;
  app.api.fetchApi.mockImplementation(() => new Promise<Response>(resolve => { resolveSource = resolve; }));
  const host = {
    api: { queuePrompt },
    rootGraph: { id: 'root' },
    extensionManager: { workflow },
    graphToPrompt: vi.fn().mockResolvedValue({ workflow: {}, output: { '9': { inputs: {} } } }),
  } as unknown as ComfyApp;
  const source = { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: '8f0f0c3e-1d2a-4b5c-9e8f-000000000001' }] };
  const node = { id: 9, graph: host.rootGraph, inputs: [{ name: 'file0', type: 'IMAGE_PATH' }],
    getInputLink: () => ({}), getInputNode: () => source } as unknown as LGraphNode;
  const pending = runFileNode(host, node);
  await vi.waitFor(() => expect(resolveSource).toBeDefined());
  (host as unknown as { rootGraph: unknown }).rootGraph = { id: 'other' };
  resolveSource!(Response.json({ path: 'C:/one.fit' }));
  await expect(pending).rejects.toThrow('GRAPH_UNAVAILABLE');
  expect(queuePrompt).not.toHaveBeenCalled();
});
