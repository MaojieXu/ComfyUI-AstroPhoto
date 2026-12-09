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

type NodeBinding = NodeWidget | FileNodeWidget;
const bindings = new WeakMap<ComfyApp, Promise<Map<string, NodeBinding>>>();
const optionalString = (value: unknown) => value === null || typeof value === 'string';
const stringList = (value: unknown) => Array.isArray(value) && value.every(item => typeof item === 'string');
const optionalInspector = (value: unknown) => value === null ||
  (isRecord(value) && stringList(value.analysis) && stringList(value.parameters));

function isNodeBinding(value: unknown): value is NodeBinding {
  if (!isRecord(value) || typeof value.node_type !== 'string') return false;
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
