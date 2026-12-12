import { afterEach, expect, test, vi } from 'vitest';
import { sirilBundle } from '../../../astrophoto_software/siril/frontend';
import { inspectSirilInput } from '../../../astrophoto_software/siril/frontend/SirilNodes';
import type { SirilCommand } from '../../../astrophoto_software/siril/frontend/api';
import type { ComfyApp } from '../../src/host/comfy';
import { app } from '../host';

type Extension = Parameters<ComfyApp['registerExtension']>[0];
type HostNode = Parameters<NonNullable<Extension['nodeCreated']>>[0];
const source = 'C:/observations with spaces/source.fit';
const queuedOutput = 'C:/data/runtime/cache/nodes/scope/versions/version/outputs/image/result.fit';
const jobId = '00000000-0000-4000-8000-000000000001';
const stretch: SirilCommand = {
  id: 'autostretch', node_id: 'AstroPhotoSirilAutoStretch', title: 'AutoStretch',
  usage: 'autostretch', description: 'Reveal faint signal.', preview: true, requires: [], scriptable: true, build_feature: null,
  parameters: [
    { name: 'shadowsclip', label: 'Shadows clip (σ)', default: -2.8, help: '', min: null, max: null, rgb_only: false },
    { name: 'targetbg', label: 'Target background', default: 0.25, help: '', min: 0, max: 1, rgb_only: false },
    { name: 'linked', label: 'Link RGB channels', default: true, help: '', min: null, max: null, rgb_only: true },
  ],
};
// The catalogue promise is cached per module and cleared on failure, so these tests rely on
// declaration order: the first one starts from an unrequested catalogue and leaves it unset.
let dispose: (() => void) | undefined;
afterEach(() => { dispose?.(); dispose = undefined; });

function register() {
  const registerExtension = vi.fn<(extension: Extension) => void>();
  const host = { ...app, canvas: { read_only: false, selectOnly: false, emitBeforeChange: vi.fn(), emitAfterChange: vi.fn() },
    registerExtension } as unknown as ComfyApp;
  sirilBundle.registerNodes(host, [sirilBundle]);
  return { host, extension: registerExtension.mock.calls[0][0] };
}

function stretchNode(upstream = { comfyClass: 'AstroPhotoFileSource', widgets: [{ name: 'source', value: source }] }) {
  const container = document.body.appendChild(document.createElement('div'));
  const widget = { margin: 0, onRemove: vi.fn() as () => void };
  const node = {
    id: 2, comfyClass: stretch.node_id, title: stretch.title, size: [300, 350], properties: {},
    graph: { beforeChange: vi.fn(), afterChange: vi.fn(), change: vi.fn() },
    widgets: [...stretch.parameters.map(field => ({ name: field.name, value: field.default, disabled: false })),
      { name: 'astrophoto_result_scope', value: '' }],
    inputs: [{}],
    onWidgetChanged: vi.fn(), setSize: vi.fn(), computeSize: () => [300, 395], setDirtyCanvas: vi.fn(),
    isInputConnected: () => true,
    getInputLink: () => ({ origin_slot: 0 }),
    getInputNode: () => upstream,
    addDOMWidget: (name: string, _type: string, element: HTMLElement) => {
      container.append(element);
      return Object.assign(widget, { name, node, element });
    },
  };
  dispose = () => { widget.onRemove(); container.remove(); };
  return { node: node as unknown as HostNode, container, widget };
}

test('a removed AutoStretch node stops waiting for the catalogue', async () => {
  vi.useFakeTimers();
  const { host, extension } = register();
  let requests = 0;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.includes('/node-results/')) return Response.json({});
    if (!path.endsWith('/commands')) throw new Error(`Unexpected request ${path}`);
    requests += 1;
    return Response.json({ error: { code: 'STORAGE_NOT_OPEN' } }, { status: 503 });
  });
  const { node, container } = stretchNode();

  await extension.nodeCreated?.(node, host);
  expect(requests).toBe(1);
  expect(container.querySelector('button[aria-expanded]')).toBeNull();

  node.onRemoved?.();
  expect(container.querySelector('button[aria-expanded]')).toBeNull();
  await vi.advanceTimersByTimeAsync(60000);
  expect(requests).toBe(1);
});

test('an AutoStretch node mounts its preview once the library opens', async () => {
  vi.useFakeTimers();
  const { host, extension } = register();
  let open = false;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (!path.endsWith('/commands')) throw new Error(`Unexpected request ${path}`);
    return open ? Response.json({ version: '1.4.5', commands: [stretch] })
      : Response.json({ error: { code: 'STORAGE_NOT_OPEN' } }, { status: 503 });
  });
  const { node, container } = stretchNode();

  await extension.nodeCreated?.(node, host);
  expect(container.querySelector('button[aria-expanded]')).toBeNull();

  open = true;
  await vi.advanceTimersByTimeAsync(1000);
  await vi.waitFor(() => expect(container.querySelector('button[aria-expanded]')).not.toBeNull());
});

test('a queued AutoStretch result is the source of the chained preview', async () => {
  vi.useFakeTimers();
  const { host, extension } = register();
  const requests: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/commands')) return Response.json({ version: '1.4.5', commands: [stretch] });
    if (path.endsWith('/siril/autostretch') && request.method === 'POST') {
      requests.push(JSON.parse(String(request.body)));
      return Response.json({ job_id: jobId });
    }
    if (path.includes('/' + jobId + '?wait=1')) return Response.json({ state: 'failed', error: 'PREVIEW_FAILED' });
    if (path.endsWith('/cancel')) return Response.json({});
    throw new Error(`Unexpected request ${path}`);
  });
  const upstream = stretchNode();
  await extension.nodeCreated?.(upstream.node, host);
  await vi.waitFor(() => expect(upstream.container.querySelector('button[aria-expanded]')).not.toBeNull());
  upstream.node.onExecuted?.({ astrophoto_paths: [queuedOutput, null] });
  const downstream = stretchNode(upstream.node);
  await extension.nodeCreated?.(downstream.node, host);

  expect(inspectSirilInput(downstream.node).source).toBe(queuedOutput);
  downstream.container.querySelector<HTMLButtonElement>('.ap-node-compare')!.click();
  await vi.advanceTimersByTimeAsync(600);
  expect(requests[0]).toMatchObject({ image_path: queuedOutput, input_factor: 1 });
});
