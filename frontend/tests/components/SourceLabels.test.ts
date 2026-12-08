import { expect, test, vi } from 'vitest';
import { registerFileWidgets } from '../../../extension/core/frontend/fileWidgets';
import { configureResultScope } from '../../src/host/nodeResultScope';
import type { ComfyApp } from '../../src/host/comfy';
import { app, settings } from '../host';
import { runFileNode } from '../../src/host/runFileNode';

vi.mock('../../src/host/runFileNode', () => ({ runFileNode: vi.fn().mockResolvedValue(undefined) }));

test('collection input labels follow newly added inputs and language without changing their keys', async () => {
  settings.set('Comfy.Locale', 'zh');
  const registerExtension = vi.fn<(extension: Parameters<ComfyApp['registerExtension']>[0]) => void>();
  const queuePrompt = vi.fn().mockResolvedValue(true);
  const host = { ...app, registerExtension, queuePrompt } as unknown as ComfyApp;
  const first = { name: 'files.file0', label: '', localized_name: '' };
  const widget = { onRemove: vi.fn(), serialize: true };
  const scope: { name: string; value: string; hidden?: boolean; serialize?: boolean; serializeValue?: () => Promise<string> } =
    { name: 'astrophoto_result_scope', value: '' };
  let start: (() => void) | undefined;
  const node = {
    id: 9, comfyClass: 'AstroPhotoAggregate', inputs: [first], widgets: [scope], graph: null,
    addWidget: (_type: string, name: string, _value: unknown, callback: () => void) => { start = callback; return { name, callback }; },
    setDirtyCanvas: vi.fn(), addDOMWidget: (_name: string, _type: string, element: HTMLElement) => {
      document.body.append(element);
      return Object.assign(widget, { node, element, name: _name });
    },
  };
  registerFileWidgets(host);
  configureResultScope(node as never);
  const extension = registerExtension.mock.calls[0][0];
  extension.nodeCreated?.(node as never, host);
  expect(await scope.serializeValue?.()).toBe('');
  expect(scope.hidden).toBe(true);
  expect(first).toEqual({ name: 'files.file0', label: '文件 1 · 路径', localized_name: '文件 1 · 路径' });
  start?.();
  expect(runFileNode).toHaveBeenCalledWith(host, node);
  const second = { name: 'folders.folder0', label: '', localized_name: '' };
  node.inputs.push(second);
  (node as typeof node & { onInputAdded: (input: typeof second) => void }).onInputAdded(second);
  expect(second).toEqual({ name: 'folders.folder0', label: '文件夹 1 · 路径', localized_name: '文件夹 1 · 路径' });
  settings.set('Comfy.Locale', 'en');
  app.ui.settings.dispatchEvent(new Event('Comfy.Locale.change'));
  expect(node.inputs.map(input => input.label)).toEqual(['File 1 · Path', 'Folder 1 · Path']);
  (node as typeof node & { onRemoved: () => void }).onRemoved();
  settings.delete('Comfy.Locale');
});
