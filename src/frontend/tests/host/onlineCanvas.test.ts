import { expect, test, vi } from 'vitest';
import type { ComfyApp } from '../../src/host/comfy';
import { onlineCanvas } from '../../src/host/onlineCanvas';

vi.mock('../../src/host/workflowCache', () => ({
  workflowCache: () => ({canvases: () => [{canvas_id:'A',active:true}]})
}));
vi.mock('../../src/node_components/bindings', () => ({
  nodeBindings: async () => new Map([['Filter', {mode:'declared', definition:{
    inputs:[], parameters:[{id:'selection',type:'FileSelections'},{id:'name',type:'String'}]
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
