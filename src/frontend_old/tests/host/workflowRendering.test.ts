import { afterEach, expect, test, vi } from 'vitest';
import type { ComfyApp } from '../../src/host/comfy';
import { onlineCanvas } from '../../src/host/onlineCanvas';

const tabs = vi.hoisted(() => ({ active: 'A', changed: vi.fn() }));
vi.mock('../../src/host/workflowCache', () => ({
  workflowCache: () => ({ canvases: () => ['A','B'].map(canvas_id => ({ canvas_id, active: tabs.active === canvas_id })),
    changed: tabs.changed }),
}));
vi.mock('../../src/host/canvas', () => ({ canvasFactory: () => ({
  registered_node_types: { Scale: {} }, isValidConnection: () => true,
}) }));
vi.mock('../../src/node_components/bindings', () => ({
  previewStatus: new WeakMap(),
  nodeBindings: async () => new Map([['Scale', { mode: 'declared', definition: {
    inputs: [], extra_inputs: [], outputs: [], parameters: [
      {id:'factor', type:'Float', min:0, max:10, step:0.1, default:2},
      {id:'on_error', type:'Combo', options:['stop','skip'], default:'stop'},
    ],
  } }]]),
}));

afterEach(() => { tabs.active = 'A'; vi.restoreAllMocks(); tabs.changed.mockClear(); });

function setup() {
  const make = (id: number, factor: number) => ({
    id, type:'Scale', title:'scale', pos:[10,20], inputs: [] as { name:string }[], isInputConnected: () => true,
    widgets: [{name:'viewer', serialize:false, value:0, disabled:false},
      {name:'factor', value:factor, disabled:false, callback:vi.fn()},
      {name:'on_error', value:'stop', disabled:false}],
  });
  const nodes = [make(12,2),make(27,6)];
  const graph = { nodes, beforeChange:vi.fn(), afterChange:vi.fn(), change:vi.fn(),
    serialize: () => ({ version:0.4, links:[], nodes:nodes.map(({id,type,title,pos,widgets}) => {
      const fields = widgets.filter(w => w.serialize !== false);
      return {id,type,title,pos, widgets_values:fields.map(w=>w.value),
        widgets_values_named:Object.fromEntries(fields.map(w=>[w.name,w.value]))};
    }) }) };
  type Doc = ReturnType<typeof graph.serialize>;
  const canvas = { graph, read_only:false, allow_interaction:true, emitBeforeChange:vi.fn(),
    emitAfterChange:vi.fn(), setDirty:vi.fn(), ds:{scale:2,offset:[10,20]} };
  const load = vi.fn(async (doc:Doc) => {
    nodes.splice(0,nodes.length,...doc.nodes.map(n => ({...make(n.id,Number(n.widgets_values[0])),title:n.title,pos:n.pos})));
    return true;
  });
  const tracker = {initialState:graph.serialize(),captureCanvasState:vi.fn(),updateModified:vi.fn()};
  const queuePrompt = vi.fn();
  const host = { rootGraph:graph,canvas,canvasOrUndefined:canvas,isGraphReady:true,loadGraphData:load,queuePrompt,
    extensionManager:{workflow:{activeWorkflow:{isTemporary:true,changeTracker:tracker}}} } as unknown as ComfyApp;
  const edit = vi.fn();
  const access = vi.fn(async () => () => true);
  const call = (action:string, fields:object={}) => onlineCanvas(host,
    {action,canvas_id:'A',expires_at:Date.now()+10000,...fields},access,()=>true,edit);
  const update = (parameters:object) => call('draft_update',{node_id:12,parameters});
  return { graph, canvas, nodes, edit, load, tracker, call, update, access, queuePrompt };
}

test('named local edits, layout patch and inspection share live widgets and preserve siblings', async () => {
  const {graph, canvas, nodes, load, call, update, queuePrompt} = setup();
  const sibling = nodes[1];
  for (const [factor,render] of [[3,'local'],[4,'local'],[4,'unchanged']] as const)
    expect(await update({factor})).toMatchObject({render});
  expect(graph.change).toHaveBeenCalledTimes(2);
  expect(await call('draft_patch',{patch:[
    {op:'replace',path:'/nodes/0/pos/0',value:700},
    {op:'replace',path:'/nodes/0/title',value:'new'},
    {op:'replace',path:'/nodes/0/widgets_values_named/factor',value:5},
  ]})).toMatchObject({render:'local',updated_parameters:1,updated_layout:2});
  expect(nodes[1]).toBe(sibling);
  expect(nodes[0].widgets[1].callback).toHaveBeenCalledTimes(3);
  expect(canvas.ds).toEqual({scale:2,offset:[10,20]});
  expect(await call('draft_node',{node_id:12})).toMatchObject({parameters:{factor:5}});
  const summary = await call('draft_inspect');
  expect(summary).toMatchObject({nodes:[{id:12,type:'Scale'},{id:27,type:'Scale'}],edges:[]});
  expect(summary).not.toHaveProperty('workflow');
  expect(await call('draft_get')).toMatchObject({workflow:{nodes:[
    {pos:[700,20], title:'new', widgets_values:[5,'stop']},{widgets_values:[6,'stop']},
  ]}});
  expect(load).not.toHaveBeenCalled();
  expect(queuePrompt).not.toHaveBeenCalled();
});

test('named parameter checks are atomic even for disabled and connected widgets', async () => {
  const { graph, nodes, update, edit, call } = setup();
  for (const factor of [-0.1,10.1,0.05,'4',true,NaN,Infinity])
    await expect(update({factor})).rejects.toThrow('INVALID_WIDGET_VALUE');
  for (const parameters of [{},{pos:[]},{source:'x'},{viewer:1},{factor:3,on_error:'ignore'}])
    await expect(update(parameters)).rejects.toThrow();
  nodes[0].widgets[1].disabled = true;
  await expect(update({factor:4})).rejects.toThrow('WIDGET_NOT_EDITABLE');
  nodes[0].widgets[1].disabled = false;
  nodes[0].inputs.push({name:'factor'});
  await expect(update({factor:4})).rejects.toThrow('WIDGET_NOT_EDITABLE');
  expect(edit).not.toHaveBeenCalled();
  expect(graph.change).not.toHaveBeenCalled();
  nodes[0].inputs.pop();
  for (const factor of [0,10,0.1,0.1+0.2]) expect(await update({factor})).toMatchObject({render:'local'});
  nodes.shift();
  await expect(call('draft_update',{node_id:12,parameters:{factor:1}})).rejects.toThrow('NODE_NOT_FOUND');
});

test('a tab change during availability checks and a background target never write', async () => {
  const {call, access, graph, edit, load, canvas} = setup();
  canvas.read_only = true;
  expect(await call('draft_get')).toMatchObject({editable:false});
  await expect(call('draft_replace')).rejects.toThrow('CANVAS_READ_ONLY');
  canvas.read_only = false;
  access.mockImplementationOnce(async () => { tabs.active='B'; return () => true; });
  await expect(call('draft_update',{node_id:12,parameters:{factor:4}})).rejects.toThrow('CANVAS_TARGET_CHANGED');
  for (const action of ['draft_patch','draft_update','draft_replace'])
    await expect(call(action)).rejects.toThrow('CANVAS_TARGET_CHANGED');
  for (const fn of [edit,load,graph.change]) expect(fn).not.toHaveBeenCalled();
});

test('structural patch and replacement validate before loading and read back actual values', async () => {
  const { graph, load, call, tracker } = setup();
  const doc = graph.serialize();
  doc.nodes[0].widgets_values[0] = 3;
  await expect(call('draft_replace',{workflow:doc})).rejects.toThrow('CONFLICTING_WIDGET_VALUES');
  expect(load).not.toHaveBeenCalled();
  doc.nodes[0].widgets_values_named.factor = 3;
  expect(await call('draft_replace',{workflow:doc})).toMatchObject({render:'load'});
  expect(graph.serialize()).toEqual(doc);
  expect(await call('draft_patch',{patch:[{op:'remove',path:'/nodes/0'}]})).toMatchObject({render:'load'});
  expect(load).toHaveBeenCalledTimes(2);
  expect(graph.nodes.map(n=>n.id)).toEqual([27]);
  expect(tracker.initialState.nodes).toHaveLength(2);
  expect(tracker.updateModified).toHaveBeenCalledTimes(2);
});

test.each(['false','throw','partial','wrong widget','recovery'])('load failure %s restores or reports uncertainty', async fault => {
  vi.spyOn(console,'error').mockImplementation(() => {});
  const { load, call, graph, nodes } = setup();
  const before = graph.serialize();
  load.mockImplementationOnce(async () => {
    if (fault === 'throw') throw new Error('load');
    if (fault === 'partial') nodes.pop();
    if (fault === 'wrong widget') nodes[0].widgets[1].value = 9;
    return ['partial','wrong widget'].includes(fault);
  });
  if (fault === 'recovery') load.mockResolvedValueOnce(false);
  const reply = await call('draft_replace',{workflow:structuredClone(before)});
  expect(load).toHaveBeenCalledTimes(2);
  expect(reply).toMatchObject(fault === 'recovery' ? {state:'unconfirmed',error:'WORKFLOW_RESTORE_FAILED'}
    : {state:'rejected',restored:true});
  if (fault !== 'recovery') expect(graph.serialize()).toEqual(before);
  expect(tabs.changed).not.toHaveBeenCalled();
});
