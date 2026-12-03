import { nextTick } from 'vue';
import { afterEach, expect, test, vi } from 'vitest';
import { sirilBundle } from '../../../extension/siril/frontend';
import { inspectSirilInput, updateBadPixelOutputLabels } from '../../../extension/siril/frontend/SirilNodes';
import type { SirilCommand } from '../../../extension/siril/frontend/api';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';

type Extension = Parameters<ComfyApp['registerExtension']>[0];
type HostNode = Parameters<NonNullable<Extension['nodeCreated']>>[0];
const source = 'C:/observations with spaces/source.fit';
const jobId = '00000000-0000-4000-8000-000000000001';
const stretch: SirilCommand = {
  id: 'autostretch', node_id: 'AstroPhotoSirilAutoStretch', title: 'AutoStretch',
  usage: 'autostretch', description: 'Reveal faint signal.', description_zh: '呈现暗弱信号。', preview: true, requires: [], scriptable: true, build_feature: null,
  parameters: [
    { name: 'shadowsclip', label: 'Shadows clip (σ)', default: -2.8, help: '', min: null, max: null, rgb_only: false },
    { name: 'targetbg', label: 'Target background', default: 0.25, help: '', min: 0, max: 1, rgb_only: false },
    { name: 'linked', label: 'Link RGB channels', default: true, help: '', min: null, max: null, rgb_only: true },
  ],
};
const currentOutput = 'C:/data/runtime/cache/nodes/scope/version/result.fit';
const defaults = Object.fromEntries(stretch.parameters.map(parameter => [parameter.name, parameter.default]));
const crop: SirilCommand = {
  ...stretch, id: 'crop', node_id: 'AstroPhotoSiril_crop', title: 'Crop',
  usage: 'crop x y width height', preview: false, parameters: [],
};
let dispose: (() => void) | undefined;
afterEach(() => { dispose?.(); dispose = undefined; });

test('bad pixel outputs preserve both ports and mark the inactive result', () => {
  const connected = [false, false];
  const inputs = [{ label: '' }, { label: '' }];
  const outputs = [{ label: '', links: [7] }, { label: '', links: [8] }];
  const node = { comfyClass: 'AstroPhotoSirilBadPixelRepair', inputs, outputs, getInputLink: (index: number) => connected[index] ? {} : null,
    setDirtyCanvas: vi.fn() } as unknown as HostNode;
  updateBadPixelOutputLabels(node, 'zh');
  expect(outputs.map(output => output.label)).toEqual(['修复结果 · 文件路径', '修复结果 · 文件夹路径']);
  connected[0] = true;
  updateBadPixelOutputLabels(node, 'zh');
  expect(inputs.map(input => input.label)).toEqual(['待修复 · 文件路径', '待修复 · 文件夹路径（不可用）']);
  expect(outputs.map(output => output.label)).toEqual(['修复结果 · 文件路径', '修复结果 · 文件夹路径（不可用）']);
  connected[1] = true;
  updateBadPixelOutputLabels(node, 'zh');
  expect(inputs.map(input => input.label)).toEqual(['待修复 · 文件路径（请只连接一个输入）', '待修复 · 文件夹路径（请只连接一个输入）']);
  expect(outputs.map(output => output.label)).toEqual(['修复结果 · 文件路径（不可用）', '修复结果 · 文件夹路径（不可用）']);
  connected[0] = false; connected[1] = true;
  updateBadPixelOutputLabels(node, 'en');
  expect(inputs.map(input => input.label)).toEqual(['To repair · File path (unavailable)', 'To repair · Folder path']);
  expect(outputs.map(output => output.label)).toEqual(['Repaired · File path (unavailable)', 'Repaired · Folder path']);
  connected[1] = false;
  updateBadPixelOutputLabels(node, 'zh');
  expect(inputs.map(input => input.label)).toEqual(['待修复 · 文件路径', '待修复 · 文件夹路径']);
  expect(outputs.map(output => output.label)).toEqual(['修复结果 · 文件路径', '修复结果 · 文件夹路径']);
  expect(outputs.map(output => output.links)).toEqual([[7], [8]]);
});

test('calibration output labels retain their purpose when input changes', () => {
  const outputs = [{ label: '' }, { label: '' }];
  const node = { comfyClass: 'AstroPhotoSirilCalibration', outputs,
    getInputLink: (index: number) => index === 0 ? {} : null,
    setDirtyCanvas: vi.fn() } as unknown as HostNode;
  updateBadPixelOutputLabels(node, 'zh');
  expect(outputs.map(output => output.label)).toEqual(['校准结果 · 文件路径', '校准结果 · 文件夹路径（不可用）']);
});

async function mountStretch(channels: number, deferCandidate = false, staleFormal = false, command = stretch, upstream?: object, missingImage = false) {
  vi.useFakeTimers();
  const requests: unknown[] = [];
  const signals: AbortSignal[] = [];
  let formalRequested = false;
  const previewState = { defer: deferCandidate, images: false, fail: false };
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/commands')) return Response.json({ version: '1.4.5', commands: [stretch, crop] });
    if (path.endsWith('/siril/' + command.id) && request.method === 'POST') {
      const body = JSON.parse(String(request.body));
      requests.push(body);
      formalRequested = Boolean(body.formal_id);
      return Response.json({ job_id: jobId });
    }
    if (path.endsWith('/' + jobId) && request.method === 'GET') {
      if (!previewState.defer) return Response.json(previewState.fail ? { state: 'failed', error: 'PREVIEW_FAILED' } : staleFormal && formalRequested
        ? { state: 'failed', error: 'PREVIEW_STALE' }
        : { state: 'ready', channels, formal: formalRequested, image_path: currentOutput, ...(missingImage ? { before: true } : {}), ...(previewState.images ? { before: true, after: true, aligned: true } : {}) });
      const signal = request.signal!;
      signals.push(signal);
      return new Promise((_, reject) => signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true }));
    }
    if (path.endsWith('/' + jobId + '/before') && missingImage)
      return Response.json({ error: { code: 'PREVIEW_NOT_FOUND' } }, { status: 404 });
    if (previewState.images && (path.endsWith('/before') || path.endsWith('/after'))) return new Response(new Blob(['image'], { type: 'image/png' }));
    if (path.endsWith('/cancel') && request.method === 'POST') return Response.json({});
    throw new Error(`Unexpected preview request ${path}`);
  });

  const container = document.createElement('div');
  document.body.append(container);
  const graph = { beforeChange: vi.fn(), afterChange: vi.fn(), change: vi.fn() };
  const canvas = { read_only: false, selectOnly: false, emitBeforeChange: vi.fn(), emitAfterChange: vi.fn() };
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const previousExecuted = vi.fn();
  const node = {
    comfyClass: command.node_id, title: command.title, size: [300, 350], graph,
    widgets: command.parameters.map(field => ({ name: field.name, value: field.default, disabled: false })),
    onExecuted: previousExecuted, onWidgetChanged: vi.fn(), setSize: vi.fn(), computeSize: () => [300, 395], setDirtyCanvas: vi.fn(),
    isInputConnected: () => true,
    getInputLink: () => ({ origin_slot: 0 }),
    getInputNode: () => upstream ?? { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', value: source }] },
    addDOMWidget: (name: string, _type: string, element: HTMLElement) => {
      container.append(element);
      return Object.assign(widget, { name, node, element });
    },
  };
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = { ...app, canvas, registerExtension } as unknown as ComfyApp;
  sirilBundle.registerNodes(host, [sirilBundle]);
  await registerExtension.mock.calls[0][0].nodeCreated?.(node as unknown as HostNode, host);
  const disposePrevious = dispose;
  dispose = () => { widget.onRemove(); container.remove(); disposePrevious?.(); };
  expect(container.querySelector('.ap-siril-description')).toBeNull();
  expect(container.querySelector('.ap-siril-command-usage')).toBeNull();
  container.querySelector<HTMLButtonElement>('.ap-node-compare')!.click();
  return { node, canvas, graph, requests, signals, previousExecuted, previewState };
}

const dialog = () => document.querySelector<HTMLDialogElement>('.ap-inspector')!;
const values = () => dialog().querySelectorAll<HTMLInputElement>('input[type=number]');
const input = (field: HTMLInputElement, value: string) => {
  field.value = value;
  field.dispatchEvent(new InputEvent('input', { bubbles: true }));
};
const reset = () => [...dialog().querySelectorAll('button')].find(button => button.getAttribute('aria-label') === 'Reset parameters')!.click();

test('single-image preview keeps restored values until either reset uses the registered Schema', async () => {
  vi.useFakeTimers();
  const id = 'AstroPhotoSiril_rotate';
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = { ...app, registerExtension } as unknown as ComfyApp;
  sirilBundle.registerNodes(host, [sirilBundle]);
  const extension = registerExtension.mock.calls[0][0];
  extension.beforeRegisterNodeDef?.({} as Parameters<NonNullable<Extension['beforeRegisterNodeDef']>>[0], {
    name: id, input: { required: {
      angle: ['FLOAT', { default: 0, display_name: 'Angle (°)' }],
      expand: ['BOOLEAN', { default: false }],
      interpolation: ['COMBO', { options: ['nearest', 'custom'], default: 'custom' }],
    } },
  } as Parameters<NonNullable<Extension['beforeRegisterNodeDef']>>[1], host);

  const requests: unknown[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/single-image-preview/rotate')) {
      requests.push(JSON.parse(String(request.body)).parameters);
      return Response.json({ job_id: jobId });
    }
    if (path.endsWith('/' + jobId)) return Response.json({ state: 'ready', before: true, after: true });
    if (path.endsWith('/before') || path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }));
    throw new Error(`Unexpected preview request ${path}`);
  });

  const container = document.body.appendChild(document.createElement('div'));
  const widgets = [{ name: 'angle', value: 90 }, { name: 'expand', value: true },
    { name: 'interpolation', value: 'nearest' }, { name: 'astrophoto_result_scope', value: '' }];
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const node = { comfyClass: id, title: 'Rotate Image', size: [300, 350], widgets,
    graph: { beforeChange: vi.fn(), afterChange: vi.fn(), change: vi.fn() },
    onWidgetChanged: vi.fn(), setSize: vi.fn(), computeSize: () => [300, 395], setDirtyCanvas: vi.fn(),
    getInputLink: () => ({ origin_slot: 0 }),
    getInputNode: () => ({ comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', value: source }] }),
    addDOMWidget: (name: string, _type: string, element: HTMLElement) => {
      container.append(element);
      return Object.assign(widget, { name, node, element });
    },
  };
  await extension.nodeCreated?.(node as unknown as HostNode, host);
  dispose = () => widget.onRemove();
  widgets[0].value = -12;
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  await vi.advanceTimersByTimeAsync(800);
  expect(requests.at(-1)).toEqual({ angle: -12, expand: true, interpolation: 'nearest' });
  await vi.waitFor(() => expect(container.querySelector('.ap-canvas-preview img')).not.toBeNull());

  container.querySelector<HTMLButtonElement>('.ap-node-compare')!.click();
  await nextTick();
  expect(values()[0].value).toBe('-12');
  reset();
  expect(widgets.slice(0, 3).map(field => field.value)).toEqual([0, false, 'custom']);
  await vi.advanceTimersByTimeAsync(800);
  expect(requests.at(-1)).toEqual({ angle: 0, expand: false, interpolation: 'custom' });

  widgets[0].value = 55;
  container.querySelector<HTMLButtonElement>('button[aria-label="Reset parameters"]')!.click();
  expect(widgets[0].value).toBe(0);
});

test('keeps the previous images while parameters update and when the update fails', async () => {
  const { previewState } = await mountStretch(3);
  previewState.images = true;
  await vi.advanceTimersByTimeAsync(1000);
  const before = dialog().querySelector<HTMLImageElement>('img[alt="Before"]')!.src;
  const after = dialog().querySelector<HTMLImageElement>('img[alt="After"]')!.src;
  previewState.defer = true;
  input(values()[0], '-3');
  await vi.advanceTimersByTimeAsync(600);
  expect(dialog().querySelector<HTMLImageElement>('img[alt="Before"]')?.src).toBe(before);
  expect(dialog().querySelector<HTMLImageElement>('img[alt="After"]')?.src).toBe(after);
  expect(dialog().textContent).toContain('Rendering');
  previewState.defer = false;
  previewState.fail = true;
  input(values()[0], '-3.1');
  await vi.advanceTimersByTimeAsync(600);
  expect(dialog().querySelector<HTMLImageElement>('img[alt="After"]')?.src).toBe(after);
  expect(dialog().textContent).toContain('failed');
  previewState.fail = false;
  input(values()[0], '-3.2');
  await vi.advanceTimersByTimeAsync(1000);
  expect(dialog().querySelector<HTMLImageElement>('img[alt="After"]')?.src).not.toBe(after);
  expect(dialog().textContent).not.toContain('Rendering');
});

test('Inspector preserves host change boundaries and stale candidate cancellation', async () => {
  const { node, graph, canvas, requests, signals, previousExecuted } = await mountStretch(3, true);
  await vi.advanceTimersByTimeAsync(600);
  expect(requests).toEqual([{ image_path: source, owner: expect.any(String), parameters: defaults }]);
  input(values()[1], '1.1');
  expect(graph.change).not.toHaveBeenCalled();
  input(values()[0], '-2.3');
  input(values()[1], '0.32');
  expect(node.widgets.map(widget => widget.value)).toEqual([-2.3, 0.32, true]);
  await vi.advanceTimersByTimeAsync(600);
  expect(requests).toHaveLength(2);
  expect(signals[0].aborted).toBe(true);
  reset();
  expect(node.widgets.map(widget => widget.value)).toEqual(Object.values(defaults));
  for (const change of [graph.beforeChange, graph.afterChange, graph.change, canvas.emitBeforeChange, canvas.emitAfterChange]) {
    expect(change).toHaveBeenCalledTimes(3);
  }
  dispose?.();
  dispose = undefined;
  expect(node.onExecuted).toBe(previousExecuted);
  expect(signals.every(signal => signal.aborted)).toBe(true);
  expect(document.querySelector('.ap-inspector')).toBeNull();
});

test.each(['read_only', 'selectOnly'] as const)('Inspector cannot update the %s host canvas', async mode => {
  const { node, canvas, graph } = await mountStretch(3);
  node.widgets[0].value = -2.2;
  canvas[mode] = true;
  await nextTick();
  input(values()[0], '-1.5');
  reset();
  expect(node.widgets[0].value).toBe(-2.2);
  expect(graph.change).not.toHaveBeenCalled();
});

test('mono candidates disable linking in the Inspector and native Widget', async () => {
  const { node } = await mountStretch(1);
  await vi.advanceTimersByTimeAsync(600);
  const linked = dialog().querySelector<HTMLButtonElement>('[role=switch]');
  expect(linked?.disabled).toBe(true);
  expect(linked?.getAttribute('aria-checked')).toBe('false');
  expect(node.widgets[2].disabled).toBe(true);
});

test('a missing preview file is shown as missing rather than an expired input', async () => {
  await mountStretch(3, false, false, stretch, undefined, true);
  await vi.advanceTimersByTimeAsync(600);
  expect(document.querySelector('.ap-siril-widget')?.textContent)
    .toContain('The preview file is missing or expired. Refresh the preview.');
});

test.each([null, '0.5', Number.NaN, Number.POSITIVE_INFINITY, 2])(
  'invalid canvas parameters stop candidates without changing the widget and recover: %s', async invalid => {
    const { node, requests } = await mountStretch(3);
    await vi.advanceTimersByTimeAsync(600);
    node.widgets[1].value = invalid as number;
    await vi.advanceTimersByTimeAsync(1000);
    expect(node.widgets[1].value).toBe(invalid);
    expect(requests).toHaveLength(1);
    expect(document.querySelector('.ap-siril-widget')?.textContent).toContain('Node parameters are invalid');
    expect(() => inspectSirilInput(node as unknown as HostNode)).toThrow('INVALID_SIRIL_PARAMETERS');
    node.widgets[1].value = 0.4;
    await vi.advanceTimersByTimeAsync(1000);
    expect(requests).toHaveLength(2);
    expect(requests[1]).toMatchObject({ parameters: { ...defaults, targetbg: 0.4 } });
    expect(document.querySelector('.ap-siril-widget')?.textContent).not.toContain('Node parameters are invalid');
  },
);

test('current AutoStretch result feeds the downstream preview through its version path', async () => {
  const { node: upstream } = await mountStretch(3);
  await vi.advanceTimersByTimeAsync(600);
  const { requests } = await mountStretch(3, false, false, stretch, upstream);
  await vi.advanceTimersByTimeAsync(600);
  expect(requests).toContainEqual({ image_path: currentOutput, owner: expect.any(String), parameters: defaults });
});

test('crop result becomes unavailable when its upstream selection changes', async () => {
  const source = { id: 1, comfyClass: 'AstroPhotoFileSource', inputs: [],
    widgets: [{ name: 'source', value: 'C:/first.fit' }] };
  const cropNode = { id: 2, comfyClass: 'AstroPhotoSiril_crop', inputs: [{ name: 'image_path' }],
    widgets: [{ name: 'rectangle', value: '[0,0,32,32]' }],
    getInputNode: () => source, getInputLink: () => ({ origin_slot: 0 }),
    onExecuted: undefined as undefined | ((output: object) => void) };
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = { ...app, registerExtension } as unknown as ComfyApp;
  sirilBundle.registerNodes(host, [sirilBundle]);
  await registerExtension.mock.calls[0][0].nodeCreated?.(cropNode as unknown as HostNode, host);
  cropNode.onExecuted?.({ astrophoto_paths: ['C:/cropped.fit', null] });
  let slot = 0;
  const downstream = { comfyClass: 'AstroPhotoSirilAutoStretch', getInputNode: () => cropNode,
    getInputLink: () => ({ origin_slot: slot }) } as unknown as HostNode;
  expect(inspectSirilInput(downstream).source).toBe('C:/cropped.fit');
  slot = 1;
  expect(inspectSirilInput(downstream).source).toBe('');
  slot = 0;
  source.widgets[0].value = 'C:/second.fit';
  expect(inspectSirilInput(downstream).source).toBe('');
});
