import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import { requestJson } from '../api/client';

/** A scope is specific to this in-memory node instance and is not saved in the workflow. */
export function attachNodeResultScope(node: LGraphNode, scope: string = crypto.randomUUID()): string {
  const widget = node.widgets?.find(item => item.name === 'astrophoto_result_scope');
  if (widget) {
    widget.hidden = true;
    widget.serialize = false;
    widget.serializeValue = () => scope;
  }
  const previous = node.onRemoved;
  node.onRemoved = function () {
    previous?.call(this);
    retireNodeResultScope(scope);
  };
  return scope;
}

export function retireNodeResultScope(scope: string) {
  void requestJson('/astrophoto/v1/node-results/' + scope, 'DELETE').catch(error =>
    console.warn('AstroPhoto node result cleanup failed', error));
}
