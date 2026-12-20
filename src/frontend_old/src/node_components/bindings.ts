import { getJson, isRecord } from '@/api/client';
import type { ComfyApp } from '@/host/comfy';
export type Source = { direction: 'input' | 'output'; port: string };
export type Field = { id: string; display_name: string; type: string; prefix?: string; default?: unknown; min?: number; max?: number;
  preview?: boolean; description?: string; tuning?: string[]; required?: boolean; step?: number; options?: string[]; relative_to?: Source };
export type Viewer = { type: 'Preview'; id: string; default: Source; sources: Source[] };
export type Control = { type: 'Slider' | 'Toggle' | 'Select' | 'NumberField'; bind: string };
export type Selector = { type: 'RectSelector' | 'PointsSelector'; crop_output?: string; view: string; bind: string };
export type Definition = { category?: string; description?: string; bundle?: string; batch?: boolean; display_name: string; inputs: Field[]; extra_inputs: Field[]; outputs: Field[];
  parameters: Field[]; components: (Viewer | Control | Selector)[] };
export type Declared = { mode: 'declared'; node_type: string; definition: Definition; zh: Definition };
export type NodeBinding = Declared;
const bindings = new WeakMap<ComfyApp, Promise<Map<string, NodeBinding>>>();
export const previewStatus = new WeakMap<object,Map<string,()=>{port:string;direction:string;state:string;version?:string;frame?:string}>>();
function isNodeBinding(value: unknown): value is NodeBinding {
  if (!isRecord(value) || typeof value.node_type !== 'string') return false;
  return value.mode === 'declared' && [value.definition, value.zh].every(item =>
    isRecord(item) && ['inputs', 'extra_inputs', 'outputs', 'parameters', 'components'].every(key => Array.isArray(item[key])));
}

export function invalidateBindings(host: ComfyApp) {
  bindings.delete(host);
}

export function nodeBindings(host: ComfyApp) {
  const pending = bindings.get(host);
  if (pending) return pending;
  const request = getJson('/astrophoto/v1/node-components/widgets').then(response => {
    if (!isRecord(response) || !Array.isArray(response.nodes)) throw new Error('Invalid node components');
    return new Map(response.nodes.filter(isNodeBinding).map(binding => [binding.node_type, binding]));
  }).catch(error => {
    bindings.delete(host);
    throw error;
  });
  bindings.set(host, request);
  return request;
}
