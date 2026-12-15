import { defaultPreviewFactor } from './settings';
import { canvasFactory } from '@/host/canvas';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '@/host/comfy';
import type { NodeBinding } from '../bindings';

export type Graph = Record<string, { type: string; inputs: Record<string, unknown> }>;

/** Resolve a main-graph link with the host's bypass slot preference. */
export function effectiveInput(node: LGraphNode, slot: number) {
  const visited = new Set<LGraphNode>();
  while (slot >= 0) {
    const edge = node.getInputLink(slot);
    const parent = edge && node.getInputNode(slot);
    if (!edge || !parent || parent.mode === 2 || visited.has(parent)) return;
    if (parent.mode !== 4) return {parent, edge};
    visited.add(parent);
    const index = edge.origin_slot;
    const target = node.inputs[slot].type;
    const output = parent.outputs[index]?.type;
    const inputs = parent.inputs;
    const factory = canvasFactory();
    const matches = (input: typeof inputs[number]) => {
      const valid = (to: typeof target) => factory?.isValidConnection?.(input.type,to) ?? input.type === to;
      return output != null && valid(output) && valid(target);
    };
    if (target === '*' || target === '') slot = inputs[index] ? index : 0;
    else if (inputs[index] && matches(inputs[index])) slot = index;
    else {
      slot = inputs.findIndex(input => input.type === target);
      if (slot < 0) slot = inputs.findIndex(matches);
    }
    node = parent;
  }
}

/** Collect only registered inputs. The ordinary cache snapshot tracks membership, not values. */
export function graphInputs(host: ComfyApp, bindings: Map<string, NodeBinding>): Graph {
  const graph: Graph = {};
  for (const node of host.rootGraphOrUndefined?.nodes ?? []) {
    const type = node.comfyClass;
    if (!type) continue;
    const config = bindings.get(type);
    if (config?.mode !== 'declared') continue;
    const definition = config.definition;
    const inputs: Record<string, unknown> = {};
    for (const field of [...definition.inputs, ...definition.extra_inputs, ...definition.parameters]) {
      if (field.prefix) {
        const edges: {node:string;port:string;index:number}[] = [];
        for (const [i, input] of (node.inputs ?? []).entries()) {
          const key = input.name.split('.').pop() ?? '';
          if (!key.startsWith(field.prefix)) continue;
          const suffix = key.slice(field.prefix.length);
          if (!/^\d+$/.test(suffix)) continue;
          const {parent,edge} = effectiveInput(node,i) ?? {};
          const upstream = parent && bindings.get(parent.comfyClass ?? '');
          if (parent && edge && upstream?.mode === 'declared') {
            edges.push({node:String(parent.id),port:upstream.definition.outputs[edge.origin_slot].id,index:Number(suffix)});
          }
        }
        inputs[field.id] = edges.sort((a,b)=>a.index-b.index).map(({node,port})=>({node,port}));
        continue;
      }
      const slot = node.inputs?.findIndex(input => input.name === field.id) ?? -1;
      const {parent,edge} = effectiveInput(node,slot) ?? {};
      if (parent && edge) {
        const upstream = bindings.get(parent.comfyClass ?? '');
        if (upstream?.mode === 'declared') {
          inputs[field.id] = { node: String(parent.id), port: upstream.definition.outputs[edge.origin_slot]?.id };
        } else if (upstream?.mode === 'files' && upstream.origin === 'source' && upstream.source_slot === edge.origin_slot) {
          inputs[field.id] = parent.widgets?.find(w => w.name === upstream.port)?.value;
        }
      } else if (slot < 0 || !node.getInputLink(slot)) {
        const widget = node.widgets?.find(w => w.name === field.id);
        if (widget) inputs[field.id] = widget.value === '' && field.relative_to ? null : widget.value;
      }
    }
    graph[String(node.id)] = { type, inputs };
  }
  return graph;
}

/** Track relevant upstream widget values and edges without serializing the workflow. */
export function dependencies(root: LGraphNode, port?: string, local?: unknown[], connections?: unknown[], bindings?: Map<string,NodeBinding>) {
  const values: unknown[] = [];
  const visited = new Set<LGraphNode>();
  function visit(node: LGraphNode, selected?: string) {
    if (visited.has(node)) return;
    visited.add(node);
    const target = node === root && local ? local : values;
    target.push(node.id, node.comfyClass, node.mode);
    const binding = node!==root && bindings?.get(node.comfyClass ?? '');
    if (binding && binding.mode==='declared' && connections) {
      for (const fields of [binding.definition.inputs,binding.definition.parameters]) {
        for (const field of fields) {
          if (['FileSelection','FileSelections','ASTRO_FOLDER_SOURCE','ASTRO_FILE_SOURCE'].includes(field.type))
            connections.push(node.id,field.id,node.widgets?.find(w=>w.name===field.id)?.value);
        }
      }
    }
    for (const w of node.widgets ?? []) {
      if (w.serialize !== false && (!selected || w.name === selected)) target.push(w.value);
    }
    for (const [i, input] of (node.inputs ?? []).entries()) {
      if (selected && selected !== input.name) continue;
      target.push(input.link);
      const {parent,edge} = effectiveInput(node,i) ?? {};
      const slot = edge?.origin_slot;
      target.push(parent?.id, slot);
      connections?.push(node.id,input.name, parent?.id, slot);
      if (parent) visit(parent);
    }
  }
  visit(root, port);
  return values;
}

let sequence = 0;

/** Capture the graph and sequence together for both viewers and the online bridge. */
export function previewSnapshot(host: ComfyApp, bindings: Map<string, NodeBinding>) {
  return {graph: graphInputs(host,bindings), binning: defaultPreviewFactor.value, sequence: ++sequence};
}
