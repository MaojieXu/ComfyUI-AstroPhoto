import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import { isRecord } from '../api/client';
import { nodeBindings, previewStatus, type Definition } from '../node_components/bindings';
import { validParameter, writeWidget } from '../node_components/parameterBinding';
import type { ComfyApp } from './comfy';
import { equalValue, resolvePatch, snapshot, validateWorkflow, type Draft } from './workflowDocument';
import { runCanvas } from './canvasRun';
import { previewSnapshot } from '../node_components/preview/graph';
import { cacheNode, workflowCache } from './workflowCache';
import { saveDraft } from './workflowActions';

type Request = Record<string,unknown>;
type Widget = NonNullable<LGraphNode['widgets']>[number];
type Change = { node:LGraphNode; widget:Widget; value:unknown; requested:unknown };
type Access = (ids:string[])=>Promise<(id:string)=>boolean>;
const widgets = (node:LGraphNode) => node.widgets?.filter(w=>w.serialize!==false) ?? [];

function planWidget(node:LGraphNode, definition:Definition, name:string, value:unknown) {
  const field = definition.parameters.find(p=>p.id===name) ??
    definition.inputs.find(p=>p.id===name && ['ASTRO_FILE_SOURCE','ASTRO_FOLDER_SOURCE'].includes(p.type));
  const widget = widgets(node).find(w=>w.name===name);
  const slot = node.inputs?.findIndex(port=>port.name===name) ?? -1;
  if (!widget || !field || widget.disabled || widget.computedDisabled || widget.options?.serialize===false ||
      (slot>=0 && node.isInputConnected(slot))) throw new Error('WIDGET_NOT_EDITABLE');
  if (!validParameter(field,value)) throw new Error('INVALID_WIDGET_VALUE');
  // Compare the widget's canonical form, then acknowledge the validated caller representation.
  const requested = value;
  if (field.type==='FileSelections') value=JSON.stringify(JSON.parse(String(value)));
  return { node, widget, value, requested };
}

function inspect(graph: Draft, definitions: Map<string,Definition>, id?:unknown) {
  const nodes = new Map(graph.nodes.map(n=>[n.id,n]));
  const edges = graph.links.flatMap(raw=>{
    if (!isRecord(raw) && !Array.isArray(raw)) throw new Error('INVALID_WORKFLOW_LINK');
    const [,a,i,b,j] = Array.isArray(raw) ? raw : [raw.id,raw.origin_id,raw.origin_slot,raw.target_id,raw.target_slot];
    if (id!==undefined && a!==id && b!==id) return [];
    const output = definitions.get(nodes.get(a)?.type ?? '')?.outputs[i];
    return [{ from:[a,output?.id ?? nodes.get(a)?.outputs?.[i]?.name], to:[b,nodes.get(b)?.inputs?.[j]?.name],
      origin_slot:i,target_slot:j }];
  });
  return { nodes:graph.nodes.filter(n=>id===undefined || n.id===id).map(({id,type})=>({id,type})),edges };
}

function validateFields(graph:Draft, definitions:Map<string,Definition>, local?:ComfyApp) {
  for (const n of graph.nodes) {
    const definition = definitions.get(n.type)!;
    const inputs = [...definition.inputs,...definition.extra_inputs];
    const typeName = (type:string)=>type==='Boolean' ? 'BOOLEAN' : type.toUpperCase();
    for (const [index,output] of (n.outputs ?? []).entries()) {
      const field = definition.outputs[index];
      if (!field || typeName(field.type)!==output.type) throw new Error('INVALID_OUTPUT_SLOT');
    }
    for (const input of n.inputs ?? []) {
      if (input.link==null) continue;
      const port = inputs.find(p=>p.id===input.name || (p.prefix && input.name.split('.').at(-1)?.startsWith(p.prefix)));
      if (!port || typeName(port.type)!==input.type) throw new Error('INVALID_INPUT_SLOT');
    }
    const fields = [...inputs.filter(p=>p.type.startsWith('ASTRO_')),...definition.parameters];
    const live = local?.rootGraph.nodes.find(node=>String(node.id)===String(n.id));
    const order = live ? widgets(live).map(w=>w.name) : fields.map(p=>p.id);
    const values = n.widgets_values ?? [];
    const named = n.widgets_values_named ?? {};
    if (values.length>fields.length || (named && Object.keys(named).some(k=>!fields.some(p=>p.id===k))))
      throw new Error('INVALID_WIDGET_LAYOUT');
    // Both native restoration modes must see the same value, even for a named-only document.
    const last = Math.max(values.length-1,...Object.keys(named).map(key=>order.indexOf(key)));
    for (let index=0;index<=last;index++) {
      const field = fields.find(p=>p.id===order[index]);
      if (!field) throw new Error('INVALID_WIDGET_LAYOUT');
      const keyed = Object.hasOwn(named,field.id);
      if (keyed && index<values.length && !equalValue(named[field.id],values[index]))
        throw new Error('CONFLICTING_WIDGET_VALUES');
      if (!keyed && index>=values.length) values[index]=field.default ?? (field.type.startsWith('ASTRO_') ? '' : null);
      let value = keyed ? named[field.id] : values[index];
      if (!validParameter(field,value)) throw new Error('INVALID_WIDGET_VALUE');
      if (field.type==='FileSelections') value=JSON.stringify(JSON.parse(String(value)));
      values[index]=value;
      named[field.id]=value;
    }
    if (last>=0) {
      n.widgets_values=values;
      n.widgets_values_named=named;
    }
  }
}

function planPatch(host:ComfyApp, before:Draft, after:Draft, definitions:Map<string,Definition>) {
  const {nodes:oldNodes,...oldRoot} = before;
  const {nodes,...root} = after;
  let reload = nodes.length!==oldNodes.length || !equalValue(root,oldRoot);
  const changes:Change[] = [];
  const layout:(()=>void)[] = [];
  const previous = new Map(oldNodes.map(n=>[n.id,n]));
  for (const [index,next] of nodes.entries()) {
    const prior = previous.get(next.id);
    const definition = definitions.get(next.type);
    if (!definition) throw new Error('NODE_NOT_REGISTERED');
    const live = host.rootGraph.nodes.find(n=>String(n.id)===String(next.id));
    if (!prior || !live || prior.type!==next.type) {
      reload = true;
      continue;
    }
    const {pos,title,widgets_values:values,widgets_values_named:named,...rest} = next;
    const {pos:xy,title:oldTitle,widgets_values:old,widgets_values_named:oldNamed,...original} = prior;
    if (oldNodes[index]?.id!==next.id || !equalValue(rest,original)) reload=true;
    if (!equalValue(pos,xy)) layout.push(()=>{ live.pos=[pos[0],pos[1]]; });
    if (title!==oldTitle) {
      if (title===undefined) reload=true;
      else layout.push(()=>{ live.title=title; });
    }
    if (equalValue(values,old) && equalValue(named,oldNamed)) continue;
    if (oldNamed && (!named || Object.keys(oldNamed).some(k=>!Object.hasOwn(named,k))))
      throw new Error('INVALID_WIDGET_LAYOUT');
    const controls = widgets(live);
    if (!values || values.length!==controls.length || (named && Object.keys(named).some(k=>!controls.some(w=>w.name===k))))
      throw new Error('INVALID_WIDGET_LAYOUT');
    for (const [slot,widget] of controls.entries()) {
      const key = widget.name;
      const positional = !equalValue(old?.[slot],values[slot]);
      const keyed = named && Object.hasOwn(named,key) && !equalValue(oldNamed?.[key],named[key]);
      if (!positional && !keyed) continue;
      if (positional && keyed && !equalValue(values[slot],named[key])) throw new Error('CONFLICTING_WIDGET_VALUES');
      const value = keyed ? named[key] : values[slot];
      if (named) named[key]=value;
      values[slot]=value;
      changes.push(planWidget(live,definition,key,value));
    }
  }
  return { reload, changes, layout };
}

export async function onlineCanvas(host:ComfyApp, request:Request, access:Access, connected:()=>boolean, beforeEdit:()=>void, revision?:()=>string|undefined) {
  const cache = workflowCache(host);
  if (!cache) throw new Error('CANVAS_UNAVAILABLE');
  const {action,canvas_id,node_id} = request;
  if (action==='draft_list') return {state:'completed',canvases:cache.canvases()};
  const store = host.extensionManager.workflow;
  function guard(write=true) {
    if (!connected()) throw new Error('CANVAS_UNAVAILABLE');
    if (Date.now()>Number(request.expires_at)) throw new Error('CANVAS_COMMAND_EXPIRED');
    if (!cache?.canvases().some(c=>c.canvas_id===canvas_id && c.active)) throw new Error('CANVAS_TARGET_CHANGED');
    const canvas = host.canvasOrUndefined;
    if (!host.isGraphReady || !canvas || canvas.graph!==host.rootGraph) throw new Error('ROOT_GRAPH_REQUIRED');
    if (write && (canvas.read_only || canvas.selectOnly || !canvas.allow_interaction)) throw new Error('CANVAS_READ_ONLY');
    if (write && canvas.isDragging) throw new Error('CANVAS_EDIT_IN_PROGRESS');
  }
  guard(false);
  const workflow = store.activeWorkflow;
  if (!workflow) throw new Error('CANVAS_UNAVAILABLE');
  const result = { state:'completed',canvas_id };
  const bindings = await nodeBindings(host);
  const definitions = new Map<string,Definition>();
  for (const [id,b] of bindings) if (b.mode==='declared') definitions.set(id,b.definition);
  const writing = ['draft_patch','draft_replace','draft_update'].includes(String(action));
  guard(writing);
  const graph = host.rootGraph;
  const initial = snapshot(host);
  const owned = (type:string)=>definitions.has(type);
  if (initial.nodes.some(n=>!owned(n.type))) throw new Error('NODE_SOURCE_RESTRICTED');
  if (action==='draft_run') {
    if (typeof request.command_id!=='string' || typeof request.revision!=='string')
      throw new Error('INVALID_CANVAS_COMMAND');
    const check = (verify=true)=>{
      guard(false);
      if (graph!==host.rootGraph || workflow!==store.activeWorkflow) throw new Error('CANVAS_TARGET_CHANGED');
      if (verify && revision?.()!==request.revision) throw new Error('GRAPH_CONFLICT');
    };
    check();
    const receipt = await runCanvas(host,request.command_id,check);
    return {...receipt,canvas_id,...(receipt.reused ? {} : {submitted_revision:request.revision})};
  }
  if (action==='draft_save' || action==='draft_save_as') {
    guard();
    return {...result,...await saveDraft(host,request,guard)};
  }
  const meta = {...result,modified:workflow.isModified || workflow.isTemporary,
    editable:!host.canvas.read_only && !host.canvas.selectOnly && host.canvas.allow_interaction};
  if (action==='draft_get') return {...meta,workflow:initial};
  if (action==='draft_inspect') return {...meta,...inspect(initial,definitions)};
  let changes:Change[] = [];
  let layout:(()=>void)[] = [];
  if (action==='draft_preview' || action==='draft_node' || action==='draft_update') {
    const node = graph.nodes.find(n=>String(n.id)===String(node_id));
    if (!node) throw new Error('NODE_NOT_FOUND');
    const definition = definitions.get(node.comfyClass || node.type);
    if (!definition) throw new Error('NODE_NOT_REGISTERED');
    if (action==='draft_preview') {
      const type = node.comfyClass || node.type;
      const available = await access([type]);
      if (!available(type)) throw new Error('NODE_SOFTWARE_UNAVAILABLE');
      const location = await cacheNode(host,node);
      guard(false);
      if (!location) throw new Error('STORAGE_NOT_OPEN');
      if (location.tab_id!==canvas_id || location.node_id!==String(node_id) ||
          graph!==host.rootGraph || !graph.nodes.includes(node) || (node.comfyClass || node.type)!==type)
        throw new Error('CANVAS_TARGET_CHANGED');
      if (node.mode===2 || node.mode===4) throw new Error('PREVIEW_UNAVAILABLE');
      if (graph.nodes.some(item=>!owned(item.comfyClass || item.type))) throw new Error('NODE_SOURCE_RESTRICTED');
      return {...result,node_id,...previewSnapshot(host,bindings)};
    }
    if (action==='draft_node') {
      const controls = widgets(node);
      return {...meta,...inspect(initial,definitions,node_id),node_id,type:node.comfyClass || node.type,
        editable_parameters:definition.parameters.filter(p=>{
          const widget = controls.find(w=>w.name===p.id);
          const slot = node.inputs?.findIndex(port=>port.name===p.id) ?? -1;
          return meta.editable && widget && !widget.disabled && !widget.computedDisabled &&
            widget.options?.serialize!==false && (slot<0 || !node.isInputConnected(slot));
        }).map(p=>p.id),
        inputs:initial.nodes.find(n=>n.id===node_id)?.inputs,outputs:initial.nodes.find(n=>n.id===node_id)?.outputs,
        results:Array.from(previewStatus.get(node)?.values() ?? [],read=>read()),
        source_inputs:Object.fromEntries(definition.inputs.filter(p=>p.type.startsWith('ASTRO_'))
          .map(p=>[p.id,controls.find(w=>w.name===p.id)?.value])),
        parameters:Object.fromEntries(definition.parameters
          .map(p=>[p.id,controls.find(w=>w.name===p.id)?.value])),
        preview_ports:[...definition.inputs.filter(p=>p.preview).map(p=>({direction:'input',port:p.id})),
          ...definition.outputs.filter(p=>p.preview).map(p=>({direction:'output',port:p.id}))]};
    }
    const type = node.comfyClass || node.type;
    const available = await access([type]);
    guard();
    if (graph!==host.rootGraph || !graph.nodes.includes(node) || (node.comfyClass || node.type)!==type)
      throw new Error('CANVAS_TARGET_CHANGED');
    if (!available(type)) throw new Error('NODE_SOFTWARE_UNAVAILABLE');
    if (!isRecord(request.parameters) || !Object.keys(request.parameters).length) throw new Error('INVALID_PARAMETERS');
    if (Object.keys(request.parameters).some(key=>!definition.parameters.some(p=>p.id===key)))
      throw new Error('WIDGET_NOT_EDITABLE');
    changes = Object.entries(request.parameters).map(([key,value])=>planWidget(node,definition,key,value));
  } else {
    if (action!=='draft_patch' && action!=='draft_replace') throw new Error('INVALID_CANVAS_COMMAND');
    const prepare = (before:Draft) => action==='draft_patch' ? resolvePatch(before,request.patch)
      : { state:'ready' as const,graph:request.workflow };
    let prepared = prepare(initial);
    if (prepared.state==='rejected') return {...prepared,canvas_id};
    validateWorkflow(prepared.graph,owned);
    const available = await access([...new Set(prepared.graph.nodes.map(n=>n.type))]);
    guard();
    const before = snapshot(host);
    if (!equalValue(before,initial)) prepared = prepare(before);
    if (prepared.state==='rejected') return {...prepared,canvas_id};
    const next = prepared.graph;
    validateWorkflow(next,type=>owned(type) && available(type));
    const plan = action==='draft_patch' ? planPatch(host,before,next,definitions) : undefined;
    validateFields(next,definitions,plan && !plan.reload ? host : undefined);
    if (!plan || plan.reload) {
      const tracker = workflow.changeTracker;
      const baseline = tracker?.initialState;
      const load = async (data:Draft) => {
        const loaded = await host.loadGraphData(structuredClone(data) as Parameters<ComfyApp['loadGraphData']>[0],true,true,workflow);
        if (loaded===false || store.activeWorkflow!==workflow) throw new Error('WORKFLOW_LOAD_FAILED');
        const actual = snapshot(host);
        validateWorkflow(actual,owned);
        const rows = new Map(actual.nodes.map(n=>[n.id,n]));
        if (actual.nodes.length!==data.nodes.length || actual.links.length!==data.links.length ||
            data.nodes.some(n=>rows.get(n.id)?.type!==n.type)) throw new Error('WORKFLOW_READBACK_FAILED');
        for (const node of data.nodes) {
          const read = rows.get(node.id)!;
          const instance = host.rootGraph.nodes.find(n=>String(n.id)===String(node.id));
          if (!instance) throw new Error('WORKFLOW_READBACK_FAILED');
          const actualValues = new Map(widgets(instance).map(w=>[w.name,w.value]));
          for (const [name,expected] of Object.entries(node.widgets_values_named ?? {})) {
            if (!equalValue(expected,actualValues.get(name))) throw new Error('WORKFLOW_WIDGET_READBACK_FAILED');
          }
          if (node.inputs?.some((input,i)=>input.link!=null && read.inputs?.[i]?.link!==input.link) ||
              node.outputs?.some((output,i)=>output.links?.some(id=>!read.outputs?.[i]?.links?.includes(id))))
            throw new Error('WORKFLOW_LINK_READBACK_FAILED');
        }
        if (workflow.changeTracker && baseline) {
          workflow.changeTracker.initialState=baseline;
          workflow.changeTracker.captureCanvasState();
          workflow.changeTracker.updateModified();
        }
      };
      beforeEdit();
      try { await load(next); }
      catch (error) {
        console.error('Workflow load or readback failed',error);
        try {
          guard();
          await load(before);
          return {canvas_id,state:'rejected',error:'WORKFLOW_LOAD_FAILED',restored:true};
        } catch (recovery) {
          console.error('Workflow draft restoration failed',recovery);
          return {canvas_id,state:'unconfirmed',error:'WORKFLOW_RESTORE_FAILED'};
        }
      }
      cache.changed();
      return {...result,render:'load',readback:'workflow_get',modified:workflow.isModified || workflow.isTemporary};
    }
    ({changes,layout}=plan);
  }
  const updates = changes.filter(c=>!equalValue(c.widget.value,c.value));
  if (updates.length || layout.length) {
    if (updates.length) beforeEdit();
    graph.beforeChange();
    try {
      try {
        host.canvas.emitBeforeChange();
        for (const change of updates) writeWidget(host,change.node,change.widget,change.value);
        for (const apply of layout) apply();
      } finally {
        try { graph.afterChange(); } finally { host.canvas.emitAfterChange(); }
      }
      graph.change();
      host.canvas.setDirty(true,true);
      workflow.changeTracker?.captureCanvasState();
    } catch (error) {
      console.error('Host failed during draft edit',error);
      return {canvas_id,state:'unconfirmed',error:'WIDGET_WRITE_FAILED'};
    }
  }
  if (changes.some(c=>!equalValue(c.widget.value,c.value)))
    return {canvas_id,state:'unconfirmed',error:'WORKFLOW_WIDGET_READBACK_FAILED'};
  return {...result,render:updates.length || layout.length ? 'local' : 'unchanged',modified:workflow.isModified || workflow.isTemporary,
    ...(action==='draft_update' ? {node_id,parameters:Object.fromEntries(changes.map(c=>[c.widget.name,c.requested]))}
      : {updated_parameters:updates.length,updated_layout:layout.length,
        node_ids:[...new Set(updates.map(c=>Number(c.node.id)))].slice(0,64),readback:'workflow_get'})};
}
