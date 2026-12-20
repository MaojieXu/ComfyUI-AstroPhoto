import { page } from 'vitest/browser';
import { afterEach, expect, test, vi } from 'vitest';
import { nextTick, reactive } from 'vue';
import { app } from '../host';
import { storageStatus } from '../host/fixtures';
import { startStorageSession } from '../../src/features/storage/storageSession';
import { bindParameters } from '../../src/node_components/parameterBinding';
import { mountDeclared } from '../../src/node_components/renderer';
import { graphInputs } from '../../src/node_components/preview/graph';
import { previewStatus, type Declared, type Definition, type NodeBinding, type Source } from '../../src/node_components/bindings';
import type { ComfyApp } from '../../src/host/comfy';

vi.mock('../../src/host/workflowCache', async () => {
  const { ref } = await import('vue');
  const cache = { generation: ref(0), storageReady: ref(true), connected: ref(true) };
  return {
    cacheNode: async (_host: unknown, node: { id: number }) => ({ tab_id: 'canvas', node_id: String(node.id) }),
    workflowCache: () => cache,
  };
});

const output: Source = { direction: 'output', port: 'result' };
const field = (id: string, type: string) => ({ id, type, display_name: id });
function binding(node_type: string, fields: Partial<Definition>): Declared {
  const definition: Definition = { display_name: node_type, inputs: [], extra_inputs: [], outputs: [],
    parameters: [], components: [], ...fields };
  return { mode: 'declared', node_type, definition, zh: definition };
}

const dispose: (() => void)[] = [];
afterEach(() => {
  for (const remove of dispose.splice(0)) remove();
});

function button(root: ParentNode, label: string) {
  const target = Array.from(root.querySelectorAll('button')).find(b => b.textContent?.trim() === label);
  if (!target) throw new Error('Missing ' + label + ' in ' + root.textContent);
  return target;
}

function setup(batch = false, selectionMode = false, rgb=false, fileSource=false, crop=false) {
  const workflow = reactive({ ...app.extensionManager.workflow, activeWorkflow: { id: 'a' }, isBusy: false });
  const nodes: object[] = [];
  const host = { ...app, rootGraphOrUndefined: { nodes }, canvas: { read_only: false },
    extensionManager: { ...app.extensionManager, workflow } } as unknown as ComfyApp;
  const type = crop ? (batch?'FixtureCropBatch':'FixtureCrop') : fileSource ? 'AstroPhotoFileSource' : selectionMode ? 'AstroPhotoExtractFiles' : batch ? 'FixtureMultiplyPixelsBatch' : 'FixtureMultiplyPixels';
  const config = binding(type, {
    inputs: [field('image', batch ? 'FOLDER_PATH' : 'IMAGE_PATH')],
    outputs: [field('result', batch ? 'FOLDER_PATH' : 'IMAGE_PATH')],
    parameters: [{ ...field('factor', 'Float'), default: 2, min: 0, max: 10, step: 0.1 }],
    components: [{ type: 'Slider', bind: 'factor' },
      { type: 'Preview', id: 'viewer', default: output, sources: [{ direction: 'input', port: 'image' }, output] }],
  });
  if (crop) {
    const input: Source = {direction:'input',port:'image'};
    config.definition.parameters=[{...field('area','Rect'),relative_to:input}];
    config.definition.components=[{type:'Preview',id:'crop',default:input,sources:[input,output]},
      {type:'RectSelector',view:'crop',bind:'area',crop_output:'result'}];
  }
  if (fileSource) {
    const file: Source = {direction:'output',port:'file_path'};
    config.definition.inputs = [];
    config.definition.parameters = [];
    config.definition.outputs = [field('file_path','IMAGE_PATH')];
    config.definition.components = [{type:'Preview',id:'file',default:file,sources:[file]}];
  }
  if (rgb) {
    config.definition.inputs=['red','green','blue'].map(id=>field(id,'IMAGE_PATH'));
    config.definition.components=[{type:'Preview',id:'rgb',default:output,
      sources:[...config.definition.inputs.map(({id})=>({direction:'input',port:id})),output]}];
  }
  if (selectionMode) {
    const folder = field('folder_path', 'FOLDER_PATH');
    const input: Source = { direction: 'input', port: folder.id };
    const result: Source = { direction: 'output', port: folder.id };
    config.definition.inputs = config.definition.outputs = [folder];
    config.definition.parameters = [{ ...field('selection', 'FileSelections'), relative_to: input }];
    config.definition.components = [{ type: 'Preview', id: 'viewer', default: result, sources: [input, result] }];
  }
  const requests: { target: { node: string; mode: string; frame?: string; linked: boolean; compare_input?:string };
    graph: ReturnType<typeof graphInputs> }[] = [];
  const frames = ['a', 'b', 'c'].slice(0, batch ? 3 : 1).map(id => ({ id, name: id + '.fit' }));
  const image = document.createElement('canvas').toDataURL().split(',')[1];
  app.api.fetchApi.mockImplementation(async (path: string, options: RequestInit) => {
    if (fileSource && path.endsWith('/lifecycle')) return Response.json({
      ...storageStatus('ready'), lifecycle_status:'ready',step:null,next_retry_at:null,notices:[],error:null,
    });
    if (!path.endsWith('/node-components/preview')) throw new Error(path);
    const request = JSON.parse(String(options.body));
    requests.push(request);
    if (request.target.frame === 'b') return Response.json({ error: { code: 'FITS_INVALID',
      details: { preview_reason: 'broken header', frame: 'b', frames } } }, { status: 422 });
    if (crop && request.target.compare_input) {
      const [x,y,w,h] = request.graph[request.target.node].inputs.area ?? [0,0,600,300];
      return Response.json({frames,image,before:image,frame:'a',version:'v2',total:frames.length,
        aligned:false,dimensions:[w/2,h/2],original:[w,h],
        placement:{input_version:'v1',input_original:[600,300],input_dimensions:[300,150],rect:[x/2,y/2,w/2,h/2]}});
    }
    return Response.json({ frames, image, before:request.target.compare_input?image:undefined,frame: request.target.frame ?? 'a', version: 'v1',
      aligned:true,dimensions: [300, 150], original: [600, 300], total: frames.length });
  });
  function mount(id: number) {
    const root = document.body.appendChild(document.createElement('div'));
    const widget = { onRemove: vi.fn() as () => void, serialize: true };
    const factor = { name: 'factor', value: 2, callback: vi.fn() };
    const node = {
      id, comfyClass: type, widgets: crop ? [{name:'area',value:null,callback:vi.fn()}] : [factor], inputs: [], size: [300, 300],
      graph: { beforeChange: vi.fn(), afterChange: vi.fn(), change: vi.fn() },
      setSize: vi.fn(), computeSize: () => [300, 300],
      addDOMWidget(name: string, _type: string, element: HTMLElement) {
        root.append(element);
        return Object.assign(widget, { name, element, node });
      },
    };
    nodes.push(node);
    const bindings = new Map([[type, config]]);
    mountDeclared(host, node as never, config, bindings);
    const binding = bindParameters(host,node as never,config.definition.parameters);
    writeNative.set(root, value=>binding.write('factor', value));
    dispose.push(() => { widget.onRemove(); root.remove(); });
    const toggle = () => root.querySelector<HTMLButtonElement>('.ap-node-preview-toolbar button')!.click();
    return { root, toggle, factor, widget, node, bindings };
  }
  return { workflow, requests, mount, host };
}

const writeNative = new WeakMap<ParentNode,(value:number)=>void>();
function setNumber(root: ParentNode, value: number) {
  const write = writeNative.get(root);
  if (write) return write(value);
  const input = root.querySelector<HTMLInputElement>('input[data-slot=number-field-input]')!;
  input.focus();
  input.value = String(value);
  input.dispatchEvent(new Event('input', { bubbles: true }));
  input.blur();
}

test('declared preview loads on demand, invalidates and shares one value with Inspector', async () => {
  const { mount, requests } = setup();
  const { root, toggle, factor, widget } = mount(1);
  expect(widget.serialize).toBe(false);
  expect(requests).toHaveLength(0);
  toggle();
  await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
  expect(requests).toHaveLength(1);
  expect(requests[0].target).toMatchObject({ mode: 'normal', linked: true, port: 'result' });
  expect(root.textContent).not.toMatch(/Live|Refresh/);
  const previous = root.querySelector('img');
  setNumber(root, 3);
  await vi.waitFor(()=>expect(root.querySelector('.ap-preview-progress')?.textContent).toContain('Generating preview'));
  expect(root.querySelector('img')).toBe(previous);
  expect(root.textContent).not.toContain('0 / 1');
  expect(root.querySelector('[role=combobox]')).toBeNull();
  expect(requests).toHaveLength(1);
  expect(root.textContent).not.toContain('Upstream changed');
  await vi.waitFor(() => expect(requests[1]?.graph['1'].inputs.factor).toBe(3));
  await vi.waitFor(() => expect(root.querySelector('.ap-preview-progress')).toBeNull());
  button(root, 'Open image').click();
  await vi.waitFor(() => expect(document.querySelector('.ap-inspector input[data-slot=number-field-input]')).not.toBeNull());
  const inspector = document.querySelector<HTMLElement>('.ap-inspector')!;
  expect(inspector.querySelector<HTMLInputElement>('input[data-slot=number-field-input]')!.value).toBe('3');
  setNumber(inspector, 4);
  await nextTick();
  expect(inspector.querySelector('.ap-preview-progress')).not.toBeNull();
  expect(inspector.querySelector('img')).not.toBeNull();
  expect(factor.value).toBe(4);
  expect(root.querySelector('.ap-declared-numeric')).toBeNull();
  expect(factor).not.toHaveProperty('hidden',true);
  expect(factor.callback).toHaveBeenCalledTimes(2);
  inspector.querySelector<HTMLButtonElement>('header button')!.click();
  await nextTick();
  for (const [label, mode] of [['Strong stretch', 'strong'], ['No stretch', 'none'], ['Stretch', 'normal']]) {
    button(root, label).click();
    await vi.waitFor(() => expect(requests.at(-1)?.target.mode).toBe(mode));
  }
  expect(factor.value).toBe(4);
});

test('native widget edits and undo are reflected in the open Inspector without writing back', async () => {
  const {mount}=setup();
  const {root,toggle,factor}=mount(1);
  toggle();
  await vi.waitFor(()=>expect(root.querySelector('img')).not.toBeNull());
  button(root,'Open image').click();
  const read=()=>document.querySelector<HTMLInputElement>('.ap-inspector input[data-slot=number-field-input]')?.value;
  await vi.waitFor(()=>expect(read()).toBe('2'));
  for(const value of [3.2,2]) {
    factor.value=value;
    await vi.waitFor(()=>expect(read()).toBe(String(value)));
  }
  expect(factor.callback).not.toHaveBeenCalled();
});

test('pending parameter edits retain the previous image until success and expose failures', async () => {
  const { mount } = setup();
  const { root, toggle } = mount(1);
  toggle();
  await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
  const previous = root.querySelector('img')!.src;
  let finish!: (response: Response) => void;
  const delayed = vi.fn(() => new Promise<Response>(resolve => { finish = resolve; }));
  app.api.fetchApi.mockImplementationOnce(delayed);
  setNumber(root, 5);
  await vi.waitFor(() => expect(delayed).toHaveBeenCalledOnce());
  expect(root.querySelector('img')!.src).toBe(previous);
  expect(root.querySelector('.ap-preview-progress')).not.toBeNull();
  const canvas = document.createElement('canvas');
  canvas.width = 64;
  const next = canvas.toDataURL();
  finish(Response.json({ image: next.split(',')[1], frames: [], version: 'v2' }));
  await vi.waitFor(() => expect(root.querySelector('img')!.src).toBe(next));
  expect(root.querySelector('.ap-preview-progress')).toBeNull();
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ error: { code: 'FITS_INVALID' } }, { status: 422 }));
  setNumber(root, 6);
  await vi.waitFor(() => expect(root.textContent).toContain('FITS_INVALID'));
  expect(root.querySelector('details')?.open).toBe(false);
  expect(root.innerText).not.toContain('FITS_INVALID');
  expect(root.innerText).toContain('Cannot read the FITS image');
  expect(root.querySelector('img')).toBeNull();
  expect(root.querySelector('.ap-preview-progress')).toBeNull();
});

test('broken frames keep the frame list and allow going forward', async () => {
  const { mount, requests } = setup(true);
  const { root, toggle } = mount(1);
  toggle();
  await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
  button(root, '▶').click();
  await vi.waitFor(() => expect(root.textContent).toContain('broken header'));
  button(root, '▶').click();
  await vi.waitFor(() => expect(requests.at(-1)?.target.frame).toBe('c'));
  expect(root.textContent).toContain('3 / 3');
});

test('edits refresh only the edited node and pause in background', async () => {
  const { mount, workflow, requests } = setup();
  const a = mount(1), b = mount(2);
  a.toggle();
  b.toggle();
  await vi.waitFor(() => expect(requests).toHaveLength(2));
  setNumber(a.root, 6);
  await vi.waitFor(() => expect(requests).toHaveLength(3));
  expect(requests[2].target.node).toBe('1');
  const tab = workflow.activeWorkflow;
  workflow.activeWorkflow = { id: 'other' };
  await nextTick();
  const count = requests.length;
  setNumber(b.root, 5);
  await nextTick();
  expect(requests).toHaveLength(count);
  workflow.activeWorkflow = tab;
  await vi.waitFor(() => expect(requests.at(-1)?.graph['2'].inputs.factor).toBe(5));
  expect(a.factor.value).toBe(6);
  b.toggle();
  await nextTick();
  b.toggle();
  await nextTick();
  expect(b.root.textContent).not.toMatch(/Live|Refresh/);
});

test('folder source keeps its source widget, named output edge and numeric Autogrow order', () => {
  const folder = (id: number) => ({ id, comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', value: 'dir' + id }] });
  const parents = [folder(10), folder(2)];
  const aggregate = { id: 3, graph: {}, comfyClass: 'FixtureAggregate', inputs: [{ name: 'folders.folder10' }, { name: 'folders.folder2' }],
    getInputNode: (i: number) => parents[i], getInputLink: () => ({ origin_slot: 0 }) };
  const batch = { id: 4, graph: {}, comfyClass: 'FixtureMultiplyPixelsBatch', inputs: [{ name: 'image' }],
    getInputNode: () => parents[1], getInputLink: () => ({ origin_slot: 0 }) };
  const bindings = new Map<string, NodeBinding>();
  for (const entry of [
    binding(parents[0].comfyClass, { inputs: [field('source', 'ASTRO_FOLDER_SOURCE')], outputs: [field('folder_path', 'FOLDER_PATH')] }),
    binding(aggregate.comfyClass, { inputs: [{ ...field('folders', 'FOLDER_PATH'), prefix: 'folder' }] }),
    binding(batch.comfyClass, { inputs: [field('image', 'FOLDER_PATH')] }),
  ]) bindings.set(entry.node_type, entry);
  const graph = graphInputs({ rootGraphOrUndefined: { nodes: [...parents, aggregate, batch] } } as unknown as ComfyApp, bindings);
  expect(graph['2'].inputs).toEqual({ source: 'dir2' });
  expect(graph['4'].inputs.image).toEqual({ node: '2', port: 'folder_path' });
  expect(graph['3'].inputs.folders).toEqual([{ node: '2', port: 'folder_path' }, { node: '10', port: 'folder_path' }]);
});


test.each([true, false])('only the final view closing stops auto preview, inspector closed first = %s', async first => {
  const { mount, requests } = setup();
  const { root, toggle } = mount(1);
  toggle();
  await vi.waitFor(() => expect(requests).toHaveLength(1));
  button(root, 'Open image').click();
  await vi.waitFor(() => expect(document.querySelector('.ap-inspector')).not.toBeNull());
  const inspector = document.querySelector<HTMLElement>('.ap-inspector')!;
  const close = () => inspector.querySelector<HTMLButtonElement>('header button')!.click();
  if (first) close(); else toggle();
  await nextTick();
  expect(inspector.querySelector('[aria-label="Refresh"]')).toBeNull();
  setNumber(root, 3);
  setNumber(root, 4);
  await vi.waitFor(() => expect(requests.at(-1)?.graph['1'].inputs.factor).toBe(4));
  expect(requests.filter(r => r.graph['1'].inputs.factor === 3)).toHaveLength(0);
  if (first) toggle(); else close();
  await nextTick();
  toggle();
  await nextTick();
  expect(root.textContent).not.toMatch(/Live|Refresh/);
});


test('Inspector requests input and result together for every stretch and supports all layouts', async () => {
  const { mount, requests } = setup();
  const { root, toggle } = mount(1);
  toggle();
  await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
  button(root, 'Open image').click();
  await vi.waitFor(() => expect(document.querySelector('.ap-inspector [data-mode="side"]')).not.toBeNull());
  expect(requests.map(r => r.target.mode)).toEqual(['normal', 'normal']);
  expect(requests[1].target.compare_input).toBe('image');
  const inspector = document.querySelector<HTMLElement>('.ap-inspector')!;
  const modes = inspector.querySelectorAll<HTMLButtonElement>('.ap-inspector-modes button');
  expect(modes).toHaveLength(3);
  for (const [index, name] of ['side', 'wipe', 'single'].entries()) {
    modes[index].click();
    await nextTick();
    expect(inspector.querySelector('[data-mode]')!.getAttribute('data-mode')).toBe(name);
  }
  expect(requests).toHaveLength(2);
  for (const [label, mode] of [['No stretch','none'],['Strong stretch','strong'],['Stretch','normal']]) {
    button(inspector,label).click();
    await vi.waitFor(()=>expect(requests.at(-1)?.target).toMatchObject({mode,compare_input:'image'}));
  }
  expect(requests).toHaveLength(5);
  inspector.querySelector<HTMLButtonElement>('header button')!.click();
});

test('a delayed aborted response cannot replace a fresh preview', async () => {
  const { mount } = setup();
  const { root, toggle } = mount(1);
  let finish!: (value: Response) => void;
  const old = new Promise<Response>(resolve => { finish = resolve; });
  const delayed = vi.fn(() => old);
  app.api.fetchApi.mockImplementationOnce(delayed);
  toggle();
  await vi.waitFor(() => expect(delayed).toHaveBeenCalledOnce());
  button(root, 'Strong stretch').click();
  await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
  const fresh = root.querySelector('img')!.src;
  finish(Response.json({ frames: [], image: 'old', version: 'old' }));
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(root.querySelector('img')!.src).toBe(fresh);
  expect(button(root, 'Strong stretch').getAttribute('aria-pressed')).toBe('true');
});

test('invalid, read-only and select-only edits never commit a new parameter', () => {
  const { mount, host } = setup();
  const { root, factor } = mount(1);
  setNumber(root, 11);
  setNumber(root, 0.01);
  Object.assign(host.canvas, { read_only: true });
  setNumber(root, 3);
  Object.assign(host.canvas, { read_only: false, selectOnly: true });
  setNumber(root, 4);
  expect(factor.value).toBe(2);
  expect(factor.callback).not.toHaveBeenCalled();
});


test.each([true, false])('declared selection requests only members and preserves missing names, single = %s', async single => {
  const { mountSelectionWidget } = await import('../../src/node_components/selectionWidget');
  const parent = { id: 1, comfyClass: 'AstroPhotoFolderSource', widgets: [{ name: 'source', value: 'C:/frames' }] };
  const type = single ? 'AstroPhotoExtractFile' : 'AstroPhotoExtractFiles';
  const saved = single ? 'gone.fit' : '["one.fit","gone.fit"]';
  const root = document.body.appendChild(document.createElement('div'));
  const change = vi.fn();
  const node = {
    id: 2, comfyClass: type, graph: { change }, inputs: [{ name: 'folder_path', link: 1 }],
    getInputLink: () => ({ origin_slot: 0 }), getInputNode: () => parent,
    size: [300, 200], computeSize: () => [300, 200], setSize: vi.fn(),
    addDOMWidget(name: string, _kind: string, element: HTMLElement, options: {
      getValue: () => string; setValue: (value: string) => void;
    }) {
      root.append(element);
      return { name, element, node, onRemove: vi.fn(),
        get value() { return options.getValue(); }, set value(v: string) { options.setValue(v); } };
    },
  };
  const host = { ...app, rootGraphOrUndefined: { nodes: [parent, node] } } as unknown as ComfyApp;
  const requests: { target: object; graph: ReturnType<typeof graphInputs> }[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, options: RequestInit) => {
    if (path.endsWith('/node-components/widgets')) return Response.json({ nodes: [
      binding(parent.comfyClass, { inputs: [field('source', 'ASTRO_FOLDER_SOURCE')], outputs: [field('folder_path', 'FOLDER_PATH')] }),
      binding(type, { inputs: [field('folder_path', 'FOLDER_PATH')], parameters: [
        { ...field('selection', single ? 'FileSelection' : 'FileSelections'), relative_to: { direction: 'input', port: 'folder_path' } },
      ] }),
    ] });
    if (!path.endsWith('/node-components/preview')) throw new Error(path);
    requests.push(JSON.parse(String(options.body)));
    return Response.json({ frames: [{ id: '1', name: 'one.fit' }] });
  });
  const { widget } = mountSelectionWidget(host, node as never, 'selection', single);
  try {
    widget.value = saved;
    await vi.waitFor(() => expect(root.textContent).toContain('Selected files missing. Update selection · gone.fit'));
    expect(widget.value).toBe(saved);
    expect(change).not.toHaveBeenCalled();
    expect(requests).toHaveLength(1);
    expect(requests[0].target).toEqual({ node: '2', port: 'folder_path', direction: 'input', members_only: true });
    expect(requests[0].graph['2'].inputs.folder_path).toEqual({ node: '1', port: 'folder_path' });
    expect(requests[0].graph['1'].inputs.source).toBe('C:/frames');
  } finally { widget.onRemove?.(); root.remove(); }
});

test('upstream edits only mark downstream stale until it reopens', async () => {
  const { mount, requests } = setup();
  const a = mount(1), b = mount(2);
  Object.assign(b.node, { inputs: [{ name: 'image', link: 1 }],
    getInputNode: () => a.node, getInputLink: () => ({ origin_slot: 0 }) });
  b.toggle();
  await vi.waitFor(() => expect(b.root.querySelector('img')).not.toBeNull());
  setNumber(a.root, 3);
  await vi.waitFor(() => expect(b.root.textContent).toContain('Upstream changed'));
  expect(requests).toHaveLength(1);
  b.toggle();
  await nextTick();
  b.toggle();
  await vi.waitFor(() => expect(requests[1]?.graph['1'].inputs.factor).toBe(3));
  expect(requests[1].target.node).toBe('2');
});

test('a new selected set automatically loads without the old frame cursor', async () => {
  const { mount, requests } = setup(true, true);
  const { root, toggle, node } = mount(1);
  const selection = { name: 'selection', value: '["a.fit"]', callback: vi.fn() };
  node.widgets.push(selection as unknown as typeof node.widgets[number]);
  toggle();
  await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
  selection.value = '["c.fit"]';
  await vi.waitFor(() => expect(requests).toHaveLength(2));
  expect(requests[1].graph['1'].inputs.selection).toBe('["c.fit"]');
  expect(requests[1].target.frame).toBeUndefined();
});


test('switching resolution and remounting a workflow keep the selected sequence frame', async () => {
  const { defaultPreviewFactor } = await import('../../src/node_components/preview/settings');
  const initial = defaultPreviewFactor.value;
  const { mount, requests, workflow } = setup(true, true);
  const { root, toggle } = mount(1);
  try {
    toggle();
    await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
    button(root, '▶').click();
    await vi.waitFor(() => expect(root.textContent).toContain('broken header'));
    button(root, '▶').click();
    await vi.waitFor(() => expect(root.textContent).toContain('3 / 3'));
    defaultPreviewFactor.value = initial === 2 ? 4 : 2;
    await vi.waitFor(() => expect(requests).toHaveLength(4));
    expect(requests[3].target.frame).toBe('c');
    const original = workflow.activeWorkflow;
    workflow.activeWorkflow = { id: 'other' };
    await nextTick();
    dispose.pop()!();
    workflow.activeWorkflow = original;
    mount(1);
    await vi.waitFor(() => expect(requests[4]?.target.frame).toBe('c'));
  } finally { defaultPreviewFactor.value = initial; }
});

test('rewiring a different slot of the same source clears the old image before rendering', async () => {
  const { mount, requests } = setup();
  const a = mount(1), b = mount(2);
  a.node.comfyClass = 'FixtureSplitPlanes';
  b.bindings.set(a.node.comfyClass, binding(a.node.comfyClass, {
    outputs: ['red', 'green_1', 'green_2', 'blue'].map(name => field(name, 'IMAGE_PATH')),
  }));
  let slot = 0;
  const input = { name: 'image', link: 1 };
  Object.assign(b.node, { inputs: [input], getInputNode: () => a.node, getInputLink: () => ({ origin_slot: slot }) });
  b.toggle();
  await vi.waitFor(() => expect(b.root.querySelector('img')).not.toBeNull());
  expect(requests[0].graph['2'].inputs.image).toEqual({ node: '1', port: 'red' });
  let finish!: (response: Response) => void;
  const pending = vi.fn((_path: string, _options: RequestInit) => new Promise<Response>(resolve => { finish = resolve; }));
  app.api.fetchApi.mockImplementationOnce(pending);
  slot = 3;
  input.link = 2;
  await vi.waitFor(() => expect(pending).toHaveBeenCalledOnce());
  expect(requests).toHaveLength(1);
  expect(b.root.querySelector('img')).toBeNull();
  expect(JSON.parse(String(pending.mock.calls[0][1].body)).graph['2'].inputs.image.port).toBe('blue');
  finish(Response.json({ frames: [] }));
});

test('RGB Inspector changes comparison port and label without changing the algorithm',async()=>{
  const {mount,requests}=setup(false,false,true);
  const {root,toggle}=mount(1);
  toggle();
  await vi.waitFor(()=>expect(root.querySelector('img')).not.toBeNull());
  button(root,'Open image').click();
  await vi.waitFor(()=>expect(document.querySelector('.ap-inspector')).not.toBeNull());
  expect(document.querySelector('.ap-inspector')!.textContent).not.toContain('Image comparison');
  for(const port of ['red','green','blue']){
    if(port!=='red'){
      await page.getByRole('combobox',{name:'Comparison input'}).click();
      await page.getByRole('option',{name:port,exact:true}).click();
    }
    await vi.waitFor(()=>expect(requests.at(-1)?.target.compare_input).toBe(port));
    await vi.waitFor(()=>expect(document.querySelector('.ap-inspector img[alt="'+port+'"]')).not.toBeNull());
    expect(requests.at(-1)?.graph).toEqual(requests[0].graph);
  }
});

test.each(['ASTRO_FOLDER_SOURCE','FileSelections'])('reopening after changing upstream %s clears the old frame',async type=>{
  const {mount,requests}=setup(true);
  const parent=mount(1), child=mount(2);
  const fieldName=type==='FileSelections'?'selection':'source';
  parent.node.comfyClass='Parent';
  const widget={name:fieldName,value:type==='FileSelections'?'["a.fit"]':'A'};
  parent.node.widgets.push(widget);
  child.bindings.set('Parent',binding('Parent',{parameters:[field(fieldName,type)],outputs:[field('result','FOLDER_PATH')]}));
  Object.assign(child.node,{inputs:[{name:'image',link:1}],getInputNode:()=>parent.node,getInputLink:()=>({origin_slot:0})});
  child.toggle();
  await vi.waitFor(()=>expect(child.root.querySelector('img')).not.toBeNull());
  child.toggle();
  await nextTick();
  widget.value=type==='FileSelections'?'["b.fit"]':'B';
  child.toggle();
  await vi.waitFor(()=>expect(requests).toHaveLength(2));
  expect(requests[1].target.frame).toBeUndefined();
  expect(requests[1].graph['1'].inputs[fieldName]).toBe(widget.value);
});

test('muted upstream reports the actual missing input and clears the old image',async()=>{
  const {mount}=setup();
  const a=mount(1), b=mount(2);
  Object.assign(b.node,{inputs:[{name:'image',link:1}],getInputNode:()=>a.node,getInputLink:()=>({origin_slot:0})});
  b.toggle();
  await vi.waitFor(()=>expect(b.root.querySelector('img')).not.toBeNull());
  a.node.mode=2;
  app.api.fetchApi.mockImplementationOnce(async()=>Response.json({error:{code:'SOURCE_NOT_FOUND',
    details:{missing_node:'12',missing_port:'image'}}},{status:404}));
  await vi.waitFor(()=>expect(b.root.querySelector('img')).toBeNull());
  await vi.waitFor(()=>expect(b.root.textContent).toContain('12 / image'));
});

test('required links wait locally in both views and resume when wired',async()=>{
  const {mount,requests}=setup();
  const a=mount(1), b=mount(2);
  const config=b.bindings.get(b.node.comfyClass) as Declared;
  a.node.comfyClass='Source';
  b.bindings.set('Source', binding('Source',{outputs:[field('result','IMAGE_PATH')]}));
  config.definition.inputs[0].required=true;
  b.toggle();
  await vi.waitFor(()=>expect(b.root.textContent).toContain('Waiting for input'));
  expect(b.root.textContent).not.toContain('Strong stretch');
  button(b.root,'Open image').click();
  await vi.waitFor(()=>expect(document.querySelector('.ap-inspector')?.textContent).toContain('Waiting for input'));
  expect(requests).toHaveLength(0);
  Object.assign(b.node,{inputs:[{name:'image',link:1}],getInputNode:()=>a.node,getInputLink:()=>({origin_slot:0})});
  await vi.waitFor(()=>expect(b.root.querySelector('img')).not.toBeNull());
  expect(requests).toHaveLength(1);
  expect(b.root.textContent).toContain('Strong stretch');
});

test('empty source and empty selection wait without posting, then resume',async()=>{
  const {mount,requests}=setup();
  const b=mount(1);
  const config=b.bindings.get(b.node.comfyClass) as Declared;
  config.definition.inputs=[{...field('source','ASTRO_FILE_SOURCE'),required:true}];
  config.definition.parameters=[field('selection','FileSelection')];
  const source={name:'source',value:'',callback:vi.fn()};
  const selection={name:'selection',value:'',callback:vi.fn()};
  b.node.widgets.push(source as unknown as typeof b.factor,selection as unknown as typeof b.factor);
  b.toggle();
  await vi.waitFor(()=>expect(b.root.textContent).toContain('Choose an image file'));
  source.value='C:/a.fit';
  await vi.waitFor(()=>expect(b.root.textContent).toContain('Select files to process'));
  expect(requests).toHaveLength(0);
  selection.value='a.fit';
  await vi.waitFor(()=>expect(b.root.querySelector('img')).not.toBeNull());
  expect(requests).toHaveLength(1);
});

test('missing RGB channels are named together without a server error',async()=>{
  const {mount,requests}=setup(false,false,true);
  const b=mount(1);
  const config=b.bindings.get(b.node.comfyClass) as Declared;
  for(const field of config.definition.inputs) field.required=true;
  b.toggle();
  await vi.waitFor(()=>expect(b.root.textContent).toContain('red, green, blue'));
  expect(requests).toHaveLength(0);
});

test('editing one Inspector leaves the sibling native widget and default alone', async () => {
  const { mount } = setup();
  const a = mount(12);
  const b = mount(27);
  a.toggle();
  await vi.waitFor(() => expect(a.root.querySelector('img')).not.toBeNull());
  button(a.root, 'Open image').click();
  await vi.waitFor(() => expect(document.querySelector('.ap-inspector input[data-slot=number-field-input]')).not.toBeNull());
  const panel = document.querySelector<HTMLElement>('.ap-inspector')!;
  setNumber(panel, 4);
  await nextTick();
  expect(a.factor.value).toBe(4);
  expect(b.factor.value).toBe(2);
  expect(b.factor.callback).not.toHaveBeenCalled();
  expect(a.node.widgets.filter(w => w.name === 'factor')).toHaveLength(1);
  expect(a.widget.serialize).toBe(false);
  panel.querySelector<HTMLButtonElement>('header button')!.click();
});

test.each(['side','wipe'])('unchanged storage polls preserve zoomed %s file comparison', async mode => {
  const { host, mount, requests } = setup(false,false,false,true);
  const session = startStorageSession(host);
  dispose.push(() => session.dispose());
  await vi.waitFor(() => expect(session.ready.value).toBe(true));
  const { root, toggle } = mount(1);
  toggle();
  await vi.waitFor(() => expect(root.querySelector('img')).not.toBeNull());
  button(root,'Open image').click();
  await vi.waitFor(() => expect(document.querySelector('.ap-inspector-images[data-mode="side"]')).not.toBeNull());
  const inspector = document.querySelector<HTMLElement>('.ap-inspector')!;
  if (mode === 'wipe') inspector.querySelectorAll<HTMLButtonElement>('.ap-inspector-modes button')[1].click();
  await nextTick();
  const area = inspector.querySelector<HTMLElement>('.ap-inspector-images')!;
  for (let i=0;i<8;i++) area.dispatchEvent(new WheelEvent('wheel',{deltaY:-1}));
  await nextTick();
  expect(inspector.querySelector('.ap-inspector-zoom-hud')?.textContent).toContain('248%');
  expect(area.dataset.mode).toBe(mode);
  const images = [...area.querySelectorAll('img')];
  expect(images).toHaveLength(2);
  expect(requests.map(r=>r.target.mode)).toEqual(['normal','none']);
  for (let i=0;i<3;i++) {
    await session.refresh();
    await nextTick();
    expect(area.dataset.mode).toBe(mode);
    expect(requests).toHaveLength(2);
    expect(images.every(img=>area.contains(img))).toBe(true);
    expect(inspector.querySelector('.ap-inspector-zoom-hud')?.textContent).toContain('248%');
  }
  button(inspector,'Strong stretch').click();
  await vi.waitFor(() => expect(requests.map(r=>r.target.mode)).toEqual(['normal','none','strong','none']));
  await vi.waitFor(() => expect(area.dataset.mode).toBe(mode));
});

test.each([false,true])('crop fields persist across collapse, three inspector modes and external edits, batch=%s',async batch=>{
  const {mount,requests}=setup(batch,false,false,false,true);
  const {node,root,toggle}=mount(12);
  const inputs=(el:ParentNode)=>Array.from(el.querySelectorAll<HTMLInputElement>('.ap-crop-fields input'));
  const values=(el:ParentNode)=>inputs(el).map(i=>i.value);
  expect(inputs(root)).toHaveLength(4);
  expect(requests).toHaveLength(0);
  toggle();
  await vi.waitFor(()=>expect(values(root)).toEqual(['0','0','600','300']));
  const edit=async (el:ParentNode,i:number,value:number)=>{
    const input=inputs(el)[i];
    input.value=String(value);
    input.dispatchEvent(new Event('change',{bubbles:true}));
    await nextTick();
  };
  await edit(root,2,240);
  await edit(root,0,60);
  expect(node.widgets[0].value).toEqual([60,0,240,300]);
  button(root,'Open image').click();
  await vi.waitFor(()=>expect(document.querySelectorAll('.ap-inspector .ap-crop')).toHaveLength(2));
  const panel=document.querySelector<HTMLElement>('.ap-inspector')!;
  const modes=panel.querySelectorAll<HTMLButtonElement>('.ap-inspector-modes button');
  expect(modes[1].disabled).toBe(false);
  const output=panel.querySelectorAll('.ap-crop')[1];
  expect(output.querySelector('image:last-of-type')?.getAttribute('width')).toBe('240');
  expect(output.querySelector('image:last-of-type')?.getAttribute('x')).toBe('60');
  expect(output.querySelector('[data-handle]')).toBeNull();
  expect(output.querySelector('path[fill="black"]')).not.toBeNull();
  modes[1].click();
  await nextTick();
  expect(panel.querySelector('[data-mode="wipe"]')).not.toBeNull();
  expect(panel.querySelector('[data-handle]')).toBeNull();
  modes[2].click();
  await nextTick();
  expect(panel.querySelector('.ap-crop[data-editable=true]')).not.toBeNull();
  button(panel,'result').click();
  await nextTick();
  expect(panel.querySelector('.ap-crop[data-editable=false]')).not.toBeNull();
  expect(values(panel)).toEqual(values(root));
  await edit(panel,0,500);
  expect(node.widgets[0].value).toEqual([60,0,240,300]);
  await edit(panel,0,80);
  await vi.waitFor(()=>expect(values(root)[0]).toBe('80'));
  await vi.waitFor(()=>expect(requests.at(-1)?.graph['12'].inputs.area).toEqual([80,0,240,300]));
  panel.querySelector<HTMLButtonElement>('header button')!.click();
  await nextTick();
  toggle();
  await nextTick();
  const count=requests.length;
  node.widgets[0].value=[10,12,200,180];
  await vi.waitFor(()=>expect(values(root)).toEqual(['10','12','200','180']));
  expect(requests).toHaveLength(count);
});

test('crop accepts a complete rectangle while collapsed before any image request',async()=>{
  const {mount,requests}=setup(false,false,false,false,true);
  const {root,node}=mount(12);
  const inputs=root.querySelectorAll<HTMLInputElement>('.ap-crop-fields input');
  for (const [index,value] of [10,20,300,200].entries()) {
    inputs[index].value=String(value);
    inputs[index].dispatchEvent(new Event('change',{bubbles:true}));
    await nextTick();
    if (index<3) expect(node.widgets[0].value).toBeNull();
  }
  expect(node.widgets[0].value).toEqual([10,20,300,200]);
  expect(node.graph.beforeChange).toHaveBeenCalledOnce();
  expect(node.graph.afterChange).toHaveBeenCalledOnce();
  expect(requests).toHaveLength(0);
});

test('paired input keeps its own version before, inside and after inspector',async()=>{
  const {mount}=setup(false,false,false,false,true);
  const {root,node,toggle}=mount(12);
  const status=()=>previewStatus.get(node)?.get('crop')?.();
  const input={direction:'input',port:'image',state:'ready',version:'v1'};
  toggle();
  await vi.waitFor(()=>expect(status()).toMatchObject(input));
  button(root,'Open image').click();
  await vi.waitFor(()=>expect(document.querySelectorAll('.ap-inspector .ap-crop')).toHaveLength(2));
  expect(status()).toMatchObject(input);
  const panel=document.querySelector<HTMLElement>('.ap-inspector')!;
  button(panel,'result').click();
  await nextTick();
  expect(status()).toMatchObject({direction:'output',port:'result',state:'ready',version:'v2'});
  button(panel,'image').click();
  await nextTick();
  expect(status()).toMatchObject(input);
  panel.querySelector<HTMLButtonElement>('header button')!.click();
  await nextTick();
  expect(status()).toMatchObject(input);
});
