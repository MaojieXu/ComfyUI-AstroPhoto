import { nextTick } from 'vue';
import { page } from 'vitest/browser';
import { afterEach, expect, test, vi } from 'vitest';
import { sirilBundle } from '../../../astrophoto_software/siril/frontend';
import { inspectSirilInput, updateBadPixelOutputLabels } from '../../../astrophoto_software/siril/frontend/SirilNodes';
import type { SirilCommand } from '../../../astrophoto_software/siril/frontend/api';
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

async function mountStretch(channels: number, deferCandidate = false, staleFormal = false, command = stretch,
  upstream?: object, missingImage = false, agentRequestedBeforeMount = false, openInspector = true, properties: Record<string, unknown> = {}) {
  vi.useFakeTimers();
  const requests: unknown[] = [];
  const signals: AbortSignal[] = [];
  let formalRequested = false;
  const previewState = { defer: deferCandidate, images: false, fail: false, early: false, factor: 0 };
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/commands')) return Response.json({ version: '1.4.5', commands: [stretch, crop] });
    if (path.endsWith('/siril/' + command.id) && request.method === 'POST') {
      const body = JSON.parse(String(request.body));
      requests.push(body);
      formalRequested = Boolean(body.formal_id);
      return Response.json({ job_id: jobId });
    }
    if (path.includes('/' + jobId + '?wait=1') && request.method === 'GET') {
      if (previewState.early && path.endsWith('&display=1')) {
        return Response.json({ state: 'running', display_ready: true, before: true, after: true, aligned: true,
          ...(previewState.factor ? { input_factor: previewState.factor, width: 3126, height: 2088 } : {}) });
      }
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
    comfyClass: command.node_id, title: command.title, size: [300, 350], graph, properties,
    widgets: command.parameters.map(field => ({ name: field.name, value: field.default, disabled: false })),
    onExecuted: previousExecuted, onWidgetChanged: vi.fn(), setSize: vi.fn(), computeSize: () => [300, 395], setDirtyCanvas: vi.fn(),
    isInputConnected: () => true,
    getInputLink: () => ({ origin_slot: 0 }),
    getInputNode: () => upstream ?? { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: source }] },
    addDOMWidget: (name: string, _type: string, element: HTMLElement) => {
      container.append(element);
      return Object.assign(widget, { name, node, element });
    },
  };
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = { ...app, canvas, registerExtension } as unknown as ComfyApp;
  sirilBundle.registerNodes(host, [sirilBundle]);
  if (agentRequestedBeforeMount) sirilBundle.onNodeParametersApplied?.(node as unknown as HostNode);
  await registerExtension.mock.calls[0][0].nodeCreated?.(node as unknown as HostNode, host);
  const disposePrevious = dispose;
  dispose = () => { widget.onRemove(); container.remove(); disposePrevious?.(); };
  expect(container.querySelector('.ap-siril-description')).toBeNull();
  expect(container.querySelector('.ap-siril-command-usage')).toBeNull();
  const openComparison = () => container.querySelector<HTMLButtonElement>('.ap-node-compare')!.click();
  if (openInspector) openComparison();
  const togglePreview = () => container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  return { node, canvas, graph, requests, signals, previousExecuted, previewState, togglePreview, openComparison, container };
}

const dialog = () => document.querySelector<HTMLDialogElement>('.ap-inspector')!;
const values = () => dialog().querySelectorAll<HTMLInputElement>('input[type=number]');
const input = (field: HTMLInputElement, value: string) => {
  field.value = value;
  field.dispatchEvent(new InputEvent('input', { bubbles: true }));
};
const reset = () => [...dialog().querySelectorAll('button')].find(button => button.getAttribute('aria-label') === 'Reset parameters')!.click();

test('background extraction mounts its preview before the host attaches the node to a graph', async () => {
  vi.useFakeTimers();
  const id = 'AstroPhotoSiril_background';
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = { ...app, registerExtension } as unknown as ComfyApp;
  sirilBundle.registerNodes(host, [sirilBundle]);
  const extension = registerExtension.mock.calls[0][0];
  extension.beforeRegisterNodeDef?.({} as Parameters<NonNullable<Extension['beforeRegisterNodeDef']>>[0], {
    name: id, input: { required: {
      model: ['COMBO', { options: ['Polynomial', 'RBF'], default: 'Polynomial' }],
      degree: ['INT', { default: 1 }], samples: ['INT', { default: 20 }],
      tolerance: ['FLOAT', { default: 1 }], smooth: ['FLOAT', { default: 0.5 }],
      dither: ['BOOLEAN', { default: true }],
    } },
  } as Parameters<NonNullable<Extension['beforeRegisterNodeDef']>>[1], host);
  const requests: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/single-image-preview/background')) {
      requests.push(JSON.parse(String(request.body)));
      return Response.json({ job_id: jobId });
    }
    if (path.includes('/' + jobId + '?wait=1')) return Response.json({ state: 'ready', before: true, after: true });
    if (path.endsWith('/before') || path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }));
    if (path.endsWith('/cancel') && request.method === 'POST') return Response.json({});
    throw new Error(`Unexpected preview request ${path}`);
  });
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const node = { comfyClass: id, title: 'Background Extraction', size: [300, 350], properties: {}, inputs: [{}, {}], outputs: [{}, {}],
    widgets: [{ name: 'model', value: 'Polynomial' }, { name: 'degree', value: 1 }, { name: 'samples', value: 20 },
      { name: 'tolerance', value: 1 }, { name: 'smooth', value: 0.5 }, { name: 'dither', value: true },
      { name: 'astrophoto_result_scope', value: '' }],
    graph: { beforeChange: vi.fn(), afterChange: vi.fn(), change: vi.fn() },
    setSize: vi.fn(), computeSize: () => [300, 395], setDirtyCanvas: vi.fn(),
    getInputLink: (index: number) => {
      if (!node.graph) throw new Error('NullGraphError');
      return index === 0 ? { origin_slot: 0 } : null;
    },
    getInputNode: (index: number) => index === 0 ? { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: source }] } : null,
    addDOMWidget: (name: string, _type: string, element: HTMLElement) => {
      container.append(element);
      return Object.assign(widget, { name, node, element });
    },
  };
  const graph = node.graph;
  Object.assign(node, { graph: null });
  await extension.nodeCreated?.(node as unknown as HostNode, host);
  Object.assign(node, { graph });
  dispose = () => { widget.onRemove(); container.remove(); };
  expect(container.querySelector('button[aria-expanded]')).not.toBeNull();
  container.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click();
  await vi.advanceTimersByTimeAsync(800);
  expect(requests.at(-1)).toMatchObject({ image_path: source, input_factor: 2,
    parameters: { model: 'Polynomial', degree: 1, samples: 20, tolerance: 1, smooth: 0.5, dither: true } });
  await vi.waitFor(() => expect(container.querySelector('.ap-canvas-preview img')).not.toBeNull());
});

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
    if (path.includes('/' + jobId + '?wait=1')) return Response.json({ state: 'ready', before: true, after: true });
    if (path.endsWith('/before') || path.endsWith('/after')) return new Response(new Blob(['image'], { type: 'image/png' }));
    if (path.endsWith('/cancel') && request.method === 'POST') return Response.json({});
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
    getInputNode: () => ({ comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: source }] }),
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

test('starts collapsed, coalesces edits, and stops when the preview is closed', async () => {
  const inputNode = { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', type: 'astrophoto-source', value: source }] };
  const { node, requests, togglePreview, openComparison } =
    await mountStretch(3, false, false, stretch, inputNode, false, false, false);
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toHaveLength(0);
  node.widgets[1].value = 0.29;
  togglePreview();
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toHaveLength(1);
  expect(requests[0]).toMatchObject({ parameters: { targetbg: 0.29 } });
  node.widgets[1].value = 0.31;
  await vi.advanceTimersByTimeAsync(60);
  node.widgets[1].value = 0.32;
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toHaveLength(2);
  expect(requests[1]).toMatchObject({ parameters: { targetbg: 0.32 } });
  togglePreview();
  node.widgets[1].value = 0.33;
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toHaveLength(2);
  openComparison();
  await vi.advanceTimersByTimeAsync(400);
  expect(requests[2]).toMatchObject({ parameters: { targetbg: 0.33 } });
  inputNode.widgets[0].value = 'C:/next.fit';
  await vi.advanceTimersByTimeAsync(400);
  expect(requests[3]).toMatchObject({ image_path: 'C:/next.fit' });
});

test('preview display settings are per node and are not serialized', async () => {
  const first = await mountStretch(3, false, false, stretch, undefined, false, false, false);
  const second = await mountStretch(3, false, false, stretch, undefined, false, false, false);
  first.togglePreview();
  second.togglePreview();
  await vi.advanceTimersByTimeAsync(400);
  expect(second.requests).toHaveLength(2);
  const firstOwner = (second.requests[0] as { owner: string }).owner;
  const secondOwner = (second.requests[1] as { owner: string }).owner;
  expect(secondOwner).not.toBe(firstOwner);
  expect(second.requests).toEqual([
    expect.objectContaining({ owner: firstOwner, input_factor: 1, display_factor: 2, display_linked: true }),
    expect.objectContaining({ owner: secondOwner, input_factor: 1, display_factor: 2, display_linked: true }),
  ]);

  await page.elementLocator(first.container).getByRole('combobox', { name: 'Preview resolution' }).click();
  await page.getByRole('option', { name: '1/4', exact: true }).click();
  await vi.advanceTimersByTimeAsync(400);
  expect(second.requests).toHaveLength(3);
  expect(second.requests[2]).toMatchObject({ owner: firstOwner, input_factor: 1, display_factor: 4 });
  expect(first.graph.change).not.toHaveBeenCalled();
  expect(second.graph.change).not.toHaveBeenCalled();

  await page.elementLocator(first.container).getByRole('combobox', { name: 'Preview resolution' }).click();
  await page.getByRole('option', { name: '1/8', exact: true }).click();
  await page.elementLocator(first.container).getByRole('button', { name: 'Link RGB channels' }).click();
  await vi.advanceTimersByTimeAsync(400);
  expect(second.requests.at(-1)).toMatchObject({ owner: firstOwner, display_factor: 8, display_linked: false });

  const saved = JSON.parse(JSON.stringify(first.node.properties));
  const reopened = await mountStretch(3, false, false, stretch, undefined, false, false, false, saved);
  reopened.togglePreview();
  await vi.advanceTimersByTimeAsync(400);
  expect(reopened.requests[0]).toMatchObject({ input_factor: 1, display_factor: 2, display_linked: true });
});

test('keeps the previous images while parameters update and when the requested preview fails', async () => {
  const { previewState, requests } = await mountStretch(3);
  previewState.images = true;
  await vi.advanceTimersByTimeAsync(1000);
  const before = dialog().querySelector<HTMLImageElement>('img[alt="Before"]')!.src;
  const after = dialog().querySelector<HTMLImageElement>('img[alt="After"]')!.src;
  previewState.defer = true;
  input(values()[0], '-3');
  await vi.advanceTimersByTimeAsync(600);
  expect(requests).toHaveLength(2);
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

test('a new early image replaces an older saved preview while its FITS is pending', async () => {
  const { previewState, signals } = await mountStretch(3);
  previewState.images = true;
  await vi.advanceTimersByTimeAsync(600);
  const previous = dialog().querySelector<HTMLImageElement>('img[alt="After"]')!.src;
  previewState.early = true;
  previewState.defer = true;
  previewState.factor = 2;
  input(values()[0], '-3');
  await vi.advanceTimersByTimeAsync(600);
  expect(signals).toHaveLength(1);
  const early = dialog().querySelector<HTMLImageElement>('img[alt="After"]')!.src;
  expect(early).not.toBe(previous);
  expect(dialog().textContent).toContain('1/2 · 3126 × 2088');
  previewState.early = false;
  input(values()[0], '-3.1');
  await vi.advanceTimersByTimeAsync(600);
  expect(signals).toHaveLength(2);
  expect(dialog().querySelector<HTMLImageElement>('img[alt="After"]')!.src).toBe(early);
  expect(dialog().textContent).toContain('1/2 · 3126 × 2088');
});

test('Inspector preserves host change boundaries and stale candidate cancellation', async () => {
  const { node, graph, canvas, requests, signals, previousExecuted } = await mountStretch(3, true);
  await vi.advanceTimersByTimeAsync(600);
  expect(requests).toEqual([{ image_path: source, owner: expect.any(String), parameters: defaults, input_factor: 1, display_factor: 2, display_linked: true }]);
  input(values()[1], '1.1');
  expect(graph.change).not.toHaveBeenCalled();
  input(values()[0], '-2.3');
  input(values()[1], '0.32');
  expect(node.widgets.map(widget => widget.value)).toEqual([-2.3, 0.32, true]);
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toHaveLength(2);
  expect(requests[1]).toMatchObject({ parameters: { ...defaults, shadowsclip: -2.3, targetbg: 0.32 } });
  expect(signals[0].aborted).toBe(true);
  reset();
  expect(node.widgets.map(widget => widget.value)).toEqual(Object.values(defaults));
  await vi.advanceTimersByTimeAsync(600);
  expect(requests).toHaveLength(3);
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
  expect(dialog()?.textContent)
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
    expect(dialog()?.textContent).toContain('Node parameters are invalid');
    expect(() => inspectSirilInput(node as unknown as HostNode)).toThrow('INVALID_SIRIL_PARAMETERS');
    node.widgets[1].value = 0.4;
    await vi.advanceTimersByTimeAsync(1000);
    expect(requests).toHaveLength(2);
    expect(requests[1]).toMatchObject({ parameters: { ...defaults, targetbg: 0.4 } });
    expect(dialog()?.textContent).not.toContain('Node parameters are invalid');
  },
);

test('current AutoStretch result feeds the downstream preview through its version path', async () => {
  const { node: upstream } = await mountStretch(3);
  await vi.advanceTimersByTimeAsync(600);
  const { requests } = await mountStretch(3, false, false, stretch, upstream);
  await vi.advanceTimersByTimeAsync(600);
  expect(requests).toContainEqual({ image_path: currentOutput, owner: expect.any(String), parameters: defaults, input_factor: 1, display_factor: 2, display_linked: true });
});

test('an explicit Agent parameter application requests the AutoStretch preview', async () => {
  const {node, requests} = await mountStretch(3, false, false, stretch, undefined, false, false, false);
  node.widgets[0].value = -3.2;
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toHaveLength(0);
  sirilBundle.onNodeParametersApplied?.(node as unknown as HostNode);
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toHaveLength(1);
  expect(requests[0]).toMatchObject({parameters: {...defaults, shadowsclip: -3.2}});
});

test('an explicit Agent preview request also survives widget mounting', async () => {
  const {requests} = await mountStretch(3, false, false, stretch, undefined, false, true, false);
  await vi.advanceTimersByTimeAsync(400);
  expect(requests).toEqual([{image_path: source, owner: expect.any(String), parameters: defaults, input_factor: 1, display_factor: 2, display_linked: true}]);
});

test('crop result becomes unavailable when its upstream selection changes', async () => {
  const source = { id: 1, comfyClass: 'AstroPhotoFileSource', inputs: [],
    widgets: [{ name: 'source', type: 'astrophoto-source', value: 'C:/first.fit' }] };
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
