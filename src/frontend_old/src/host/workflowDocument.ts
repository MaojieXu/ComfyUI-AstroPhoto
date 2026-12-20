import jsonPatch, { type Operation } from 'fast-json-patch';
import { isRecord } from '../api/client';
import { canvasFactory } from './canvas';
import type { ComfyApp } from './comfy';

type Port = { name: string; type: string; link?: number | null; links?: number[] | null };
type Serialized = { id: number; type: string; inputs?: Port[]; outputs?: Port[]; title?: string;
  pos: number[]; widgets_values?: unknown[]; widgets_values_named?: Record<string,unknown> };
export type Draft = { version: number; nodes: Serialized[]; links: unknown[] };

export function snapshot(host: ComfyApp): Draft {
  // Detach extension-owned fields and normalize typed arrays to the wire format.
  return JSON.parse(JSON.stringify(host.rootGraph.serialize()));
}

export function equalValue(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (Array.isArray(a)) return Array.isArray(b) && a.length === b.length && a.every((v,i)=>equalValue(v,b[i]));
  return isRecord(a) && isRecord(b) && Object.keys(a).length === Object.keys(b).length &&
    Object.keys(a).every(k=>Object.hasOwn(b,k) && equalValue(a[k],b[k]));
}

function pointer(root: unknown, path: unknown, insert: boolean) {
  if (path === '') return;
  if (typeof path !== 'string' || !path.startsWith('/') || /~(?![01])/.test(path)) throw new Error('INVALID_POINTER');
  const parts = path.slice(1).split('/');
  let current = root;
  for (const [index,part] of parts.entries()) {
    const key = part.replaceAll('~1','/').replaceAll('~0','~');
    const adding = insert && index === parts.length-1;
    if (Array.isArray(current)) {
      if (adding && key==='-') return;
      if (!/^(0|[1-9]\d*)$/.test(key) || Number(key)>=current.length+Number(adding)) throw new Error('INVALID_ARRAY_INDEX');
      current = current[Number(key)];
    } else {
      if (!isRecord(current) || key==='__proto__' || key==='constructor' ||
          (!adding && !Object.hasOwn(current,key))) throw new Error('INVALID_POINTER');
      current = current[key];
    }
  }
}

export function resolvePatch(before: Draft, operations: unknown) {
  if (!Array.isArray(operations)) throw new Error('INVALID_PATCH');
  let graph = structuredClone(before);
  for (const [index,op] of structuredClone(operations).entries()) {
    try {
      if (!isRecord(op) || typeof op.op!=='string' ||
          !['add','remove','replace','copy','move','test'].includes(op.op)) throw new Error('INVALID_OPERATION');
      const transfer = op.op==='copy' || op.op==='move';
      if (transfer) pointer(graph,op.from,false);
      if (op.op==='move' && String(op.path).startsWith(op.from+'/')) throw new Error('INVALID_MOVE');
      if (op.op==='move' && op.path!==op.from) {
        // The insertion index is relative to the array after removal.
        const removed = jsonPatch.applyOperation(graph,{op:'remove',path:String(op.from)},true);
        pointer(removed.newDocument,op.path,true);
        graph = jsonPatch.applyOperation(removed.newDocument,{op:'add',path:String(op.path),value:removed.removed},true).newDocument;
      } else {
        pointer(graph,op.path,transfer || op.op==='add');
        graph = jsonPatch.applyOperation(graph,op as unknown as Operation,true).newDocument;
      }
    } catch (error) {
      return { state:'rejected' as const, error:'INVALID_PATCH', failed_index:index, path:op?.path,
        reason_code:error instanceof Error ? error.name === 'Error' ? error.message : error.name : 'PATCH_FAILED' };
    }
  }
  return { state:'ready' as const, graph };
}

export function validateWorkflow(value: unknown, allowed: (type:string)=>boolean): asserts value is Draft {
  if (!isRecord(value) || ![1,0.4].includes(Number(value.version)) || !Array.isArray(value.nodes) ||
      !Array.isArray(value.links)) throw new Error('INVALID_WORKFLOW_DOCUMENT');
  const factory = canvasFactory();
  const nodes = new Map<number,Serialized>();
  for (const node of value.nodes as Serialized[]) {
    if (!Number.isSafeInteger(node?.id) || node.id<0 || nodes.has(node.id)) throw new Error('INVALID_NODE_ID');
    if (!factory || typeof node.type!=='string' || !Object.hasOwn(factory.registered_node_types,node.type) ||
        !allowed(node.type)) throw new Error('NODE_NOT_REGISTERED');
    if (!Array.isArray(node.pos) || node.pos.length!==2 || !node.pos.every(Number.isFinite) ||
        (node.title!==undefined && typeof node.title!=='string') ||
        (node.widgets_values!==undefined && !Array.isArray(node.widgets_values)) ||
        (node.widgets_values_named!==undefined && !isRecord(node.widgets_values_named)) ||
        ![node.inputs ?? [],node.outputs ?? []].every(ports=>Array.isArray(ports) && ports.every(p=>
          p && typeof p.name==='string' && typeof p.type==='string'))) throw new Error('INVALID_NODE_FIELDS');
    nodes.set(node.id,node);
  }
  const links = new Set<number>();
  for (const raw of value.links) {
    const [id,from,out,to,input,type] = Array.isArray(raw) ? raw :
      [raw?.id,raw?.origin_id,raw?.origin_slot,raw?.target_id,raw?.target_slot,raw?.type];
    const source = nodes.get(from)?.outputs?.[out];
    const target = nodes.get(to)?.inputs?.[input];
    if (![id,out,input].every(n=>Number.isSafeInteger(n) && n>=0) || links.has(id) || !source || !target ||
        !Array.isArray(source.links) || !source.links.includes(id) || target.link!==id ||
        type!==source.type || !factory?.isValidConnection(source.type,target.type)) throw new Error('INVALID_WORKFLOW_LINK');
    links.add(id);
  }
  let outgoing = 0, incoming = 0;
  for (const node of nodes.values()) {
    for (const port of node.outputs ?? []) {
      if (port.links!=null && !Array.isArray(port.links)) throw new Error('INVALID_OUTPUT_LINKS');
      outgoing += port.links?.length ?? 0;
    }
    incoming += node.inputs?.filter(port=>port.link!=null).length ?? 0;
  }
  if (outgoing!==links.size || incoming!==links.size) throw new Error('DANGLING_WORKFLOW_LINK');
}
