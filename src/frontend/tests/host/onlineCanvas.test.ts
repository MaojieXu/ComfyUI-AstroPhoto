import { expect, test, vi } from 'vitest';
import type { ComfyApp } from '../../src/host/comfy';
import { validParameter } from '../../src/node_components/parameterBinding';
import { onlineCanvas } from '../../src/host/onlineCanvas';

vi.mock('../../src/host/workflowCache', () => ({
  cacheNode: async () => ({tab_id:'A',node_id:'7'}),
  workflowCache: () => ({canvases: () => [{canvas_id:'A',active:true}]})
}));
vi.mock('../../src/node_components/bindings', () => ({
  nodeBindings: async () => new Map([['Filter', {mode:'declared', definition:{
    inputs:[], extra_inputs:[], parameters:[{id:'selection',type:'FileSelections'},{id:'name',type:'String'}]
  }}]])
}));

test('FileSelections checks canonical widget values without changing ordinary strings', async () => {
  let selected: string[] = [];
  const widget = {name:'selection', get value() { return JSON.stringify(selected); },
    set value(value: string) { selected = JSON.parse(value); }};
  const name = {name:'name',value:''};
  const node = {id:7,type:'Filter',widgets:[widget,name]};
  const graph = {nodes:[node],serialize:()=>({nodes:[{id:7,type:'Filter'}],links:[]}),
    beforeChange:vi.fn(),afterChange:vi.fn(),change:vi.fn()};
  const canvas = {graph,allow_interaction:true,emitBeforeChange:vi.fn(),emitAfterChange:vi.fn(),setDirty:vi.fn()};
  const host = {rootGraph:graph,isGraphReady:true,canvas,canvasOrUndefined:canvas,
    extensionManager:{workflow:{activeWorkflow:{}}}} as unknown as ComfyApp;
  const update = (parameters:Record<string,string>) => onlineCanvas(host,
    {action:'draft_update',canvas_id:'A',node_id:7,parameters,expires_at:Date.now()+5000},
    async ()=>()=>true,()=>true,vi.fn());
  const spaced = '["a.fit", "b.fit"]';
  const parameters = {selection:spaced,name:spaced};
  expect(await update(parameters)).toMatchObject({state:'completed',render:'local',parameters});
  expect(selected).toEqual(['a.fit','b.fit']);
  expect(name.value).toBe(spaced);
  expect(await update(parameters)).toMatchObject({render:'unchanged'});
  expect(graph.change).toHaveBeenCalledOnce();
  await expect(update({selection:'["a","a"]'})).rejects.toThrow('INVALID_WIDGET_VALUE');
  expect(selected).toEqual(['a.fit','b.fit']);
});

test('a hidden preview reads fresh values and shares sequence without an edit', async () => {
  const widget = {name:'name',value:'first'};
  const node = {id:7,type:'Filter',comfyClass:'Filter',widgets:[widget],inputs:[]};
  const graph = {nodes:[node],serialize:()=>({nodes:[{id:7,type:'Filter'}],links:[]})};
  const host = {rootGraph:graph,rootGraphOrUndefined:graph,isGraphReady:true,canvas:{graph},canvasOrUndefined:{graph},
    extensionManager:{workflow:{activeWorkflow:{}}}} as unknown as ComfyApp;
  const edit = vi.fn();
  const read = (canvas_id='A') => onlineCanvas(host,
    {action:'draft_preview',canvas_id,node_id:7,expires_at:Date.now()+5000},async ()=>()=>true,()=>true,edit);
  const first = await read();
  widget.value='second';
  const second = await read();
  expect(second).toMatchObject({node_id:7, graph:{7:{inputs:{name:'second'}}}});
  expect(Reflect.get(second,'sequence')).toBeGreaterThan(Reflect.get(first,'sequence'));
  await expect(read('B')).rejects.toThrow('CANVAS_TARGET_CHANGED');
  expect(edit).not.toHaveBeenCalled();
});

test('draft_run requires current revision even for an unsaved root and never edits', async () => {
  const graph={nodes:[],serialize:()=>({nodes:[],links:[]})};
  const api={fetchApi:vi.fn(async()=>Response.json({id:'job'}))};
  const canvas={graph,allow_interaction:true};
  const host={rootGraph:graph,isGraphReady:true,canvas,canvasOrUndefined:canvas,api,
    extensionManager:{workflow:{activeWorkflow:{isTemporary:true}}}} as unknown as ComfyApp;
  const edit=vi.fn();
  const run=(revision:string)=>onlineCanvas(host,{action:'draft_run',canvas_id:'A',command_id:'job',
    revision,expires_at:Date.now()+5000},async()=>()=>true,()=>true,edit,()=> 'live');
  await expect(run('old')).rejects.toThrow('GRAPH_CONFLICT');
  expect(api.fetchApi).not.toHaveBeenCalled();
  expect(await run('live')).toEqual({canvas_id:'A',state:'completed',task_id:'job',reused:true});
  expect(edit).not.toHaveBeenCalled();
});

test('geometry, primitive and file selection contracts use source coordinates and JSON types', () => {
  for (const [type, ok, bad] of [
    ['Rect', [[1,2,8,9],null], [[-1,2,8,9],[1,2,0,9],[1,2,3]]],
    ['Points', [[[1,2],[3,4]],[]], [[[-1,1]],[[1.2,2]],[[1]]]],
    ['Boolean',[true,false],[0,'true']], ['Int',[0,2],[0.5,'1']],
    ['Combo',['stop','skip'],['invalid',0]],
    ['FileSelections',['[]','["b","a"]'],['["a","a"]','["dir/a"]','{}',[]]],
  ] as const) {
    const field = {id:'p',display_name:'p',type,options:['stop','skip']};
    for (const value of ok) expect(validParameter(field,value)).toBe(true);
    for (const value of bad) expect(validParameter(field,value)).toBe(false);
  }
});
