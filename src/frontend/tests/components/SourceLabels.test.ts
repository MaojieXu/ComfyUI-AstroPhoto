import { expect, test, vi } from 'vitest';
import { mountCollectLabels } from '../../src/node_components/nodeActions';
import { configureResultScope } from '../../src/host/nodeResultScope';
import type { ComfyApp } from '../../src/host/comfy';
import { app, settings } from '../host';

test('collection input labels follow newly added inputs and language without changing their keys', async () => {
  settings.set('Comfy.Locale', 'zh');
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const queuePrompt = vi.fn().mockResolvedValue(true);
  const host = { ...app, registerExtension, queuePrompt } as unknown as ComfyApp;
  const first = { name: 'files.file0', label: '', localized_name: '' };
  const widget = { onRemove: vi.fn(), serialize: true };
  const scope: { name: string; value: string; hidden?: boolean; serialize?: boolean; serializeValue?: () => Promise<string> } =
    { name: 'astrophoto_result_scope', value: '' };
  const node = {
    id: 9, comfyClass: 'AstroPhotoAggregate', inputs: [first], widgets: [scope], graph: null,
    addWidget: (_type: string, name: string) => ({ name }),
    setDirtyCanvas: vi.fn(), addDOMWidget: (_name: string, _type: string, element: HTMLElement) => {
      document.body.append(element);
      return Object.assign(widget, { node, element, name: _name });
    },
  };
  configureResultScope(node as never);
  mountCollectLabels(host, node as never);
  expect(await scope.serializeValue?.()).toBe('');
  expect(scope.hidden).toBe(true);
  expect(first).toEqual({ name: 'files.file0', label: '待汇集 1 · 文件路径', localized_name: '待汇集 1 · 文件路径' });
  expect(node.widgets.map(item => item.name)).toEqual(['astrophoto_result_scope']);
  const second = { name: 'folders.folder0', label: '', localized_name: '' };
  node.inputs.push(second);
  (node as typeof node & { onInputAdded: (input: typeof second) => void }).onInputAdded(second);
  expect(second).toEqual({ name: 'folders.folder0', label: '待汇集 1 · 文件夹路径', localized_name: '待汇集 1 · 文件夹路径' });
  settings.set('Comfy.Locale', 'en');
  app.ui.settings.dispatchEvent(new Event('Comfy.Locale.change'));
  expect(node.inputs.map(input => input.label)).toEqual(['To collect 1 · File path', 'To collect 1 · Folder path']);
  (node as typeof node & { onRemoved: () => void }).onRemoved();
  settings.delete('Comfy.Locale');
});
