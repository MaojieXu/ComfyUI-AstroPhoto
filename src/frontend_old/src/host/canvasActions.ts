import type { LGraph, LGraphNode } from '@comfyorg/comfyui-frontend-types';

type Value = string | number | boolean;

function primitive(value: unknown): value is Value {
  return typeof value === 'boolean' || typeof value === 'string' || (typeof value === 'number' && Number.isFinite(value));
}
function secret(name: string, type: string) { return /password|secret|api.?key|access.?token/i.test(name) || type === 'password'; }

export function inputLink(graph: LGraph, node: LGraphNode, slot: number) {
  return [...graph.links.values()].find(link => String(link.target_id) === String(node.id) && link.target_slot === slot);
}

export function describeNode(node: LGraphNode) {
  return {
    id: Number(node.id), node_type: node.comfyClass || node.type, title: node.title,
    position: [...node.pos],
    parameters: Object.fromEntries((node.widgets ?? []).filter(widget =>
      widget.serialize !== false && widget.options?.serialize !== false && primitive(widget.value) && !secret(widget.name, widget.type) &&
      !widget.name.startsWith('astrophoto_')).map(widget => [widget.name, widget.value])),
    inputs: (node.inputs ?? []).map((port, slot) => ({ slot, name: port.name, type: port.type,
      link: node.graph ? inputLink(node.graph, node, slot)?.id ?? null : null })),
    outputs: (node.outputs ?? []).map((port, slot) => ({ slot, name: port.name, type: port.type })),
  };
}

export function editFingerprint(graph: LGraph): string {
  // Keep opaque widget values local. Their changes can still invalidate a pending edit.
  return JSON.stringify([graph.serialize(), graph.nodes.map(node => [describeNode(node), node.mode,
    node.widgets?.filter(widget => widget.serialize !== false && widget.options?.serialize !== false && !widget.name.startsWith('astrophoto_'))
      .map(widget => [widget.name, widget.value])])]);
}

export function errorCode(error: unknown) {
  return error instanceof Error && /^[A-Z][A-Z0-9_]{1,79}$/.test(error.message) ? error.message : 'CANVAS_OPERATION_FAILED';
}
