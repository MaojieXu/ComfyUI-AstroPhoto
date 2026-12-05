import { expect, test, vi } from 'vitest';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '../../src/host/comfy';
import { runFileNode } from '../../src/host/runFileNode';

test('copy button submits only the target with resolved upstream values', async () => {
  const queue = vi.fn().mockResolvedValue({ prompt_id: 'task' });
  const host = {
    api: { queuePrompt: queue },
    graphToPrompt: vi.fn().mockResolvedValue({ workflow: {}, output: {
      '9': { class_type: 'AstroPhotoAggregate', inputs: { 'files.file0': ['1', 0], 'folders.folder0': ['2', 0] } },
      '1': { class_type: 'AstroPhotoFileSource', inputs: {} },
      '2': { class_type: 'AstroPhotoFolderSource', inputs: {} },
    } }),
  } as unknown as ComfyApp;
  const sources = [
    { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', value: 'C:/one.fit' }] },
    { comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', value: 'C:/frames' }] },
  ];
  const node = { id: 9, inputs: [{ name: 'file0', type: 'IMAGE_PATH' }, { name: 'folder0', type: 'FOLDER_PATH' }],
    getInputLink: () => ({}), getInputNode: (index: number) => sources[index] } as unknown as LGraphNode;
  await runFileNode(host, node);
  expect(queue).toHaveBeenCalledWith(0, { workflow: {}, output: { '9': {
    class_type: 'AstroPhotoAggregate', inputs: { 'files.file0': 'C:/one.fit', 'folders.folder0': 'C:/frames' },
  } } }, { partialExecutionTargets: ['9'] });
});

test('copy button rejects a node without connected inputs', async () => {
  const host = { api: { queuePrompt: vi.fn() } } as unknown as ComfyApp;
  const node = { inputs: [], getInputLink: () => null } as unknown as LGraphNode;
  await expect(runFileNode(host, node)).rejects.toThrow('SOURCE_UNAVAILABLE');
  expect(host.api.queuePrompt).not.toHaveBeenCalled();
});

test('partial execution uses the connected rejection map and rejects an unpublished slot', async () => {
  const queuePrompt = vi.fn().mockResolvedValue({ prompt_id: 'task' });
  const graphToPrompt = vi.fn().mockImplementation(async () => ({
    workflow: {}, output: { '9': { inputs: { image_path: ['2', 2] } } },
  }));
  const host = {
    api: { queuePrompt }, graphToPrompt,
    extensionManager: { workflow: { nodeToNodeLocatorId: (node: { id: number }) => String(node.id) } },
    nodeOutputs: { '2': { astrophoto_paths: ['C:/stack.fit', null, 'C:/low.fit', 'C:/high.fit'] } },
  } as unknown as ComfyApp;
  const source = { id: 2, comfyClass: 'AstroPhotoSiril_stack' };
  let slot = 2;
  const node = { id: 9, inputs: [{ name: 'image_path', type: 'IMAGE_PATH' }],
    getInputLink: () => ({ origin_slot: slot }), getInputNode: () => source } as unknown as LGraphNode;
  await runFileNode(host, node);
  expect(queuePrompt.mock.calls[0][1].output['9'].inputs.image_path).toBe('C:/low.fit');
  slot = 1;
  await expect(runFileNode(host, node)).rejects.toThrow('SOURCE_UNAVAILABLE');
  expect(queuePrompt).toHaveBeenCalledTimes(1);
});
