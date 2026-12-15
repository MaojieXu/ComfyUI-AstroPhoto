import { getJson, isRecord } from '@/api/client';
import type { ComfyApp } from '@/host/comfy';
import type { NodeWidget } from './preview/mountNodeWidgets';

export type FileNodeWidget = {
  node_type: string;
  mode: 'files';
  origin: 'source' | 'inputs' | 'result';
  port: string | null;
  source_slot: number | null;
  result_key: string | null;
  cached: boolean;
  inspector: { analysis: string[]; parameters: string[] } | null;
};

export type Source = { direction: 'input' | 'output'; port: string };
export type Field = { id: string; display_name: string; type: string; prefix?: string; default?: unknown; min?: number; max?: number;
  preview?: boolean; description?: string; tuning?: string[]; required?: boolean; step?: number; options?: string[]; relative_to?: Source };
export type Viewer = { type: 'Preview'; id: string; default: Source; sources: Source[] };
export type Control = { type: 'Slider' | 'Toggle' | 'Select' | 'NumberField'; bind: string };
export type Selector = { type: 'RectSelector' | 'PointsSelector'; crop_output?: string; view: string; bind: string };
export type Definition = { description?: string; bundle?: string; batch?: boolean; display_name: string; inputs: Field[]; extra_inputs: Field[]; outputs: Field[];
  parameters: Field[]; components: (Viewer | Control | Selector)[] };
export type Declared = { mode: 'declared'; node_type: string; definition: Definition; zh: Definition };
export type NodeBinding = NodeWidget | FileNodeWidget | Declared;
const bindings = new WeakMap<ComfyApp, Promise<Map<string, NodeBinding>>>();
export const previewStatus = new WeakMap<object,Map<string,()=>{port:string;direction:string;state:string;version?:string;frame?:string}>>();
const optionalString = (value: unknown) => value === null || typeof value === 'string';
const stringList = (value: unknown) => Array.isArray(value) && value.every(item => typeof item === 'string');
const optionalInspector = (value: unknown) => value === null ||
  (isRecord(value) && stringList(value.analysis) && stringList(value.parameters));

function isNodeBinding(value: unknown): value is NodeBinding {
  if (!isRecord(value) || typeof value.node_type !== 'string') return false;
  if (value.mode === 'declared') return [value.definition, value.zh].every(item =>
    isRecord(item) && ['inputs', 'extra_inputs', 'outputs', 'parameters', 'components'].every(key => Array.isArray(item[key])));
  if (value.mode === 'files') {
    return (value.origin === 'source' || value.origin === 'inputs' || value.origin === 'result') &&
      optionalString(value.port) && (value.source_slot === null || typeof value.source_slot === 'number') &&
      optionalString(value.result_key) &&
      typeof value.cached === 'boolean' &&
      (value.inspector === undefined || optionalInspector(value.inspector));
  }
  return (value.mode === 'input' || value.mode === 'output' || value.mode === 'both') &&
    typeof value.port === 'string' && optionalString(value.rectangle) && optionalString(value.point) &&
    (value.mode !== 'both' || typeof value.output_port === 'string');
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
