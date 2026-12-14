import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '@/host/comfy';
import type { NodeBinding } from '../bindings';

export type Graph = Record<string, { type: string; inputs: Record<string, unknown> }>;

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
          const edge = node.getInputLink(i);
          const parent = edge && node.getInputNode(i);
          const upstream = parent && bindings.get(parent.comfyClass ?? '');
          if (parent && edge && upstream?.mode === 'declared') {
            edges.push({node:String(parent.id),port:upstream.definition.outputs[edge.origin_slot].id,index:Number(suffix)});
          }
        }
        inputs[field.id] = edges.sort((a,b)=>a.index-b.index).map(({node,port})=>({node,port}));
        continue;
      }
      const slot = node.inputs?.findIndex(input => input.name === field.id) ?? -1;
      const edge = slot >= 0 && node.getInputLink(slot);
      const parent = edge && node.getInputNode(slot);
      if (parent && edge) {
        const upstream = bindings.get(parent.comfyClass ?? '');
        if (upstream?.mode === 'declared') {
          inputs[field.id] = { node: String(parent.id), port: upstream.definition.outputs[edge.origin_slot]?.id };
        } else if (upstream?.mode === 'files' && upstream.origin === 'source' && upstream.source_slot === edge.origin_slot) {
          inputs[field.id] = parent.widgets?.find(w => w.name === upstream.port)?.value;
        }
      } else {
        const widget = node.widgets?.find(w => w.name === field.id);
        if (widget) inputs[field.id] = widget.value === '' && field.relative_to ? null : widget.value;
      }
    }
    graph[String(node.id)] = { type, inputs };
  }
  return graph;
}

/** Track relevant upstream widget values and edges without serializing the workflow. */
export function dependencies(root: LGraphNode, port?: string) {
  const values: unknown[] = [];
  const visited = new Set<LGraphNode>();
  function visit(node: LGraphNode, selected?: string) {
    if (visited.has(node)) return;
    visited.add(node);
    values.push(node.id, node.comfyClass);
    for (const w of node.widgets ?? []) {
      if (w.serialize !== false && (!selected || w.name === selected)) values.push(w.value);
    }
    for (const [i, input] of (node.inputs ?? []).entries()) {
      if (selected && selected !== input.name) continue;
      values.push(input.link);
      const parent = node.getInputNode(i);
      if (parent) visit(parent);
    }
  }
  visit(root, port);
  return values;
}
