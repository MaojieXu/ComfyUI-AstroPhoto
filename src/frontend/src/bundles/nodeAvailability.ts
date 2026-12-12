import type { FrontendBundle } from './types';

export function isNodeAvailable(bundles: readonly FrontendBundle[], available: Readonly<Record<string, boolean>>, id: string) {
  return bundles.every(bundle => !bundle.nodeAvailability?.owns(id) || available[bundle.id] === true);
}

export function checkNodeAvailability(bundles: readonly FrontendBundle[], signal: AbortSignal, ids?: readonly string[]) {
  return bundles.flatMap(({ id, nodeAvailability }) =>
    nodeAvailability && (!ids || ids.some(nodeType => nodeAvailability.owns(nodeType)))
      ? [nodeAvailability.available(signal).then(value => ({ id, value }))]
      : []);
}
